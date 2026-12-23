CREATE TABLE IF NOT EXISTS energosbyt.mart_billing ON CLUSTER energosbyt (
    billing_month Date,
    realty_id UInt64,
    address String,
    charged UInt64,
    paid UInt64,
    debt Int64
) ENGINE = ReplicatedMergeTree('/clickhouse/tables/{shard}/mart_billing', '{replica}')
PARTITION BY toYYYYMM(billing_month)
ORDER BY realty_id;

CREATE TABLE IF NOT EXISTS energosbyt.mart_billing_dist ON CLUSTER energosbyt
AS energosbyt.mart_billing
ENGINE = Distributed('energosbyt', 'energosbyt', 'mart_billing', (realty_id - 1) % 3);

CREATE TABLE IF NOT EXISTS energosbyt.bad_payments ON CLUSTER energosbyt (
    realty_id UInt64,
    user_id UInt64,
    price UInt64,
    invoice_deadline Date,
    created_at DateTime,
    quarantined_at DateTime
) ENGINE = ReplicatedMergeTree('/clickhouse/tables/{shard}/bad_payments', '{replica}')
PARTITION BY toYYYYMM(invoice_deadline)
ORDER BY (realty_id, invoice_deadline, created_at);

CREATE TABLE IF NOT EXISTS energosbyt.bad_payments_dist ON CLUSTER energosbyt
AS energosbyt.bad_payments
ENGINE = Distributed('energosbyt', 'energosbyt', 'bad_payments', (realty_id - 1) % 3);
