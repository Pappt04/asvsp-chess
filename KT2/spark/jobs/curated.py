"""Zona transformacija -> curated: opening_book i win_odds, dve tabele sa kojima se spaja tok sa turnira."""
from common import BOOK_PLIES, CLOCK_BUCKET, MATERIAL_DIFF, TIME_CLASS

MIN_GAMES = 20  # ređe pozicije ne govore ništa o ishodu, a knjiga bi bila višestruko veća

OPENING_BOOK = f"""
SELECT position_key, best.eco, best.opening, best.family, games, white_wins, draws, black_wins
FROM (
    -- ista pozicija može da se ponovi u partiji, pa se svaka partija broji jednom
    SELECT position_key, mode(struct(eco, opening, family)) AS best, count(*) AS games,
           count_if(result = '1-0') AS white_wins, count_if(result = '1/2-1/2') AS draws,
           count_if(result = '0-1') AS black_wins
    FROM (SELECT DISTINCT game_id, position_key FROM moves WHERE ply <= {BOOK_PLIES})
    JOIN games USING (game_id)
    GROUP BY position_key
    HAVING count(*) >= {MIN_GAMES}
)"""

# Partija se u svako stanje (vreme, materijal) broji jednom po igraču, a ne jednom po potezu.
WIN_ODDS = f"""
SELECT time_class, clock_pct_bucket, material_diff, count(*) AS games,
       count_if(result = own_win) AS wins, count_if(result = '1/2-1/2') AS draws,
       count_if(result NOT IN (own_win, '1/2-1/2')) AS losses
FROM (
    SELECT DISTINCT game_id, result, {TIME_CLASS} AS time_class, {CLOCK_BUCKET} AS clock_pct_bucket,
           {MATERIAL_DIFF} AS material_diff, if(ply % 2 = 1, '1-0', '0-1') AS own_win
    FROM moves JOIN games USING (game_id)
    WHERE clock_seconds IS NOT NULL AND base_seconds > 0
)
GROUP BY time_class, clock_pct_bucket, material_diff
HAVING count(*) >= {MIN_GAMES}"""


def main():
    from pyspark.sql import SparkSession

    spark = SparkSession.builder.appName("curated").getOrCreate()
    for name in ("games", "moves"):
        spark.read.format("delta").load(f"/lake/transformed/{name}").createOrReplaceTempView(name)
    for name, query in (("opening_book", OPENING_BOOK), ("win_odds", WIN_ODDS)):
        # Male tabele u jednom fajlu: tok ih čita ispočetka u svakom mikro-paketu.
        spark.sql(query).coalesce(1).write.format("delta").mode("overwrite").save(f"/lake/curated/{name}")
        rows = spark.read.format("delta").load(f"/lake/curated/{name}").count()
        print(f"{name}: {rows} redova")
        if not rows:
            raise SystemExit(f"{name} je prazna, da li je zona transformacija napunjena?")
    # Ponovljena obrada ostavlja stare fajlove, i to po ceo mesec. Brisanje odmah (0 sati) je bezbedno samo zato što
    # ove dve tabele koristi jedino DAG batch_processing, a on se ne izvršava dva puta istovremeno.
    spark.conf.set("spark.databricks.delta.retentionDurationCheck.enabled", "false")
    for name in ("games", "moves"):
        spark.sql(f"VACUUM delta.`/lake/transformed/{name}` RETAIN 0 HOURS")


if __name__ == "__main__":
    main()
