import json
from datetime import date
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from airflow.sdk import Connection

from energosbyt_billing_pipeline import queries


def next_month(month):
    return date(month.year + month.month // 12, month.month % 12 + 1, 1)


class BillingRepository:
    def __init__(self, month):
        self.month = date.fromisoformat(month)
        self.deadline_month = next_month(self.month)
        self.connection = Connection.get("energosbyt_ch")

    def _query(self, sql):
        connection = self.connection
        params = urlencode({
            "database": connection.schema,
            "param_billing_month": self.month,
            "param_deadline_from": self.deadline_month,
            "param_deadline_to": next_month(self.deadline_month),
            "wait_end_of_query": 1,
        })
        request = Request(
            f"http://{connection.host}:{connection.port}/?{params}",
            data=sql.encode(),
            headers={
                "X-ClickHouse-User": connection.login,
                "X-ClickHouse-Key": connection.password or "",
            },
        )
        try:
            with urlopen(request, timeout=240) as response:
                return response.read()
        except HTTPError as error:
            detail = error.read().decode(errors="replace")
            raise RuntimeError(f"ClickHouse HTTP {error.code}: {detail}") from None

    def _aggregates(self, sql):
        values = json.loads(self._query(sql + " FORMAT JSONEachRow"))
        return {key: int(value) for key, value in values.items()}

    def _drop_partition(self, table, month):
        self._query(
            f"ALTER TABLE {table} ON CLUSTER energosbyt DROP PARTITION {month:%Y%m} "
            "SETTINGS alter_sync = 2, distributed_ddl_output_mode = 'throw'"
        )

    def refresh(self):
        self._drop_partition("mart_billing", self.month)
        self._query(queries.BUILD_MART)

    def invoice_totals(self):
        return self._aggregates(queries.INVOICE_TOTALS)

    def mart_totals(self):
        return self._aggregates(queries.MART_TOTALS)

    def count_orphans(self):
        return self._aggregates(f"SELECT count() AS orphans {queries.ORPHANS}")["orphans"]

    def quarantine(self):
        self._drop_partition("bad_payments", self.deadline_month)
        self._query(queries.WRITE_ORPHANS)
