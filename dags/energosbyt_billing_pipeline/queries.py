"""Billing SQL. Date placeholders are bound by ClickHouse over HTTP."""

INVOICE_WINDOW = "deadline >= {deadline_from:Date} AND deadline < {deadline_to:Date}"
PAYMENT_WINDOW = "invoice_deadline >= {deadline_from:Date} AND invoice_deadline < {deadline_to:Date}"

ORPHANS = f"""
    FROM fact_payments_dist AS payment
    GLOBAL LEFT ANTI JOIN (
        SELECT DISTINCT realty_id, deadline
        FROM fact_invoice_dist
        WHERE {INVOICE_WINDOW}
    ) AS invoice
        ON payment.realty_id = invoice.realty_id
       AND payment.invoice_deadline = invoice.deadline
    WHERE {PAYMENT_WINDOW}
"""

BUILD_MART = f"""
    INSERT INTO mart_billing_dist (billing_month, realty_id, address, charged, paid, debt)
    SELECT
        {{billing_month:Date}},
        totals.realty_id,
        realty.address,
        totals.charged,
        totals.paid,
        toInt64(totals.charged) - toInt64(totals.paid)
    FROM (
        SELECT invoice.realty_id, sum(invoice.charged) AS charged, sum(payment.paid) AS paid
        FROM (
            SELECT realty_id, deadline, sum(price) AS charged
            FROM fact_invoice_dist
            WHERE {INVOICE_WINDOW}
            GROUP BY realty_id, deadline
        ) AS invoice
        GLOBAL LEFT JOIN (
            SELECT realty_id, invoice_deadline, sum(price) AS paid
            FROM fact_payments_dist
            WHERE {PAYMENT_WINDOW}
            GROUP BY realty_id, invoice_deadline
        ) AS payment
            ON invoice.realty_id = payment.realty_id
           AND invoice.deadline = payment.invoice_deadline
        GROUP BY invoice.realty_id
    ) AS totals
    GLOBAL LEFT ANY JOIN dim_realty_dist AS realty ON totals.realty_id = realty.id
    SETTINGS distributed_foreground_insert = 1, insert_quorum = 2, insert_deduplicate = 0
"""

INVOICE_TOTALS = f"""
    SELECT count() AS rows, sum(price) AS charged
    FROM fact_invoice_dist
    WHERE {INVOICE_WINDOW}
"""

MART_TOTALS = """
    SELECT count() AS rows, sum(charged) AS charged, sum(paid) AS paid
    FROM mart_billing_dist
    WHERE billing_month = {billing_month:Date}
"""

WRITE_ORPHANS = f"""
    INSERT INTO bad_payments_dist (realty_id, user_id, price, invoice_deadline, created_at, quarantined_at)
    SELECT payment.realty_id, payment.user_id, payment.price, payment.invoice_deadline,
           payment.created_at, now()
    {ORPHANS}
    SETTINGS distributed_foreground_insert = 1, insert_quorum = 2, insert_deduplicate = 0
"""
