# 🛡️ Project Sentinel — Autonomous AI Operations System
**TRIVORA 2026: Project Sentinel Submission**

Project Sentinel is a closed-loop **Self-Healing Autonomous Operations (AIOps)** prototype. Instead of only raising alerts, it continuously monitors interconnected services, detects anomalies, uses Generative AI for Root Cause Analysis (RCA), executes safe recovery actions (with human approval gates for risky operations), verifies recovery, and logs all incidents.

---

## 1. System Architecture & Data Flow

```mermaid
flowchart LR
    A["Target Cloud App (Render)\nGateway -> Worker -> Database"] -->|"1. Poll /status every 3s"| B["Anomaly Detector\n(Thresholds + Rolling Baseline)"]
    B -->|"2. Incident Triggered"| C["AI Brain (Gemini 3.5 Flash)\nRoot Cause & Evidence"]
    C -->|"3. Risk Policy Gate"| D{"Risk Level?"}
    D -->|"LOW (restart / clear_cache)"| E["Auto-Execute Fix"]
    D -->|"HIGH (rollback)"| F["Human Approval UI\n(Approve / Reject)"]
    F -->|"Approved"| E
    E -->|"4. Post /fix/{action}"| A
    E -->|"5. Re-check /status"| G["Recovery Verifier\n& SQLite Audit Log"]
```

### Components
1. **Target Services Simulator (`target_app.py` — Cloud Deployed on Render):** Simulates 3 dependent microservices (`gateway -> worker -> database`) exposing `/status` (CPU, latency, error rate, logs), `/break/{problem}` fault injection, and `/fix/{action}` controlled recovery endpoints.
2. **Sentinel Dashboard & Loop (`dashboard.py` — Streamlit):** Polls live telemetry every 3 seconds, runs anomaly detection (static thresholds + rolling baseline spike comparison), orchestrates remediation, enforces human approval for high-risk actions, verifies recovery, and stores history in SQLite (`sentinel_history.db`).
3. **AI Reasoning Engine (`ai_brain.py` — Google Gemini):** Analyzes correlated metrics, logs, and service dependencies to pinpoint the true root cause rather than upstream symptoms.

---

## 2. Generative AI Implementation & Evaluation (Sec 5.1)

- **Model & SDK:** `gemini-3.5-flash` via the official `google-genai` Python SDK with strict **Pydantic structured JSON output** (`DiagnosisResult`).
- **Role of AI:** Correlates cascading failures across `gateway -> worker -> database`, extracts log/metric evidence, assigns a confidence score, and selects a remediation from an explicit allowlist (`restart_worker`, `clear_cache`, `rollback`).
- **Safeguards:**
  - The AI can **only** choose from 3 pre-authorized actions (no arbitrary shell commands).
  - Deterministic Python policy overrides force `requires_approval = True` for destructive/high-risk actions (`rollback`), requiring explicit human confirmation in the UI.

### AI Evaluation Results (`evaluate_ai.py`)
Evaluated across 3 synthetic ground-truth failure scenarios (`Worker CPU Spike`, `Database Lock Cascade`, `Buggy Gateway Deployment`):
- **Accuracy:** **3/3 (100%)** (correct service, fix action, and approval gate)
- **Average Diagnosis Latency:** **6.18 seconds**

---

## 3. Cloud Computing Architecture & Decisions (Sec 5.2)

- **Deployed Component:** `target_app.py` deployed as a live **Web Service on Render** (`https://<your-render-url>.onrender.com`).
- **Reliability & Scalability:** Decouples the monitored cloud services from the Sentinel control plane via HTTP REST endpoints; polling cadence and stateless recovery APIs allow horizontal scaling.
- **Cost Optimization:** Lightweight FastAPI target services and SQLite audit storage run on zero-cost / free-tier cloud infrastructure, while the LLM is invoked **only once per incident** (not on every polling tick) to minimize API cost and token usage.

---

## 4. Setup & Reproducible Demo Instructions

### Prerequisites
- Python 3.10+
- A Google Gemini API Key from [Google AI Studio](https://aistudio.google.com/)

### Installation & Run Locally
```bash
pip install -r requirements.txt
```
Create a `.env` file in the project root:
```text
GEMINI_API_KEY=your_gemini_api_key_here
```
Run the Target App (Terminal 1):
```bash
python -m uvicorn target_app:app --reload
```
Run the Sentinel Dashboard (Terminal 2):
```bash
python -m streamlit run dashboard.py
```
Run the AI Evaluation Benchmark:
```bash
python evaluate_ai.py
```

### Reproducible Walkthrough
1. **Auto-Healing Demo (`LOW` Risk):** Click **Break: Worker CPU Spike** (or **Slow Database Cascade**) in the sidebar. Sentinel detects the spike, Gemini identifies the root cause, automatically runs `/fix/restart_worker` (or `/fix/clear_cache`), verifies metrics normalize, and logs `RESOLVED`.
2. **Human-in-the-Loop Safeguard (`HIGH` Risk):** Click **Break: Bad Update**. Gemini detects the buggy deployment and recommends `rollback`. Sentinel pauses in `AWAITING_APPROVAL` until you click **Approve & Execute `rollback`**, then verifies recovery.

---

## 5. Third-Party Tools & Libraries Disclosure (Sec 7)
- **Frameworks & Web:** FastAPI, Uvicorn, Streamlit, Requests
- **AI & Data:** Google GenAI SDK (`google-genai`), Gemini 3.5 Flash, Pydantic, Pandas, SQLite (`sqlite3`), `python-dotenv`
- **Cloud Hosting:** Render (Web Service)