import os
import sqlite3
from datetime import datetime
import requests
import pandas as pd
import altair as alt
import streamlit as st
from ai_brain import diagnose_incident

st.set_page_config(
    page_title="Project Sentinel | AI Operations Center",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state="expanded",
)

DB_PATH = "sentinel_history.db"

# --- Custom Modern Dark Command-Center Styling ---
st.markdown("""
<style>
    [data-stale="true"],
    [data-testid="stVerticalBlock"] [data-stale="true"] {
        opacity: 1 !important;
        transition: none !important;
    }
    .stApp,
    [data-testid="stAppViewContainer"] {
        background-color: #050914 !important;
        background-image:
            linear-gradient(rgba(56, 189, 248, 0.045) 1px, transparent 1px),
            linear-gradient(90deg, rgba(56, 189, 248, 0.045) 1px, transparent 1px),
            radial-gradient(circle at 12% 15%, rgba(14, 165, 233, 0.22) 0%, transparent 42%),
            radial-gradient(circle at 88% 12%, rgba(139, 92, 246, 0.20) 0%, transparent 42%),
            radial-gradient(circle at 50% 90%, rgba(16, 185, 129, 0.12) 0%, transparent 45%) !important;
        background-size: 40px 40px, 40px 40px, 100% 100%, 100% 100%, 100% 100% !important;
        background-attachment: fixed !important;
        color: #e2e8f0;
    }
    [data-testid="stHeader"] {
        background: transparent !important;
    }
    section[data-testid="stSidebar"] {
        background: linear-gradient(180deg, #0b1428 0%, #060a14 100%) !important;
        border-right: 1px solid rgba(56, 189, 248, 0.18);
    }
    .sentinel-header {
        background: linear-gradient(135deg, rgba(15, 23, 42, 0.82), rgba(30, 41, 59, 0.65));
        backdrop-filter: blur(12px);
        border: 1px solid rgba(56, 189, 248, 0.28);
        box-shadow: 0 8px 30px rgba(0, 0, 0, 0.35);
        border-radius: 14px;
        padding: 18px 24px;
        margin-bottom: 16px;
    }
    .topo-node {
        padding: 6px 16px;
        border-radius: 999px;
        font-weight: 600;
        font-size: 0.9rem;
        border: 1px solid;
    }
    .topo-healthy { background: rgba(16, 185, 129, 0.14); color: #34d399; border-color: rgba(16, 185, 129, 0.5); }
    .topo-degraded { background: rgba(245, 158, 11, 0.15); color: #fbbf24; border-color: rgba(245, 158, 11, 0.55); }
    .topo-critical { background: rgba(239, 68, 68, 0.18); color: #f87171; border-color: rgba(239, 68, 68, 0.6); }
    .topo-arrow { color: #64748b; font-weight: 700; font-size: 1.1rem; }
    .svc-card {
        background: rgba(15, 23, 42, 0.72);
        backdrop-filter: blur(10px);
        border: 1px solid rgba(148, 163, 184, 0.16);
        border-radius: 14px;
        padding: 14px 16px 8px 16px;
        margin-bottom: 8px;
    }
    .svc-healthy { border-top: 4px solid #10b981; }
    .svc-degraded { border-top: 4px solid #f59e0b; }
    .svc-critical { border-top: 4px solid #ef4444; }
    .svc-top {
        display: flex;
        justify-content: space-between;
        align-items: center;
        margin-bottom: 6px;
    }
    .svc-name { font-size: 1.08rem; font-weight: 700; color: #f1f5f9; }
    .pill {
        font-size: 0.72rem;
        font-weight: 700;
        padding: 3px 10px;
        border-radius: 999px;
        letter-spacing: 0.4px;
    }
    .pill-healthy { background: rgba(16, 185, 129, 0.18); color: #34d399; }
    .pill-degraded { background: rgba(245, 158, 11, 0.18); color: #fbbf24; }
    .pill-critical { background: rgba(239, 68, 68, 0.2); color: #f87171; }
    div[data-testid="stMetric"] {
        background: rgba(15, 23, 42, 0.65);
        backdrop-filter: blur(8px);
        border: 1px solid rgba(56, 189, 248, 0.14);
        border-radius: 10px;
        padding: 10px 12px;
    }
    div[data-testid="stMetricLabel"] { color: #94a3b8 !important; font-size: 0.8rem !important; }
    div[data-testid="stMetricValue"] { color: #f8fafc !important; font-size: 1.35rem !important; }
</style>
""", unsafe_allow_html=True)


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
st.sidebar.markdown("## 🛡️ Sentinel Control")
st.sidebar.caption("Autonomous AI Operations & Self-Healing")

