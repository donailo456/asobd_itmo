import json

from confluent_kafka import Producer


class Publisher:
    def __init__(self, broker):
        self.error = None
        self.producer = Producer({
            "bootstrap.servers": broker,
            "enable.idempotence": True,
            "compression.type": "lz4",
            "linger.ms": 25,
            "batch.num.messages": 10000,
            "message.timeout.ms": 30000,
        })

    def publish(self, batches):
        for topic, events in batches.items():
            messages = [
                {"key": str(event["realty_id"]), "value": json.dumps(event, separators=(",", ":"))}
                for event in events
            ]
            while messages:
                accepted = self.producer.produce_batch(topic, messages, on_delivery=self.delivered)
                self.producer.poll(0 if accepted else 0.1)
                self.check_delivery()
                messages = messages[accepted:]

    def delivered(self, error, _message):
        if error is not None:
            self.error = error

    def check_delivery(self):
        if self.error is not None:
            raise RuntimeError(f"Kafka delivery failed: {self.error}")

    def close(self):
        if self.producer.flush(30):
            raise RuntimeError("Kafka producer still has undelivered messages")
        self.check_delivery()
