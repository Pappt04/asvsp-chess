"""Automatsko punjenje skladišta: kreira Delta tabele i puni sirovu zonu Lichess arhivom."""
import os
from datetime import datetime

from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import dag, task

from archive import archive_bytes, load_month

# Po jedan mesec godišnje, zbog pitanja o promenama iz godine u godinu. Satovi postoje u arhivi od aprila 2017.
MONTHS = [f"{year}-01" for year in range(2018, 2027)]


@dag(schedule=None, start_date=datetime(2026, 1, 1), catchup=False, tags=["KT2"])
def raw_ingestion():
    create_lakehouse = BashOperator(
        task_id="create_lakehouse", bash_command="spark-submit /jobs/create_lakehouse.py"
    )

    @task(retries=2, max_active_tis_per_dag=3)
    def load_archive_month(month):
        # shortcut: prvih N partija meseca nije slučajan uzorak, uzeti ceo mesec kada bude dovoljno diska
        load_month(month, int(os.environ["GAMES_PER_MONTH"]))

    @task
    def check_size():
        size = archive_bytes()
        print(f"Lichess arhiva u sirovoj zoni: {size / 1e6:.0f} MB")
        if size <= 300e6:
            raise ValueError("primarni skup mora biti veći od 300 MB")

    create_lakehouse >> load_archive_month.expand(month=MONTHS) >> check_size()


raw_ingestion()