target_url = st.sidebar.text_input(
    "Target App URL",
    value=os.getenv("TARGET_URL", "http://127.0.0.1:8000"),
    help="Your local or live Render.com Target App URL",
).rstrip("/")

st.sidebar.divider()
auto_heal = st.sidebar.toggle("🤖 Auto-Heal LOW Risk", value=True)
live_monitor = st.sidebar.toggle("📡 Live Monitoring (5s)", value=True)

st.sidebar.divider()
st.sidebar.markdown("### 🧪 Fault Simulator")
st.sidebar.caption("Inject a controlled failure to test AI diagnosis & recovery:")

def trigger_fault(fault_name: str, label: str):
    try:
        requests.post(f"{target_url}/break/{fault_name}", timeout=8)
        st.toast(f"Injected: {label}")
    except Exception:
        st.sidebar.error("Target app is waking up or unreachable. Try again in a few seconds.")

if st.sidebar.button("🔥 Worker CPU Spike (Auto)", width="stretch"):
    trigger_fault("cpu_spike", "Worker CPU Spike")

if st.sidebar.button("🐢 Slow Database Cascade (Auto)", width="stretch"):
    trigger_fault("database_slow", "Slow Database Cascade")

if st.sidebar.button("💥 Bad Update (Approval Gate)", width="stretch"):
    trigger_fault("bad_update", "Buggy Gateway Deployment")


# --- 4. Hero Header ---
st.markdown("""
<div class="sentinel-header" style="width:100%; text-align:center; padding:16px 24px; margin-bottom:16px;">
  <div style="font-size:2rem; font-weight:800; color:#f8fafc; letter-spacing:1px; line-height:1.2;">
    🛡️ PROJECT SENTINEL
  </div>
  <div style="font-size:1rem; font-weight:500; color:#38bdf8; margin-top:4px;">
    Autonomous AI Operations Center
  </div>
</div>
""", unsafe_allow_html=True)


