"""Analiza igrača za trenera: izvozi iz foldera players/ -> sirova zona -> transformed -> curated i PostgreSQL."""
from datetime import datetime

from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import dag, task

from archive import CURATED, load_players


# Pokreće se posle paketne obrade, a ručno kada se doda novi igrač.
@dag(schedule=[CURATED], start_date=datetime(2026, 1, 1), catchup=False, max_active_runs=1, tags=["paketna obrada"])
def player_analysis():
    create_lakehouse = BashOperator(
        task_id="create_lakehouse", bash_command="spark-submit /jobs/create_lakehouse.py", retries=2
    )

    @task(retries=2)
    def load():
        return " ".join(load_players())  # samo slova, cifre, _ i -, proverava load_players

    names = load()
    transform = BashOperator(
        task_id="transform", retries=2,
        bash_command='[ -z "$NAMES" ] && echo "nema preuzetih igrača" || spark-submit /jobs/transform.py players',
        env={"NAMES": names}, append_env=True,
    )
    players = BashOperator(
        task_id="players", bash_command="spark-submit /jobs/players.py $NAMES", retries=2,
        env={"NAMES": names}, append_env=True,
    )
    time_trouble = BashOperator(
        task_id="time_trouble", bash_command="spark-submit /jobs/time_trouble.py $NAMES", retries=2,
        env={"NAMES": names}, append_env=True,
    )
    create_lakehouse >> names >> transform >> players >> time_trouble


player_analysis()
