import subprocess
import sys
import time
from string import Template

from cluster import ROOT, SHARDS, clickhouse, exec_service, kafka

TOPICS = tuple(f"{stream}_shard{shard}" for shard in SHARDS for stream in ("gauges", "payments"))


def create_schema():
    for filename in ("schema.sql", "distributed.sql", "billing.sql"):
        clickhouse((ROOT / "sql" / filename).read_text())


def create_kafka_schema():
    for topic in TOPICS:
        kafka("kafka-topics", "--create", "--if-not-exists", "--topic", topic,
              "--partitions", "1", "--replication-factor", "1")
    template = Template((ROOT / "sql" / "kafka.sql").read_text())
    for shard in SHARDS:
        clickhouse(template.substitute(shard=shard), node=2 * shard - 1)


def remove_consumers():
    for shard in SHARDS:
        node = 2 * shard - 1
        for target, source in (("meter_readings", "gauge_readings"), ("payments", "payments")):
            clickhouse(
                f"DROP TABLE IF EXISTS energosbyt.mv_kafka_to_{target}_shard{shard} SYNC; "
                f"DROP TABLE IF EXISTS energosbyt.kafka_{source}_shard{shard} SYNC",
                node=node,
            )


def delete_topics():
    for topic in TOPICS:
        kafka("kafka-topics", "--delete", "--if-exists", "--topic", topic)
    for _ in range(15):
        remaining = kafka("kafka-topics", "--list", capture_output=True, text=True).splitlines()
        if not set(remaining).intersection(TOPICS):
            return
        time.sleep(1)
    raise RuntimeError("Kafka topics are still being deleted")


def delete_groups():
    expected = {f"clickhouse_{topic}" for topic in TOPICS}
    for _ in range(15):
        groups = kafka("kafka-consumer-groups", "--list", capture_output=True, text=True).splitlines()
        remaining = sorted(expected.intersection(groups))
        if not remaining:
            return
        # Recently disconnected consumers may still be registered until their session expires.
        args = [argument for group in remaining for argument in ("--group", group)]
        try:
            kafka("kafka-consumer-groups", "--delete", *args, capture_output=True)
        except subprocess.CalledProcessError as error:
            print(error.stdout.decode().strip(), file=sys.stderr)
        time.sleep(2)
    raise RuntimeError("Kafka consumer groups are still registered")


def clean_keeper_queue():
    completed = clickhouse(
        "SELECT entry FROM system.distributed_ddl_queue GROUP BY entry "
        "HAVING count() = 6 AND countIf(status = 'Finished') = 6 FORMAT TSV",
        capture_output=True, text=True,
    )
    for entry in completed.splitlines():
        exec_service(
            "energosbyt_keeper1", "clickhouse-keeper-client", "--port", "9181",
            "--query", f"rmr /clickhouse/task_queue/ddl/{entry}",
        )


def teardown():
    remove_consumers()
    clickhouse("DROP DATABASE IF EXISTS energosbyt ON CLUSTER energosbyt SYNC")
    exec_service(
        "energosbyt_keeper1", "clickhouse-keeper-client", "--port", "9181",
        "--query", "rmr /clickhouse/tables",
    )
    clean_keeper_queue()
    delete_topics()
    delete_groups()


if __name__ == "__main__":
    {"schema": create_schema, "kafka-schema": create_kafka_schema, "teardown": teardown}[sys.argv[1]]()
