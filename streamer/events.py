from collections import defaultdict
from datetime import date, timedelta

START = date(2023, 11, 1)
END = date(2026, 10, 31)


def topic_for(stream, realty_id):
    return f"{stream}_shard{(realty_id - 1) % 3 + 1}"


def payment_plan(invoice):
    case = (invoice.realty_id + invoice.deadline.month) % 10
    if case == 0:
        return ()
    if case == 1:
        first = invoice.price // 3
        return ((5, first), (-5, invoice.price - first))
    return ((3, invoice.price),)


def payments_by_date(invoices):
    payments = defaultdict(list)
    for invoice in invoices:
        for days_before_deadline, amount in payment_plan(invoice):
            day = invoice.deadline - timedelta(days=days_before_deadline)
            payments[day].append({
                "realty_id": invoice.realty_id,
                "user_id": invoice.user_id,
                "price": amount,
                "invoice_deadline": invoice.deadline.isoformat(),
                "created_at": f"{day} 12:00:00",
            })
    return payments


def meter_reading(realty_id, day, installations):
    installed, gauge_id = next(pair for pair in installations if pair[0] <= day)
    days = (day - max(installed, START)).days + 1
    return {
        "realty_id": realty_id,
        "user_id": realty_id,
        "tariff_id": 1,
        "gauge_id": gauge_id,
        "reading_date": day.isoformat(),
        "day_kw": days * 4,
        "night_kw": days * 2,
        "created_at": f"{day} 20:00:00",
    }


def daily_batches(dataset):
    objects = dataset.objects()
    installations = dataset.installations()
    payments = payments_by_date(dataset.invoices())
    day = START
    last_day = max(END, max(payments, default=END))
    while day <= last_day:
        batch = defaultdict(list)
        if day <= END:
            for realty_id in objects:
                batch[topic_for("gauges", realty_id)].append(
                    meter_reading(realty_id, day, installations[realty_id]),
                )
        for payment in payments.get(day, ()):
            batch[topic_for("payments", payment["realty_id"])].append(payment)
        yield day, batch
        day += timedelta(days=1)
