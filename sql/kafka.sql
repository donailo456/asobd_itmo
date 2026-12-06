CREATE TABLE IF NOT EXISTS energosbyt.kafka_gauge_readings_shard$shard
AS energosbyt.fact_meter_readings
ENGINE = Kafka SETTINGS
    kafka_broker_list = 'energosbyt_kafka:9092',
    kafka_topic_list = 'gauges_shard$shard',
    kafka_group_name = 'clickhouse_gauges_shard$shard',
    kafka_format = 'JSONEachRow',
    kafka_num_consumers = 1;

CREATE MATERIALIZED VIEW IF NOT EXISTS energosbyt.mv_kafka_to_meter_readings_shard$shard
TO energosbyt.fact_meter_readings
AS SELECT * FROM energosbyt.kafka_gauge_readings_shard$shard;

CREATE TABLE IF NOT EXISTS energosbyt.kafka_payments_shard$shard
AS energosbyt.fact_payments
ENGINE = Kafka SETTINGS
    kafka_broker_list = 'energosbyt_kafka:9092',
    kafka_topic_list = 'payments_shard$shard',
    kafka_group_name = 'clickhouse_payments_shard$shard',
    kafka_format = 'JSONEachRow',
    kafka_num_consumers = 1;

CREATE MATERIALIZED VIEW IF NOT EXISTS energosbyt.mv_kafka_to_payments_shard$shard
TO energosbyt.fact_payments
AS SELECT * FROM energosbyt.kafka_payments_shard$shard;
