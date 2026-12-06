from errors import NotFound


class EnergosbytService:
    def __init__(self, repositories):
        self.repos = repositories

    def get_user(self, user_id):
        row = self.repos.users.get(user_id)
        if row is None:
            raise NotFound()
        return {key: row[key] for key in ("id", "fio", "phone", "phone_prev")}

    def get_realty(self, realty_id):
        row = self.repos.realty.get(realty_id)
        if row is None:
            raise NotFound()
        return row

    def list_readings(self, realty_id, date_from, date_to):
        self.get_realty(realty_id)
        readings = self.repos.readings.list_for_realty(realty_id, date_from, date_to)
        return {"readings": readings, "count": len(readings)}

    def list_invoices(self, realty_id, limit, offset):
        self.get_realty(realty_id)
        count = self.repos.invoices.count_for_realty(realty_id)
        invoices = self.repos.invoices.list_for_realty(realty_id, limit, offset)
        return {"invoices": invoices, "count": count}

    def get_tariff(self, day):
        row = self.repos.tariffs.active_on(day)
        if row is None:
            raise NotFound()
        return row

    def list_payments(self, realty_id, limit, offset):
        self.get_realty(realty_id)
        count = self.repos.payments.count_for_realty(realty_id)
        payments = self.repos.payments.list_for_realty(realty_id, limit, offset)
        return {"payments": payments, "count": count}
