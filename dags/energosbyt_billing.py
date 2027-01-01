import logging
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from airflow.exceptions import AirflowException
from airflow.sdk import dag, get_current_context, task

from energosbyt_billing_pipeline.repository import BillingRepository

MOSCOW = ZoneInfo("Europe/Moscow")
logger = logging.getLogger(__name__)


@dag(
    dag_id="energosbyt_billing",
    schedule="0 3 11 * *",
    start_date=datetime(2023, 11, 1, tzinfo=MOSCOW),
    catchup=False,
    max_active_runs=1,
    default_args={"retries": 2, "retry_delay": timedelta(seconds=15)},
)
def billing():
    @task
    def refresh_billing_month():
        interval_start = get_current_context()["data_interval_start"]
        month = interval_start.astimezone(MOSCOW).date().replace(day=1).isoformat()
        BillingRepository(month).refresh()
        return month

    @task
    def validate_billing(month):
        repository = BillingRepository(month)
        expected = repository.invoice_totals()
        actual = repository.mart_totals()
        if any(actual[key] != value for key, value in expected.items()):
            raise AirflowException(
                f"{month}: invoice totals {expected} do not match mart totals {actual}"
            )
        return {"month": month, **actual, "orphans": repository.count_orphans()}

    @task.branch
    def pick_path(result):
        return "quarantine" if result["orphans"] else "publish"

    @task
    def quarantine(result):
        BillingRepository(result["month"]).quarantine()
        return result

    @task
    def publish(result):
        logger.info("Витрина месяца %s опубликована", result["month"])
        return result

    @task(trigger_rule="none_failed_min_one_success")
    def summary():
        result = get_current_context()["ti"].xcom_pull(task_ids=["quarantine", "publish"])
        totals = next(value for value in result if value is not None)
        logger.info(
            "Месяц %s, начислено %s коп., собрано %s коп., сирот %s",
            totals["month"], totals["charged"], totals["paid"], totals["orphans"],
        )

    validated = validate_billing(refresh_billing_month())
    branch = pick_path(validated)
    paths = [quarantine(validated), publish(validated)]
    branch >> paths >> summary()


billing()
