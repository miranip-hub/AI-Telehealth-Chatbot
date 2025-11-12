import requests
import sqlite3
import streamlit as st
from langdetect import detect, DetectorFactory
DetectorFactory.seed = 0  # makes language detection consistent

# -----------------------------
# CONFIGURATION
API_KEY = "Put your API key"
PROJECT_ID = "6bcad4d1-591d-498e-a72a-e4b282ecd0ff"
MODEL_ID = "ibm/granite-3-8b-instruct"
BASE_URL = "https://us-south.ml.cloud.ibm.com"
DB_PATH = "hospitals.db"

# -----------------------------
# AI + HELPER FUNCTIONS
def get_access_token(api_key):
    url = "https://iam.cloud.ibm.com/identity/token"
    headers = {"Content-Type": "application/x-www-form-urlencoded"}
    data = {"apikey": api_key, "grant_type": "urn:ibm:params:oauth:grant-type:apikey"}
    r = requests.post(url, headers=headers, data=data)
    r.raise_for_status()
    return r.json()["access_token"]

def detect_language(text):
    try:
        lang_code = detect(text)
        lang_names = {
            "en": "English", "es": "Spanish", "fr": "French", "de": "German",
            "it": "Italian", "hi": "Hindi", "zh-cn": "Chinese", "ar": "Arabic",
            "pt": "Portuguese", "ru": "Russian", "ja": "Japanese", "ko": "Korean"
        }
        return lang_names.get(lang_code, "English")
    except:
        return "English"

def ask_watsonx(question):
    lang_name = detect_language(question)   # detect input language
    token = get_access_token(API_KEY)
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "Authorization": f"Bearer {token}"
    }

    # Updated prompt with language awareness
    prompt = f"""
You are a multilingual, caring AI Telehealth assistant.
The user's language is **{lang_name}**.
You must respond only in {lang_name}. Do NOT translate, mix, or explain in any other language.

- If the user's input is casual/social:
    - Respond naturally and politely in {lang_name}.
    - Example: "hi" -> "Hello! How can I assist you today?"
    - Do NOT include any labels, commentary, or explanations.

- If the user's input is medical/health-related:
    - Respond in {lang_name}.
    - Briefly acknowledge the symptom.
    - Internally assess severity (mild / moderate / severe) — do not label it.
    - Provide short, safe next-step advice in {lang_name}.
    - Do NOT diagnose.
    - Do NOT output the words "Severity Classification" or "Short, safe next steps".
    -Do NOT include "[End of Conversation]" or any closing statements.


Now respond to this input (only output your reply, nothing else):
"{question}"
"""

    payload = {
        "input": prompt,
        "parameters": {"decoding_method": "greedy", "temperature": 0.2, "max_new_tokens": 400},
        "model_id": MODEL_ID,
        "project_id": PROJECT_ID
    }

    r = requests.post(f"{BASE_URL}/ml/v1/text/generation?version=2023-05-29", headers=headers, json=payload)
    r.raise_for_status()
    return r.json()["results"][0]["generated_text"].strip()

def parse_severity(text):
    text_lower = text.lower()
    if "severe" in text_lower:
        return "severe"
    elif "moderate" in text_lower:
        return "moderate"
    elif "mild" in text_lower:
        return "mild"
    return "mild"

# -----------------------------
# HOSPITAL DATABASE FUNCTIONS
def init_db(path=DB_PATH):
    conn = sqlite3.connect(path)
    cur = conn.cursor()
    cur.execute("""
    CREATE TABLE IF NOT EXISTS hospitals (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        phone TEXT,
        email TEXT,
        zip_code TEXT,
        specialty TEXT
    )
    """)
    conn.commit()
    return conn

def seed_sample_data(conn):
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM hospitals")
    if cur.fetchone()[0] > 0:
        return
    sample = [
        ("Rural General Hospital", "+1-555-000-101", "rg-hospital@example.com", "10001", "general"),
        ("Heart Care Center", "+1-555-000-103", "heart-center@example.com", "10001", "cardiology"),
        ("Valley Clinic", "+1-555-000-102", "valley-clinic@example.com", "20002", "general"),
        ("Emergency Response Unit", "+1-555-000-104", "er-unit@example.com", "20002", "emergency")
    ]
    cur.executemany("INSERT INTO hospitals (name, phone, email, zip_code, specialty) VALUES (?,?,?,?,?)", sample)
    conn.commit()

