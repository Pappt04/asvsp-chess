"""Automatsko punjenje skladišta: kreira Delta tabele i puni sirovu zonu Lichess arhivom."""
import os
from datetime import datetime

from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import dag, task

from archive import ARCHIVE, MONTHS, archive_bytes, load_month


@dag(schedule=None, start_date=datetime(2026, 1, 1), catchup=False, tags=["paketna obrada"])
def raw_ingestion():
    create_lakehouse = BashOperator(
        task_id="create_lakehouse", bash_command="spark-submit /jobs/create_lakehouse.py"
    )

    @task(retries=2, max_active_tis_per_dag=3)
    def load_archive_month(month):
        # shortcut: prvih N partija meseca nije slučajan uzorak, uzeti ceo mesec kada bude dovoljno diska
        load_month(month, int(os.environ["GAMES_PER_MONTH"]))

    @task(outlets=[ARCHIVE])  # uspešno učitana arhiva pokreće DAG batch_processing
    def check_size():
        size = archive_bytes()
        print(f"Lichess arhiva u sirovoj zoni: {size / 1e6:.0f} MB")
        if size <= 300e6:
            raise ValueError("primarni skup mora biti veći od 300 MB")

    create_lakehouse >> load_archive_month.expand(month=MONTHS) >> check_size()


raw_ingestion()
