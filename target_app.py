from fastapi import FastAPI, HTTPException
from datetime import datetime
import random

app = FastAPI(title="Project Sentinel - Target App")

# 1. Our Python Dictionary storing the 3 simulated services
services = {
    "gateway": {
        "status": "healthy",
        "cpu": 18.0,
        "latency_ms": 40.0,
        "error_rate": 0.0,
        "version": "v1.0",
        "logs": ["INFO: Gateway started normally"]
    },
    "worker": {
        "status": "healthy",
        "cpu": 25.0,
        "latency_ms": 60.0,
        "error_rate": 0.0,
        "version": "v1.0",
        "logs": ["INFO: Worker queue idle"]
    },
    "database": {
        "status": "healthy",
        "cpu": 20.0,
        "latency_ms": 15.0,
        "error_rate": 0.0,
        "version": "v1.0",
        "logs": ["INFO: Database connections OK"]
    }
}

# Helper function to add a timestamped log line (keeps last 8 logs)
def add_log(service_name: str, message: str):
    now = datetime.now().strftime("%H:%M:%S")
    services[service_name]["logs"].append(f"[{now}] {message}")
    services[service_name]["logs"] = services[service_name]["logs"][-8:]


# 2. Home route (just to check the server is alive)
@app.get("/")
def home():
    return {"message": "Target App is running! Go to /docs to test it."}


# 3. GET /status -> Sentinel calls this every few seconds to monitor the app
@app.get("/status")
def get_status():
    # Add tiny realistic fluctuations so graphs look alive
    live_view = {}
    for name, data in services.items():
        live_view[name] = {
            "status": data["status"],
            "cpu": round(max(1.0, min(100.0, data["cpu"] + random.uniform(-2, 2))), 1),
            "latency_ms": round(max(5.0, data["latency_ms"] + random.uniform(-5, 5)), 1),
            "error_rate": data["error_rate"],
            "version": data["version"],
            "logs": data["logs"]
        }

    return {
        "timestamp": datetime.now().isoformat(),
        "dependencies": "gateway -> worker -> database",
        "services": live_view
    }


# 4. POST /break/{problem} -> Simulates real failures for your demo!
@app.post("/break/{problem}")
def break_service(problem: str):
    if problem == "cpu_spike":
        services["worker"]["status"] = "critical"
        services["worker"]["cpu"] = 97.0
        services["worker"]["latency_ms"] = 1800.0
        services["gateway"]["status"] = "degraded"
        services["gateway"]["latency_ms"] = 1850.0
        add_log("worker", "ERROR: Memory/CPU loop detected - 97% CPU utilization")
        add_log("gateway", "WARN: Upstream timeout waiting for worker")
        return {"message": "Injected CPU spike in worker!"}

    elif problem == "database_slow":
        services["database"]["status"] = "critical"
        services["database"]["cpu"] = 85.0
        services["database"]["latency_ms"] = 2400.0
        services["worker"]["status"] = "degraded"
        services["worker"]["latency_ms"] = 2500.0
        services["gateway"]["status"] = "degraded"
        services["gateway"]["latency_ms"] = 2600.0
        add_log("database", "ERROR: Query lock & full cache - response > 2400ms")
        add_log("worker", "WARN: Database connection pool slow")
        return {"message": "Injected slow database cascade!"}

    elif problem == "bad_update":
        services["gateway"]["status"] = "critical"
        services["gateway"]["version"] = "v1.1-buggy"
        services["gateway"]["error_rate"] = 65.0
        add_log("gateway", "CRITICAL: Deployment v1.1-buggy throwing HTTP 500 NullPointer")
        return {"message": "Injected bad deployment in gateway!"}

    else:
        raise HTTPException(
            status_code=400,
            detail="Unknown problem. Try: cpu_spike, database_slow, or bad_update"
        )


# 5. POST /fix/{action} -> The AI calls these endpoints to heal the app!
@app.post("/fix/{action}")
def fix_service(action: str):
    if action == "restart_worker":
        services["worker"]["status"] = "healthy"
        services["worker"]["cpu"] = 25.0
        services["worker"]["latency_ms"] = 60.0
        services["gateway"]["status"] = "healthy"
        services["gateway"]["latency_ms"] = 40.0
        add_log("worker", "RECOVERY: Worker restarted cleanly by Sentinel")
        add_log("gateway", "INFO: Upstream worker latency normal")
        return {"message": "Worker restarted!"}

    elif action == "clear_cache":
        services["database"]["status"] = "healthy"
        services["database"]["cpu"] = 20.0
        services["database"]["latency_ms"] = 15.0
        services["worker"]["status"] = "healthy"
        services["worker"]["latency_ms"] = 60.0
        services["gateway"]["status"] = "healthy"
        services["gateway"]["latency_ms"] = 40.0
        add_log("database", "RECOVERY: Cache cleared and locks released by Sentinel")
        return {"message": "Database cache cleared!"}

    elif action == "rollback":
        services["gateway"]["status"] = "healthy"
        services["gateway"]["version"] = "v1.0"
        services["gateway"]["error_rate"] = 0.0
        add_log("gateway", "RECOVERY: Rolled back to stable v1.0 by Sentinel")
        return {"message": "Gateway rolled back to v1.0!"}

    else:
        raise HTTPException(
            status_code=400,
            detail="Unknown action. Try: restart_worker, clear_cache, or rollback"
        )