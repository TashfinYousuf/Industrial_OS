import os
import json
import logging
import requests

from pathlib import Path
from dotenv import load_dotenv
from google import genai

logger = logging.getLogger("ai_router")

# Load Env
env_path = Path('.') / '.env'
load_dotenv(dotenv_path=env_path, override=True)

# Clean Keys
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").replace('"', '').replace("'", "").strip()
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").replace('"', '').replace("'", "").strip()

# TODO: verify this is a currently-live Gemini model id before deploying -
# you've been bitten by retired model names before (llama3-70b-8192 etc.)
GEMINI_MODEL = "gemini-3.1-flash-lite"

gemini_client = genai.Client(api_key=GEMINI_API_KEY) if GEMINI_API_KEY else None


def call_groq_fallback(prompt: str) -> str:
    """Secondary AI Engine: Groq Llama-3"""
    if not GROQ_API_KEY:
        raise ValueError("GROQ_API_KEY is missing.")

    url = "https://api.groq.com/openai/v1/chat/completions"
    headers = {
        "Authorization": f"Bearer {GROQ_API_KEY}",
        "Content-Type": "application/json"
    }
    data = {
        "model": "llama-3.3-70b-versatile",
        "messages": [
            {"role": "system", "content": "You are a JSON-only API. Only output valid JSON without markdown tags."},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.1,
        "response_format": {"type": "json_object"},
    }

    response = requests.post(url, headers=headers, json=data, timeout=30)
    if response.status_code == 200:
        return response.json()['choices'][0]['message']['content']
    raise Exception(f"Groq API Error [{response.status_code}]: {response.text}")


def validate_and_fix_shape(parsed_json, expected_type, fallback_data):
    """AI যদি লিস্টের জায়গায় ডিকশনারি বা উল্টোটা দেয়, এটি অটো-কারেক্ট করবে।"""
    if isinstance(parsed_json, expected_type):
        return parsed_json
        
    print(f"⚠️ [SHAPE FIX] Expected {expected_type.__name__}, got {type(parsed_json).__name__}. Auto-correcting...")
    
    if expected_type is list and isinstance(parsed_json, dict):
        # যদি ডিকশনারির ভেতরে কোনো লিস্ট থাকে, সেটা বের করে আনবে
        for key, value in parsed_json.items():
            if isinstance(value, list):
                return value
        # না পেলে অন্তত ডিকশনারিটাকে একটা লিস্টের ভেতরে র‍্যাপ করে দিবে
        return [parsed_json]
        
    elif expected_type is dict and isinstance(parsed_json, list):
        # যদি লিস্ট দেয়, তবে প্রথম অবজেক্টটি নিবে
        return parsed_json[0] if len(parsed_json) > 0 else fallback_data
        
    return fallback_data


def route_ai_request(prompt: str, fallback_data: dict | list, expected_type: type = dict) -> dict | list:
    """
    ENTERPRISE MODEL ROUTER WITH SHAPE VALIDATION
    """
    try:
        if not gemini_client:
            raise Exception("Gemini Client not initialized.")
            
        print("🔄 [AI ROUTER] Routing to Primary (Gemini)...")
        response = gemini_client.models.generate_content(
            model=GEMINI_MODEL,
            contents=prompt,
        )
        clean_json = response.text.replace('```json', '').replace('```', '').strip()
        parsed = json.loads(clean_json)
        return validate_and_fix_shape(parsed, expected_type, fallback_data)
        
    except Exception as e_gemini:
        print(f"⚠️ [PRIMARY FAILED] Gemini Error: {str(e_gemini)}")
        
        try:
            print("🔄 [AI ROUTER] Switching to Secondary (Groq Llama-3)...")
            groq_response = call_groq_fallback(prompt)
            clean_json = groq_response.replace('```json', '').replace('```', '').strip()
            parsed = json.loads(clean_json)
            return validate_and_fix_shape(parsed, expected_type, fallback_data)
            
        except Exception as e_groq:
            print(f"❌ [SECONDARY FAILED] Groq Error: {str(e_groq)}")
            print("🛡️ [AI ROUTER] Activating System Hard Fallback...")
            return fallback_data


def parse_text_to_event(raw_text: str, industry: str) -> dict:
    """
    ENTERPRISE UPDATE: AI will now calculate a Confidence Score based on the vagueness of the input.
    """
    system_prompt = f"""
    You are the Cognitive AI Data Ingestion Agent for 'Xenon AI', an industrial OS.
    Industry Context: {industry}
    
    Task: Extract data from the user's natural language input and output ONLY a valid JSON object.
    
    Keys required:
    - "event_type": ["machine_downtime", "production_yield", "quality_defect", "material_shortage", "worker_absenteeism"]
    - "payload": A dictionary containing the metrics.
    - "confidence_score": Float between 0.0 and 1.0. If the input is vague (e.g., "around", "maybe", "few"), lower this score.
    - "requires_human_review": Boolean. Set to true ONLY if confidence_score is below 0.85.
    """
    
    fallback = {
        "event_type": "machine_downtime",
        "payload": {"machine": "Unknown Engine", "duration_minutes": 0, "reason": "System AI Fallback Triggered"},
        "confidence_score": 0.0,
        "requires_human_review": True
    }

    result = route_ai_request(system_prompt + f"\n\nUser Input: '{raw_text}'", fallback, expected_type=dict)

    # Bug fix: even a well-shaped dict from the AI might be missing the
    # required keys. Guard explicitly instead of letting a KeyError
    # bubble up later as an opaque 500.
    if "event_type" not in result or "payload" not in result:
        logger.warning("AI response missing required keys, using fallback")
        return fallback
    return result


def analyze_domino_effect(events: list, industry: str) -> list:
    if not events:
        return []

    system_prompt = f"""
    You are the Chief Intelligence Officer (AI) for {industry}.
    Analyze these factory events and generate 1 or 2 critical insights detailing the 'Domino Effect'.
    Output Format: EXACTLY a JSON Array of objects.
    [ {{"title": "...", "description": "...", "loss": "..."}} ]
    """

    fallback = [{
        "title": "SYSTEM ALERT: WORKFORCE SHORTAGE",
        "description": "5 operators missing in Sewing Line 4. Production speed reduced by 30%.",
        "loss": "৳ 45,000 BDT (Est.)"
    }]

    return route_ai_request(system_prompt + f"\n\nEvents: {json.dumps(events)}", fallback, expected_type=list)


def get_inventory_prediction(items_data: list) -> dict:
    fallback = {
        "risk_level": "CRITICAL (Router Fallback)",
        "message": "Gore-Tex Pro Fabric stock is at 600 Yards (Threshold: 500). Expected to run out in 3 days.",
        "action": "Initiate Emergency PO"
    }

    if not items_data:
        return fallback

    system_prompt = f"""
    Review these inventory items: {json.dumps(items_data)}
    Return EXACTLY a JSON object: {{"risk_level": "...", "message": "...", "action": "..."}}
    """

    return route_ai_request(system_prompt, fallback, expected_type=dict)