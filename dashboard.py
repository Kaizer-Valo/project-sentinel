import os
import sqlite3
from datetime import datetime
import requests
import pandas as pd
import streamlit as st
from ai_brain import diagnose_incident

st.set_page_config(page_title="Project Sentinel - AI Operations", page_icon="🛡️", layout="wide")

DB_PATH = "sentinel_history.db"


# --- 1. SQLite Knowledge Base & Audit History ---
def init_db():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS incidents (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT,
            affected_service TEXT,
            root_cause TEXT,
            action_taken TEXT,
            risk_level TEXT,
            status TEXT
        )
    """)
    conn.commit()
    conn.close()


def save_incident(affected_service, root_cause, action_taken, risk_level, status):
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        "INSERT INTO incidents (timestamp, affected_service, root_cause, action_taken, risk_level, status) VALUES (?, ?, ?, ?, ?, ?)",
        (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), affected_service, root_cause, action_taken, risk_level, status),
    )
    conn.commit()
    conn.close()


def load_history():
    conn = sqlite3.connect(DB_PATH)
    df = pd.read_sql_query("SELECT * FROM incidents ORDER BY id DESC LIMIT 20", conn)
    conn.close()
    return df


init_db()

# --- 2. Session Memory ---
if "metrics_history" not in st.session_state:
    st.session_state.metrics_history = []
if "active_incident" not in st.session_state:
    st.session_state.active_incident = None
if "last_report" not in st.session_state:
    st.session_state.last_report = None


# --- 3. Sidebar Controls ---
st.sidebar.title("🛡️ Sentinel Controls")
target_url = st.sidebar.text_input(
    "Target App URL",
    value=os.getenv("TARGET_URL", "http://127.0.0.1:8000"),
    help="Later, paste your live Render.com cloud URL here!",
).rstrip("/")

auto_heal = st.sidebar.toggle("🤖 Auto-Heal LOW Risk Issues", value=True)
live_monitor = st.sidebar.toggle("📡 Live Monitoring (every 3s)", value=True)

st.sidebar.divider()
st.sidebar.subheader("🧪 Fault Simulator (For Demo)")
st.sidebar.caption("Click a button to break the app and watch Sentinel respond:")

if st.sidebar.button("🔥 Break: Worker CPU Spike", use_container_width=True):
    requests.post(f"{target_url}/break/cpu_spike", timeout=5)
    st.toast("Injected CPU Spike in Worker!")

if st.sidebar.button("🐢 Break: Slow Database Cascade", use_container_width=True):
    requests.post(f"{target_url}/break/database_slow", timeout=5)
    st.toast("Injected Slow Database!")

if st.sidebar.button("💥 Break: Bad Update (HIGH Risk)", use_container_width=True):
    requests.post(f"{target_url}/break/bad_update", timeout=5)
    st.toast("Injected Buggy Gateway Update!")


# --- 4. Header ---
st.title("🛡️ Project Sentinel — Autonomous AI Operations")
st.caption("Architecture: **Gateway → Worker → Database** | Closed-Loop Monitoring, AI RCA, Safe Remediation & Verification")


# --- 5. Smooth Auto-Updating Live Panel (No Blinking!) ---
@st.fragment(run_every=3 if live_monitor else None)
def live_dashboard():
    try:
        snapshot = requests.get(f"{target_url}/status", timeout=5).json()
        services = snapshot["services"]
    except Exception:
        st.error(f"❌ Cannot connect to Target App at `{target_url}`. Make sure Terminal 1 is running `target_app.py`!")
        return

    def detect_anomaly(services_dict, history):
        for name, s in services_dict.items():
            if s["status"] != "healthy" or s["cpu"] > 80 or s["latency_ms"] > 500 or s["error_rate"] > 10:
                return True, f"{name} abnormal (status={s['status']}, cpu={s['cpu']}%, latency={s['latency_ms']}ms, err={s['error_rate']}%)"

        if len(history) >= 5:
            avg_gw = sum(p["gateway_ms"] for p in history[-5:]) / 5
            if services_dict["gateway"]["latency_ms"] > max(300, avg_gw * 2.5):
                return True, "Statistical latency spike detected above rolling baseline"

        return False, "All systems normal"

    st.session_state.metrics_history.append({
        "time": datetime.now().strftime("%H:%M:%S"),
        "gateway_ms": services["gateway"]["latency_ms"],
        "worker_ms": services["worker"]["latency_ms"],
        "database_ms": services["database"]["latency_ms"],
        "worker_cpu": services["worker"]["cpu"],
    })
    st.session_state.metrics_history = st.session_state.metrics_history[-30:]

    is_broken, reason = detect_anomaly(services, st.session_state.metrics_history)
    inc = st.session_state.active_incident

    if is_broken and inc is None:
        with st.spinner("🧠 Anomaly detected! Gemini AI is analyzing logs and dependencies..."):
            diagnosis = diagnose_incident(snapshot)

        inc = {
            "diagnosis": diagnosis,
            "reason": reason,
            "state": "AWAITING_APPROVAL",
            "action_taken": None,
            "verify_tries": 0,
        }

        if auto_heal and not diagnosis["requires_approval"]:
            action = diagnosis["fix_action"]
            requests.post(f"{target_url}/fix/{action}", timeout=5)
            inc["state"] = "VERIFYING"
            inc["action_taken"] = f"{action} (AUTO-HEALED)"

        st.session_state.active_incident = inc

    elif inc is not None and inc["state"] == "VERIFYING":
        if not is_broken:
            diag = inc["diagnosis"]
            save_incident(
                diag["affected_service"],
                diag["root_cause"],
                inc["action_taken"],
                diag["risk_level"],
                "RESOLVED",
            )
            st.session_state.last_report = {**diag, "action_taken": inc["action_taken"], "verified": True}
            st.session_state.active_incident = None
            inc = None
            st.toast("✅ Recovery Verified! Service is healthy again.")
        else:
            inc["verify_tries"] += 1
            if inc["verify_tries"] >= 3:
                diag = inc["diagnosis"]
                save_incident(
                    diag["affected_service"],
                    diag["root_cause"],
                    inc["action_taken"],
                    diag["risk_level"],
                    "RECOVERY_FAILED",
                )
                st.session_state.active_incident = None
                inc = None

    # Top Banner
    if inc and inc["state"] == "AWAITING_APPROVAL":
        st.warning("⚠️ **INCIDENT ACTIVE — HUMAN APPROVAL REQUIRED FOR HIGH-RISK ACTION**")
    elif inc and inc["state"] == "VERIFYING":
        st.info("🔄 **REMEDIATION EXECUTED — VERIFYING SERVICE RECOVERY...**")
    elif is_broken:
        st.error(f"🚨 **ANOMALY DETECTED:** {reason}")
    else:
        st.success("✅ **SYSTEM HEALTHY — ALL SERVICES OPERATING NORMALLY**")

    # Service Cards
    col1, col2, col3 = st.columns(3)
    for col, name, icon in [(col1, "gateway", "🌐"), (col2, "worker", "⚙️"), (col3, "database", "🗄️")]:
        s = services[name]
        badge = "🟢 HEALTHY" if s["status"] == "healthy" else "🔴 " + s["status"].upper()
        with col:
            st.subheader(f"{icon} {name.capitalize()} ({badge})")
            m1, m2, m3 = st.columns(3)
            m1.metric("CPU", f"{s['cpu']}%")
            m2.metric("Latency", f"{s['latency_ms']} ms")
            m3.metric("Errors", f"{s['error_rate']}%")
            with st.expander("Recent Logs"):
                st.code("\n".join(s["logs"]), language="text")

    # Active Incident / Latest Report
    if inc is not None:
        diag = inc["diagnosis"]
        st.divider()
        st.subheader("🧠 AI Root Cause Analysis & Remediation")
        st.write(f"**Root Cause:** {diag['root_cause']}")
        st.write(f"**Affected Component:** `{diag['affected_service']}` | **Confidence:** `{int(diag['confidence'] * 100)}%` | **Model:** `{diag['model_used']}`")
        st.write("**Evidence:**", diag["evidence"])
        st.write(f"**Recommended Action:** `{diag['fix_action']}` | **Risk Level:** `{diag['risk_level']}`")

        if inc["state"] == "AWAITING_APPROVAL":
            b1, b2 = st.columns(2)
            if b1.button(f"✅ Approve & Execute `{diag['fix_action']}`", type="primary", use_container_width=True):
                requests.post(f"{target_url}/fix/{diag['fix_action']}", timeout=5)
                inc["state"] = "VERIFYING"
                inc["action_taken"] = f"{diag['fix_action']} (HUMAN APPROVED)"
                st.rerun(scope="fragment")
            if b2.button("❌ Reject Action", use_container_width=True):
                save_incident(diag["affected_service"], diag["root_cause"], f"{diag['fix_action']} (REJECTED)", diag["risk_level"], "REJECTED")
                st.session_state.active_incident = None
                st.rerun(scope="fragment")

    elif st.session_state.last_report is not None:
        rep = st.session_state.last_report
        with st.expander("📋 Latest Verified Recovery Report (Click to view)", expanded=True):
            st.write(f"**Affected Service:** `{rep['affected_service']}` | **Action Taken:** `{rep['action_taken']}` | **Outcome:** `VERIFIED RESOLVED ✅`")
            st.write(f"**AI Root Cause:** {rep['root_cause']}")
            st.write("**Evidence Cited:**", rep["evidence"])

    # Chart & History
    st.divider()
    chart_col, hist_col = st.columns([1.2, 1])

    with chart_col:
        st.subheader("📈 Live Latency (ms) & Worker CPU (%)")
        df_chart = pd.DataFrame(st.session_state.metrics_history).set_index("time")
        st.line_chart(df_chart[["gateway_ms", "worker_ms", "database_ms"]])

    with hist_col:
        st.subheader("🗂️ Incident & Recovery History (SQLite)")
        hist_df = load_history()
        if hist_df.empty:
            st.info("No incidents recorded yet. Trigger one from the left sidebar!")
        else:
            st.dataframe(hist_df[["timestamp", "affected_service", "action_taken", "risk_level", "status"]], use_container_width=True, hide_index=True)


live_dashboard()