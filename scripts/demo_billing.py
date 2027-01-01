import sys

from cluster import clickhouse

ORPHAN_ID = 999_999
DEADLINE = "2023-12-10"
CREATED_AT = "2023-12-11 12:00:00"
ORPHAN_FILTER = (
    f"realty_id = {ORPHAN_ID} AND user_id = 1 AND price = 100 "
    f"AND invoice_deadline = '{DEADLINE}' AND created_at = '{CREATED_AT}'"
)


def add_orphan():
    clickhouse(f"""
        INSERT INTO energosbyt.fact_payments_dist
        SETTINGS distributed_foreground_insert = 1, insert_quorum = 2, insert_deduplicate = 0
        SELECT {ORPHAN_ID}, 1, 100, toDate('{DEADLINE}'), toDateTime('{CREATED_AT}')
        WHERE NOT EXISTS (
            SELECT 1 FROM energosbyt.fact_payments_dist WHERE {ORPHAN_FILTER}
        )
    """)


def remove_orphan():
    for table in ("fact_payments", "bad_payments"):
        clickhouse(f"""
            ALTER TABLE energosbyt.{table} ON CLUSTER energosbyt
            DELETE WHERE {ORPHAN_FILTER} SETTINGS mutations_sync = 2
        """)


if __name__ == "__main__":
    {"orphan": add_orphan, "fix": remove_orphan}[sys.argv[1]]()
