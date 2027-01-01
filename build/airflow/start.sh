#!/usr/bin/env bash
set -euo pipefail

umask 077
cp /opt/airflow/config/passwords.json "$AIRFLOW__CORE__SIMPLE_AUTH_MANAGER_PASSWORDS_FILE"

airflow db migrate
connections=$(mktemp /tmp/energosbyt-connections.XXXXXXXX.json)
trap 'unlink "$connections"' EXIT
python /opt/airflow/config/connections.py "$connections"
airflow connections import --overwrite "$connections"
unlink "$connections"
trap - EXIT

umask 002

airflow api-server --host 0.0.0.0 &
api=$!
airflow scheduler &
scheduler=$!
airflow dag-processor &
processor=$!

trap 'kill "$api" "$scheduler" "$processor" 2>/dev/null || true; wait || true' EXIT
trap 'exit 143' TERM
trap 'exit 130' INT
wait -n
