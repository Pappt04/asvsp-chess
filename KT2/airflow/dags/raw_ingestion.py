"""Automatic loading of the lakehouse: creates the Delta tables and fills the raw zone with the Lichess archive."""
import os
from datetime import datetime

from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import dag, task

from archive import ARCHIVE, MONTHS, archive_bytes, load_month


@dag(schedule=None, start_date=datetime(2026, 1, 1), catchup=False, tags=["batch"])
def raw_ingestion():
    create_lakehouse = BashOperator(
        task_id="create_lakehouse", bash_command="spark-submit /jobs/create_lakehouse.py"
    )

    @task(retries=2, max_active_tis_per_dag=3)
    def load_archive_month(month):
        # shortcut: the first N games of a month are not a random sample, take the whole month when there is enough disk space
        load_month(month, int(os.environ["GAMES_PER_MONTH"]))

    @task(outlets=[ARCHIVE])  # a loaded archive starts the batch_processing DAG
    def check_size():
        size = archive_bytes()
        print(f"Lichess archive in the raw zone: {size / 1e6:.0f} MB")
        if size <= 300e6:
            raise ValueError("the primary dataset must be larger than 300 MB")

    create_lakehouse >> load_archive_month.expand(month=MONTHS) >> check_size()


raw_ingestion()
