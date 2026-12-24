"""Generate the Airflow import file from the Compose environment."""
import json
import os
import sys
from pathlib import Path

connection = {
    "conn_type": "http",
    "host": "energosbyt_ch1",
    "port": 8123,
    "schema": os.environ["CLICKHOUSE_DATABASE"],
    "login": os.environ["CLICKHOUSE_USER"],
    "password": os.environ["CLICKHOUSE_PASSWORD"],
}
Path(sys.argv[1]).write_text(json.dumps({"energosbyt_ch": connection}))
