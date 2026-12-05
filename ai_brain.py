import os
import json
from typing import Literal
from dotenv import load_dotenv
from google import genai
from google.genai import types
from pydantic import BaseModel, Field

# Load GEMINI_API_KEY from your .env file
load_dotenv()


# 1. Exact structure we want Gemini AI to reply with
class DiagnosisResult(BaseModel):
    root_cause: str = Field(description="Clear 1-2 sentence explanation of why the failure happened")
    affected_service: Literal["gateway", "worker", "database"]
    evidence: list[str] = Field(description="2-3 exact numbers or log lines proving the root cause")
    fix_action: Literal["restart_worker", "clear_cache", "rollback"]
    confidence: float = Field(description="Confidence score between 0.0 and 1.0")


# 2. Safety Rule: risky actions must NEVER run without human approval
HIGH_RISK_ACTIONS = {"rollback"}


def diagnose_incident(status_data: dict) -> dict:
    """Sends live metrics & logs to Gemini and returns a safe diagnosis + fix plan."""
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise ValueError("GEMINI_API_KEY not found! Make sure you saved it inside your .env file.")

    client = genai.Client(api_key=api_key)

    prompt = f"""
    You are an expert Site Reliability Engineer (SRE) AI for Project Sentinel.
    Analyze the system snapshot below. Note the dependency chain: gateway -> worker -> database.
    If a downstream service (like database or worker) is failing, it can cause upstream services (like gateway) to look slow too. Identify the TRUE root cause, not just the symptom.

    Choose the single best fix_action from ONLY these 3 allowed actions:
    - "restart_worker": use when worker has high CPU / memory loop
    - "clear_cache": use when database has high latency / query lock
    - "rollback": use when gateway has a bad buggy deployment / high error_rate

    System Snapshot:
    {json.dumps(status_data, indent=2)}
    """

    last_error = None
    for model_name in ["gemini-3.5-flash", "gemini-3.8-flash", "gemini-2.5-flash"]:
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=DiagnosisResult,
                ),
            )
            result = (
                response.parsed.model_dump()
                if response.parsed
                else json.loads(response.text)
            )
            # Enforce safety policy in Python code
            is_high_risk = result["fix_action"] in HIGH_RISK_ACTIONS
            result["risk_level"] = "HIGH" if is_high_risk else "LOW"
            result["requires_approval"] = is_high_risk
            result["model_used"] = model_name
            return result
        except Exception as e:
            last_error = e
            continue

    raise RuntimeError(f"Gemini call failed: {last_error}")


# 3. Quick Test (runs only when you run this file directly)
if __name__ == "__main__":
    import requests

    try:
        print("1. Breaking database in target_app...")
        requests.post("http://127.0.0.1:8000/break/database_slow", timeout=5)

        print("2. Fetching live broken status...")
        snapshot = requests.get("http://127.0.0.1:8000/status", timeout=5).json()
    except requests.exceptions.ConnectionError:
        print("\nERROR: Cannot connect to target_app.py!")
        print("Make sure Terminal 1 is running: python -m uvicorn target_app:app --reload")
        raise SystemExit(1)

    print("3. Asking Gemini AI to diagnose...")
    diagnosis = diagnose_incident(snapshot)

    print("\n--- AI DIAGNOSIS ---")
    print(json.dumps(diagnosis, indent=2))