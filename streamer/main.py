import os
import signal
from threading import Event

from dataset import Dataset
from events import daily_batches
from publisher import Publisher


def main():
    stopped = Event()

    def stop(_number, _frame):
        stopped.set()

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    broker = f"{os.environ['KAFKA_HOST']}:{os.environ['KAFKA_PORT']}"
    publisher = Publisher(broker)
    batches_sent = 0
    try:
        for day, batches in daily_batches(Dataset()):
            if stopped.is_set():
                break
            publisher.publish(batches)
            batches_sent += 1
            if day.day == 1:
                print(f"Queued events through {day}")
    finally:
        publisher.close()
    print(f"Delivered {batches_sent} daily batches")


if __name__ == "__main__":
    main()