# --- 5. Smooth Auto-Updating Live Panel ---
@st.fragment(run_every=5 if live_monitor else None)
def live_dashboard():
    try:
        snapshot = requests.get(f"{target_url}/status", timeout=8).json()
        services = snapshot["services"]
    except Exception:
        st.error(f"❌ Cannot reach Target App at `{target_url}`. If using Render free tier, open the URL once to wake it up.")
        return

    def detect_anomaly(services_dict, history):
        for name, s in services_dict.items():
            if s["status"] != "healthy" or s["cpu"] > 80 or s["latency_ms"] > 500 or s["error_rate"] > 10:
                return True, f"{name.capitalize()} abnormal (status={s['status']}, CPU={s['cpu']}%, latency={s['latency_ms']}ms, errors={s['error_rate']}%)"

        if len(history) >= 5:
            avg_gw = sum(p["gateway_ms"] for p in history[-5:]) / 5
            if services_dict["gateway"]["latency_ms"] > max(300, avg_gw * 2.5):
                return True, "Statistical latency spike detected above rolling baseline"

        return False, "All systems operating within normal parameters"

    st.session_state.metrics_history.append({
        "time": datetime.now().strftime("%H:%M:%S"),
        "gateway_ms": services["gateway"]["latency_ms"],
        "worker_ms": services["worker"]["latency_ms"],
        "database_ms": services["database"]["latency_ms"],
        "gateway_cpu": services["gateway"]["cpu"],
        "worker_cpu": services["worker"]["cpu"],
        "database_cpu": services["database"]["cpu"],
    })
    st.session_state.metrics_history = st.session_state.metrics_history[-30:]

    is_broken, reason = detect_anomaly(services, st.session_state.metrics_history)
    inc = st.session_state.active_incident

    if is_broken and inc is None:
        with st.spinner("🧠 Anomaly detected — Gemini AI is correlating logs and dependencies..."):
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
            requests.post(f"{target_url}/fix/{action}", timeout=8)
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
            st.session_state.last_report = {**diag, "action_taken": inc["action_taken"], "time": datetime.now().strftime("%H:%M:%S")}
            st.session_state.active_incident = None
            inc = None
            st.toast("✅ Recovery verified! All services healthy.")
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

    # --- Live Service Dependency Topology (Left) & Capabilities (Right) ---
    def topo_cls(st_name):
        return f"topo-{st_name}" if st_name in ("healthy", "degraded", "critical") else "topo-critical"

    gw_s = services["gateway"]["status"]
    wk_s = services["worker"]["status"]
    db_s = services["database"]["status"]

    st.markdown(f"""
    <div style="display:flex; align-items:stretch; gap:12px; margin-bottom:18px;">
      <div style="flex:1.75; background:rgba(15,23,42,0.85); border:1px solid #1e293b; border-radius:12px; padding:14px 20px; display:flex; align-items:center; justify-content:center; gap:10px; white-space:nowrap;">
        <span style="color:#94a3b8; font-size:0.82rem; font-weight:700; letter-spacing:0.6px; margin-right:4px;">DEPENDENCY MAP:</span>
        <span class="topo-node {topo_cls(gw_s)}" style="padding:7px 14px; font-size:0.88rem;">🌐 Gateway ({gw_s.upper()})</span>
        <span class="topo-arrow" style="font-size:1rem;">──▶</span>
        <span class="topo-node {topo_cls(wk_s)}" style="padding:7px 14px; font-size:0.88rem;">⚙️ Worker ({wk_s.upper()})</span>
        <span class="topo-arrow" style="font-size:1rem;">──▶</span>
        <span class="topo-node {topo_cls(db_s)}" style="padding:7px 14px; font-size:0.88rem;">🗄️ Database ({db_s.upper()})</span>
      </div>
      <div style="flex:1; background:rgba(15,23,42,0.8); border:1px solid #1e293b; border-radius:12px; padding:12px 24px; display:flex; align-items:center; justify-content:center;">
        <ul style="margin:0; padding-left:18px; color:#cbd5e1; font-size:0.88rem; line-height:1.7;">
          <li>Closed-Loop Infrastructure Monitoring</li>
          <li>Statistical Anomaly Detection</li>
          <li>Gemini AI Root Cause Analysis</li>
          <li>Guardrailed Self-Healing</li>
        </ul>
      </div>
    </div>
    """, unsafe_allow_html=True)

    # --- Top Status Banner ---
    if inc and inc["state"] == "AWAITING_APPROVAL":
        st.warning("⚠️ **INCIDENT ACTIVE — HUMAN APPROVAL REQUIRED FOR HIGH-RISK REMEDIATION**")
    elif inc and inc["state"] == "VERIFYING":
        st.info("🔄 **REMEDIATION EXECUTED — VERIFYING POST-RECOVERY HEALTH...**")
    elif is_broken:
        st.error(f"🚨 **ANOMALY DETECTED:** {reason}")
    else:
        st.success("✅ **ALL SYSTEMS OPERATIONAL — CONTINUOUS AI MONITORING ACTIVE**")

    # --- 4 Aligned KPI Summary Cards ---
    hist_df = load_history()
    resolved_count = int((hist_df["status"] == "RESOLVED").sum()) if not hist_df.empty else 0
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("System State", "INCIDENT" if (is_broken or inc) else "HEALTHY")
    k2.metric("Gateway Latency", f"{int(services['gateway']['latency_ms'])} ms")
    k3.metric("Resolved Incidents", f"{resolved_count}")
    k4.metric("Auto-Heal Guard", "ON (Safe Only)" if auto_heal else "MANUAL")

    st.write("")

    # --- 3 Equal-Height Service Health Cards ---
    c1, c2, c3 = st.columns(3, gap="medium")
    for col, name, icon in [(c1, "gateway", "🌐"), (c2, "worker", "⚙️"), (c3, "database", "🗄️")]:
        s = services[name]
        st_name = s["status"] if s["status"] in ("healthy", "degraded", "critical") else "critical"
        with col:
            st.markdown(f"""
            <div class="svc-card svc-{st_name}">
                <div class="svc-top">
                    <span class="svc-name">{icon} {name.capitalize()}</span>
                    <span class="pill pill-{st_name}">{st_name.upper()}</span>
                </div>
            </div>
            """, unsafe_allow_html=True)

            m1, m2, m3 = st.columns(3)
            m1.metric("CPU", f"{round(s['cpu'])}%")
            m2.metric("Latency", f"{round(s['latency_ms'])}ms")
            m3.metric("Errors", f"{round(s['error_rate'])}%")

            with st.expander("View Service Logs"):
                st.code("\n".join(s["logs"]), language="text")

    st.write("")

    # --- AI Copilot Investigation & Action Panel ---
    if inc is not None:
        diag = inc["diagnosis"]
        with st.container(border=True):
            st.subheader("🧠 AI Root Cause Analysis & Remediation Plan")
            a1, a2, a3, a4 = st.columns(4)
            a1.metric("Root Cause Service", diag["affected_service"].upper())
            a2.metric("Recommended Fix", diag["fix_action"])
            a3.metric("Risk Classification", diag["risk_level"])
            a4.metric("AI Confidence", f"{int(diag['confidence'] * 100)}%")

            st.markdown(f"**Diagnosis ({diag['model_used']}):** {diag['root_cause']}")
            st.markdown("**Supporting Evidence:**")
            for ev in diag["evidence"]:
                st.markdown(f"- `{ev}`")

            if inc["state"] == "AWAITING_APPROVAL":
                b1, b2 = st.columns(2)
                if b1.button(f"✅ Approve & Execute `{diag['fix_action']}`", type="primary", width="stretch"):
                    requests.post(f"{target_url}/fix/{diag['fix_action']}", timeout=8)
                    inc["state"] = "VERIFYING"
                    inc["action_taken"] = f"{diag['fix_action']} (HUMAN APPROVED)"
                    st.rerun(scope="fragment")
                if b2.button("❌ Reject Action", width="stretch"):
                    save_incident(diag["affected_service"], diag["root_cause"], f"{diag['fix_action']} (REJECTED)", diag["risk_level"], "REJECTED")
                    st.session_state.active_incident = None
                    st.rerun(scope="fragment")

    elif st.session_state.last_report is not None:
        rep = st.session_state.last_report
        with st.container(border=True):
            st.markdown(f"#### 📋 Latest Verified Recovery ({rep['time']})")
            st.markdown(
                f"**Affected:** `{rep['affected_service']}` &nbsp;|&nbsp; "
                f"**Action:** `{rep['action_taken']}` &nbsp;|&nbsp; "
                f"**Outcome:** `VERIFIED RESOLVED ✅`"
            )
            st.write(f"**AI Root Cause:** {rep['root_cause']}")
            with st.expander("Show Cited Evidence"):
                for ev in rep["evidence"]:
                    st.markdown(f"- `{ev}`")

    # --- Two Interactive Smooth Altair Area Charts (Zoom & Pan Enabled) ---
    st.divider()
    df_chart = pd.DataFrame(st.session_state.metrics_history).tail(20).copy()
    df_chart["ts"] = pd.to_datetime(df_chart["time"], format="%H:%M:%S")

    def build_telemetry_chart(df_long, y_col, y_title, threshold_val, threshold_label):
        color_scale = alt.Scale(
            domain=["Gateway", "Worker", "Database"],
            range=["#38bdf8", "#c084fc", "#34d399"],
        )
        base = alt.Chart(df_long).encode(
            x=alt.X(
                "ts:T",
                title=None,
                axis=alt.Axis(format="%H:%M:%S", labelAngle=0, labelOverlap=True, labelColor="#94a3b8", tickColor="#334155", domainColor="#334155"),
            ),
            y=alt.Y(
                f"{y_col}:Q",
                title=y_title,
                scale=alt.Scale(zero=True),
                axis=alt.Axis(labelColor="#94a3b8", titleColor="#cbd5e1", gridColor="#1e293b", domainColor="#334155"),
            ),
            color=alt.Color(
                "Service:N",
                scale=color_scale,
                legend=alt.Legend(orient="bottom", title=None, labelColor="#cbd5e1"),
            ),
            tooltip=[
                alt.Tooltip("ts:T", title="Time", format="%H:%M:%S"),
                "Service:N",
                alt.Tooltip(f"{y_col}:Q", format=".1f"),
            ],
        )
        area_line = base.mark_area(interpolate="monotone", opacity=0.18, line={"strokeWidth": 2.5})
        limit_rule = alt.Chart(pd.DataFrame({"limit": [threshold_val]})).mark_rule(
            color="#ef4444", strokeDash=[6, 4], strokeWidth=1.6
        ).encode(y="limit:Q")
        limit_text = alt.Chart(pd.DataFrame({"limit": [threshold_val], "label": [threshold_label]})).mark_text(
            x=8, align="left", dy=-8, color="#f87171", fontSize=11, fontWeight="bold"
        ).encode(y="limit:Q", text="label:N")

        return (
            (area_line + limit_rule + limit_text)
            .properties(height=280)
            .interactive()
            .configure(background="transparent")
            .configure_view(strokeWidth=0)
        )

    lat_df = df_chart.rename(
        columns={"gateway_ms": "Gateway", "worker_ms": "Worker", "database_ms": "Database"}
    ).melt(id_vars=["ts"], value_vars=["Gateway", "Worker", "Database"], var_name="Service", value_name="Latency")

    cpu_df = df_chart.rename(
        columns={"gateway_cpu": "Gateway", "worker_cpu": "Worker", "database_cpu": "Database"}
    ).melt(id_vars=["ts"], value_vars=["Gateway", "Worker", "Database"], var_name="Service", value_name="CPU")

    ch1, ch2 = st.columns(2, gap="medium")
    with ch1:
        with st.container(border=True):
            st.markdown("#### 📈 Service Response Latency (ms)")
            st.altair_chart(build_telemetry_chart(lat_df, "Latency", "Latency (ms)", 500, "500ms Alert Limit"), width="stretch")

    with ch2:
        with st.container(border=True):
            st.markdown("#### ⚡ Service CPU Utilization (%)")
            st.altair_chart(build_telemetry_chart(cpu_df, "CPU", "CPU (%)", 80, "80% Alert Limit"), width="stretch")

    # --- Full-Width Audit History Table (No Cut-Off Columns) ---
    st.divider()
    st.subheader("📋 Past Issues & Recovery History")
    if hist_df.empty:
        st.info("No incidents recorded yet. Trigger a fault from the left sidebar to watch Sentinel respond!")
    else:
        st.dataframe(
            hist_df[["timestamp", "affected_service", "action_taken", "risk_level", "status", "root_cause"]],
            width="stretch",
            hide_index=True,
        )


live_dashboard()
