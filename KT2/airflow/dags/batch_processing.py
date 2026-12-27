"""Paketna obrada: sirova zona -> transformed -> curated -> odgovori na 10 pitanja u PostgreSQL-u."""
from datetime import datetime

from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import dag

from archive import ARCHIVE, CURATED, MONTHS

QUESTIONS = [
    "q01_results_by_opening",
    "q02_popularity_trend",
    "q03_top_openings",
    "q04_game_length",
    "q05_draws",
    "q06_best_players",
    "q07_win_streaks",
    "q08_theory_exit",
    "q09_upsets",
    "q10_clock_and_material",
    "opening_variations",  # ova i sledeća tabela su za prikaz partija i otvaranja
    "next_moves",
]


# Pokreće se sam kada raw_ingestion učita arhivu, a može i ručno.
@dag(schedule=[ARCHIVE], start_date=datetime(2026, 1, 1), catchup=False, max_active_runs=1, tags=["paketna obrada"])
def batch_processing():
    # Jedan po jedan: svaki posao uzima sva jezgra namenjena paketnoj obradi.
    transform = BashOperator.partial(task_id="transform", max_active_tis_per_dag=1, retries=1).expand(
        bash_command=[f"spark-submit /jobs/transform.py {month}" for month in MONTHS]
    )
    curated = BashOperator(task_id="curated", bash_command="spark-submit /jobs/curated.py")
    questions = BashOperator.partial(task_id="questions", max_active_tis_per_dag=1, retries=1).expand(
        bash_command=[f"spark-submit /jobs/questions.py {name}" for name in QUESTIONS]
    )
    # Događaj ide tek posle svih pitanja: analiza igrača čita next_moves, poslednju tabelu.
    done = BashOperator(task_id="done", bash_command="true", outlets=[CURATED])
    transform >> curated >> questions >> done


batch_processing()
