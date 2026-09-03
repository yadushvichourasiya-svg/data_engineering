"""Scheduled API-to-MySQL product analytics pipeline."""

from datetime import datetime, timedelta
import sys

from airflow import DAG
from airflow.operators.python import PythonOperator

sys.path.insert(0, "/opt/airflow/src")
from data_quality.quality_checks import run_data_quality_checks  # noqa: E402
from main import run_pipeline  # noqa: E402

with DAG(
    dag_id="user_analytics",
    description="Fetch, clean, load, and validate API product data in MySQL",
    default_args={"owner": "data-engineering", "retries": 0, "retry_delay": timedelta(minutes=2)},
    start_date=datetime(2025, 1, 1),
    schedule="@daily",
    catchup=False,
    max_active_runs=1,
    tags=["analytics", "mysql", "api", "quality"],
) as dag:
    run_pipeline_task = PythonOperator(task_id="run_pipeline", python_callable=run_pipeline)
    data_quality_task = PythonOperator(task_id="data_quality", python_callable=run_data_quality_checks)

    run_pipeline_task >> data_quality_task
