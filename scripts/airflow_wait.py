import json
import subprocess
import time

from cluster import exec_service

HEALTH_URL = "http://localhost:8080/api/v2/monitor/health"
COMPONENTS = ("metadatabase", "scheduler", "dag_processor")


def main():
    deadline = time.monotonic() + 240
    while time.monotonic() < deadline:
        try:
            health = json.loads(exec_service(
                "energosbyt_airflow", "curl", "-fsS", "--max-time", "5", HEALTH_URL,
                capture_output=True,
            ))
            if all(health.get(component, {}).get("status") == "healthy" for component in COMPONENTS):
                print("Airflow is ready")
                return
        except (subprocess.CalledProcessError, ValueError):
            pass
        time.sleep(3)
    raise SystemExit("Airflow metadata database, scheduler or DAG processor did not become ready")


if __name__ == "__main__":
    main()
