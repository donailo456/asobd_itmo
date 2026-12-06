import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SHARDS = range(1, 4)
COMPOSE = ("docker", "compose", "--env-file", ".env.local")


def exec_service(service, *command, **kwargs):
    return subprocess.run(
        (*COMPOSE, "exec", "-T", service, *command), cwd=ROOT,
        check=True, **kwargs,
    ).stdout


def clickhouse(sql, node=1, **kwargs):
    return exec_service(
        f"energosbyt_ch{node}", "sh", "-c",
        'exec clickhouse-client --user "$CLICKHOUSE_USER" '
        '--password "$CLICKHOUSE_PASSWORD" "$@"',
        "clickhouse-client", "--multiquery", "--query", sql, **kwargs,
    )


def kafka(command, *args, **kwargs):
    return exec_service(
        "energosbyt_kafka", command, "--bootstrap-server", "localhost:9092",
        *args, **kwargs,
    )
