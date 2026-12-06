import csv
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from pathlib import Path


@dataclass(frozen=True)
class Invoice:
    realty_id: int
    user_id: int
    price: int
    deadline: date


class Dataset:
    def __init__(self, directory=Path("/data")):
        self.directory = directory

    def rows(self, table):
        with (self.directory / f"{table}.csv").open(encoding="utf-8", newline="") as source:
            yield from csv.reader(source)

    def objects(self):
        return sorted(int(row[0]) for row in self.rows("dim_realty"))

    def installations(self):
        gauges = defaultdict(list)
        for gauge_id, realty_id, created_at, sign, _ in self.rows("fact_gauge_bindings"):
            if sign == "1":
                gauges[int(realty_id)].append((date.fromisoformat(created_at[:10]), int(gauge_id)))
        return {realty_id: sorted(values, reverse=True) for realty_id, values in gauges.items()}

    def invoices(self):
        for realty_id, user_id, _, _, _, _, price, deadline, _ in self.rows("fact_invoice"):
            yield Invoice(int(realty_id), int(user_id), int(price), date.fromisoformat(deadline))