def list_hospitals_by_zip(conn, zip_code):
    cur = conn.cursor()
    cur.execute("SELECT id, name, phone, email, zip_code, specialty FROM hospitals WHERE zip_code=?", (zip_code,))
    return cur.fetchall()

def notify_hospital_demo(hospital, symptom_text, patient_name, patient_id):
    id_, name, phone, email, zip_code, specialty = hospital
    st.info(
        f"### 🚨 Simulated Notification\n"
        f"**Hospital ID:** {id_}\n"
        f"**Hospital Name:** {name}\n"
        f"**Specialty:** {specialty}\n"
        f"**Patient Name:** {patient_name}\n"
        f"**Patient ID:** {patient_id}\n"
        f"**ZIP Code:** {zip_code}\n"
        f"**Symptoms:** {symptom_text}\n"
        f"**Phone:** {phone}\n"
        f"**Email:** {email}\n\n"
        f"➡️ **Action:** Please respond immediately."
    )

# -----------------------------
# STREAMLIT APP
def telehealth_chatbot_streamlit():
    st.set_page_config(page_title="AI Telehealth Assistant", page_icon="🩺")
    st.title("🩺 AI Telehealth Assistant")

    # Top info box
    st.info("**🩺 AI Telehealth Assistant**\n\n**👋 Hello! I'm your AI Telehealth Assistant. How can I assist you today?**")

    conn = init_db()
    seed_sample_data(conn)

    if 'chat' not in st.session_state: st.session_state.chat=[]
    if 'ai_reply' not in st.session_state: st.session_state.ai_reply=None
    if 'severity' not in st.session_state: st.session_state.severity=None
    if 'zip_entered' not in st.session_state: st.session_state.zip_entered=False
    if 'selected_hospital' not in st.session_state: st.session_state.selected_hospital=None

    # User input
    user_input = st.chat_input("Describe your symptoms or say hi...")

    if user_input:
        try:
            reply = ask_watsonx(user_input)
            sev = parse_severity(reply)
            icon = {'mild':'🙂','moderate':'😟','severe':'🚨'}[sev]
            st.session_state.chat.append(('👤 You', user_input))
            st.session_state.chat.append((f'🤖 AI ({sev}) {icon}', reply))
            st.session_state.ai_reply = reply
            st.session_state.severity = sev
            st.session_state.zip_entered=False
            st.session_state.selected_hospital=None
        except Exception as e:
            st.error(f"Error: {e}")

    # Show chat history
    for s,m in st.session_state.chat:
        if s.startswith('👤'): st.chat_message('user').write(m)
        else: st.chat_message('assistant').write(m)

    # Severe symptoms workflow
    if st.session_state.severity=="severe":
        st.warning("⚠️ Severe or urgent symptoms detected.")
        zip_code = st.text_input("Enter your ZIP code to find nearby hospitals:", key="zip_input")

        if zip_code:
            hospitals = list_hospitals_by_zip(conn, zip_code)
            if hospitals:
                st.write(f"Hospitals in ZIP {zip_code}:")
                for h in hospitals:
                    st.write(f"{h[0]}: **{h[1]}** ({h[5]}) — 📞 {h[2]}")

                patient_name = st.text_input("Enter your name:", key="patient_name_input")
                patient_id = st.text_input("Enter your Patient ID (e.g., P12345):", key="patient_id_input")

                if patient_name and patient_id:
                    hospital = hospitals[0]
                    st.session_state.selected_hospital = hospital
                    notify_hospital_demo(hospital, st.session_state.chat[-2][1], patient_name, patient_id)
            else:
                st.error("❌ No hospitals found for this ZIP code.")

    conn.close()

if __name__=="__main__":
    telehealth_chatbot_streamlit()
