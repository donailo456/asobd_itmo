from clickhouse import literal


class UsersRepository:
    def __init__(self, db):
        self.db = db

    def get(self, user_id):
        return self.db.one(
            f"SELECT * FROM dim_users_dist WHERE id={user_id} LIMIT 1 SETTINGS final=1"
        )


class RealtyRepository:
    def __init__(self, db):
        self.db = db

    def get(self, realty_id):
        return self.db.one(
            "SELECT id,address,square,type,number,rooms,floor,porch "
            f"FROM dim_realty_dist WHERE id={realty_id} LIMIT 1"
        )


class TariffsRepository:
    def __init__(self, db):
        self.db = db

    def active_on(self, day):
        timestamp = literal(day + " 00:00:00")
        return self.db.one(
            "SELECT id,name,price_day_kwph,price_night_kwph,valid_from,valid_to "
            "FROM dim_tariffs_dist "
            f"WHERE valid_from <= {timestamp} AND valid_to > {timestamp} "
            "ORDER BY valid_from DESC LIMIT 1 SETTINGS final=1"
        )


class ReadingsRepository:
    def __init__(self, db):
        self.db = db

    def list_for_realty(self, realty_id, date_from, date_to):
        return self.db.rows(
            "SELECT reading_date,user_id,tariff_id,gauge_id,day_kw,night_kw "
            f"FROM fact_meter_readings_dist WHERE realty_id={realty_id} "
            f"AND reading_date BETWEEN {literal(date_from)} AND {literal(date_to)} "
            "ORDER BY reading_date SETTINGS final=1"
        )


class InvoicesRepository:
    def __init__(self, db):
        self.db = db

    def count_for_realty(self, realty_id):
        return self.db.one(
            f"SELECT count() AS count FROM fact_invoice_dist WHERE realty_id={realty_id}"
        )["count"]

    def list_for_realty(self, realty_id, limit, offset):
        return self.db.rows(
            "SELECT tariff_id,gauge_id,day_kw,night_kw,price,deadline,created_at "
            f"FROM fact_invoice_dist WHERE realty_id={realty_id} "
            f"ORDER BY created_at DESC LIMIT {limit} OFFSET {offset}"
        )


class PaymentsRepository:
    def __init__(self, db):
        self.db = db

    def count_for_realty(self, realty_id):
        return self.db.one(
            f"SELECT count() AS count FROM fact_payments_dist WHERE realty_id={realty_id}"
        )["count"]

    def list_for_realty(self, realty_id, limit, offset):
        return self.db.rows(
            "SELECT price,invoice_deadline,created_at FROM fact_payments_dist "
            f"WHERE realty_id={realty_id} "
            "ORDER BY created_at DESC, invoice_deadline DESC, price DESC "
            f"LIMIT {limit} OFFSET {offset}"
        )


class Repositories:
    def __init__(self, db):
        self.users = UsersRepository(db)
        self.realty = RealtyRepository(db)
        self.tariffs = TariffsRepository(db)
        self.readings = ReadingsRepository(db)
        self.invoices = InvoicesRepository(db)
        self.payments = PaymentsRepository(db)
