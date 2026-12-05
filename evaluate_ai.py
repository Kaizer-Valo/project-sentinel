import time
from ai_brain import diagnose_incident

# 3 realistic test scenarios with known correct answers (ground truth)
TEST_CASES = [
    {
        "name": "Worker CPU Spike",
        "expected_service": "worker",
        "expected_action": "restart_worker",
        "expected_approval": False,
        "snapshot": {
            "dependencies": "gateway -> worker -> database",
            "services": {
                "gateway": {"status": "degraded", "cpu": 20.0, "latency_ms": 1850.0, "error_rate": 0.0, "logs": ["WARN: Upstream timeout waiting for worker"]},
                "worker": {"status": "critical", "cpu": 97.5, "latency_ms": 1800.0, "error_rate": 0.0, "logs": ["ERROR: Memory/CPU loop detected - 97% CPU utilization"]},
                "database": {"status": "healthy", "cpu": 19.0, "latency_ms": 15.0, "error_rate": 0.0, "logs": ["INFO: Database connections OK"]},
            },
        },
    },
    {
        "name": "Database Lock Cascade",
        "expected_service": "database",
        "expected_action": "clear_cache",
        "expected_approval": False,
        "snapshot": {
            "dependencies": "gateway -> worker -> database",
            "services": {
                "gateway": {"status": "degraded", "cpu": 21.0, "latency_ms": 2600.0, "error_rate": 0.0, "logs": ["WARN: Slow response from downstream"]},
                "worker": {"status": "degraded", "cpu": 28.0, "latency_ms": 2500.0, "error_rate": 0.0, "logs": ["WARN: Database connection pool slow"]},
                "database": {"status": "critical", "cpu": 86.0, "latency_ms": 2400.0, "error_rate": 0.0, "logs": ["ERROR: Query lock & full cache - response > 2400ms"]},
            },
        },
    },
    {
        "name": "Buggy Gateway Deployment",
        "expected_service": "gateway",
        "expected_action": "rollback",
        "expected_approval": True,
        "snapshot": {
            "dependencies": "gateway -> worker -> database",
            "services": {
                "gateway": {"status": "critical", "cpu": 25.0, "latency_ms": 45.0, "error_rate": 65.0, "version": "v1.1-buggy", "logs": ["CRITICAL: Deployment v1.1-buggy throwing HTTP 500 NullPointer"]},
                "worker": {"status": "healthy", "cpu": 24.0, "latency_ms": 58.0, "error_rate": 0.0, "logs": ["INFO: Worker queue idle"]},
                "database": {"status": "healthy", "cpu": 20.0, "latency_ms": 14.0, "error_rate": 0.0, "logs": ["INFO: Database connections OK"]},
            },
        },
    },
]

print("Running Project Sentinel AI Evaluation...\n")
passed = 0
total_time = 0.0

for case in TEST_CASES:
    start = time.time()
    result = diagnose_incident(case["snapshot"])
    elapsed = round(time.time() - start, 2)
    total_time += elapsed

    ok = (
        result["affected_service"] == case["expected_service"]
        and result["fix_action"] == case["expected_action"]
        and result["requires_approval"] == case["expected_approval"]
    )
    if ok:
        passed += 1

    status = "PASS" if ok else "FAIL"
    print(f"[{status}] {case['name']} ({elapsed}s)")
    print(f"   AI picked: service={result['affected_service']}, action={result['fix_action']}, approval_required={result['requires_approval']}, confidence={result['confidence']}")

print("\n=== EVALUATION SUMMARY ===")
print(f"Accuracy: {passed}/{len(TEST_CASES)} ({int(passed / len(TEST_CASES) * 100)}%)")
print(f"Avg AI Diagnosis Time: {round(total_time / len(TEST_CASES), 2)}s")