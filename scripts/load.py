from cluster import ROOT, clickhouse

TABLES = (
    "dim_realty", "dim_gauges", "dim_tariffs", "dim_users",
    "fact_gauge_bindings", "fact_invoice",
)


def load():
    paths = {table: ROOT / "data" / f"{table}.csv" for table in TABLES}
    for path in paths.values():
        if not path.is_file():
            raise SystemExit(f"Missing {path}; run make gen first")

    for table, path in paths.items():
        print("Loading", table, flush=True)
        clickhouse(f"TRUNCATE TABLE energosbyt.{table} ON CLUSTER energosbyt SYNC")
        with path.open("rb") as source:
            clickhouse(
                f"INSERT INTO energosbyt.{table}_dist "
                "SETTINGS distributed_foreground_insert=1, insert_deduplicate=0 FORMAT CSV",
                stdin=source,
            )


if __name__ == "__main__":
    load()
