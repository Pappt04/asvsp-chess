"""Definicija jezerskog skladišta: Delta tabele u sve tri zone. Bezbedno za ponovno pokretanje."""
from pyspark.sql import SparkSession

# position_key = prva četiri polja FEN zapisa (figure, igrač na potezu, rokada, en passant)
TABLES = {
    # Sirova zona. PGN arhiva je pored ovoga, kao tekst: /lake/raw/lichess_archive/month=YYYY-MM/
    "raw/tournament_events": (
        "key STRING, value STRING, topic STRING, partition INT, offset BIGINT, timestamp TIMESTAMP",
        None,
    ),
    # Zona transformacija: jedan red po partiji, odnosno po potezu.
    "transformed/games": (
        """game_id STRING, played_at TIMESTAMP, white STRING, black STRING, white_elo INT, black_elo INT,
           result STRING, eco STRING, opening STRING, family STRING, time_control STRING, base_seconds INT,
           increment_seconds INT, termination STRING, plies INT, month STRING""",
        "month",
    ),
    "transformed/moves": (
        """game_id STRING, ply INT, san STRING, position_key STRING, clock_seconds INT,
           white_material INT, black_material INT, month STRING""",
        "month",
    ),
    # Curated zona: dve tabele sa kojima se spaja tok sa turnira.
    "curated/opening_book": (
        """position_key STRING, eco STRING, opening STRING, family STRING, games BIGINT,
           white_wins BIGINT, draws BIGINT, black_wins BIGINT""",
        None,
    ),
    "curated/win_odds": (
        """time_class STRING, clock_pct_bucket INT, material_diff INT, games BIGINT,
           wins BIGINT, draws BIGINT, losses BIGINT""",
        None,
    ),
}

# Partije pojedinih igrača stoje odvojeno, da ne bi iskrivile pitanja nad arhivom.
for name in ("games", "moves"):
    TABLES[f"transformed/player_{name}"] = (TABLES[f"transformed/{name}"][0], None)

spark = SparkSession.builder.appName("create_lakehouse").getOrCreate()
for path, (columns, partition) in TABLES.items():
    spark.sql(
        f"CREATE TABLE IF NOT EXISTS delta.`/lake/{path}` ({columns}) USING DELTA"
        + (f" PARTITIONED BY ({partition})" if partition else "")
    )
    print(f"OK /lake/{path}")
