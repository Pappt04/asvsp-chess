"""Transformation zone -> curated: opening_book and win_odds, the two tables the tournament stream is joined with."""
from common import BOOK_PLIES, CLOCK_BUCKET, MATERIAL_DIFF, TIME_CLASS

MIN_GAMES = 20  # rarer positions say nothing about the outcome, and the book would be several times larger

OPENING_BOOK = f"""
SELECT position_key, best.eco, best.opening, best.family, games, white_wins, draws, black_wins
FROM (
    -- a position can occur twice in a game, so every game is counted once
    SELECT position_key, mode(struct(eco, opening, family)) AS best, count(*) AS games,
           count_if(result = '1-0') AS white_wins, count_if(result = '1/2-1/2') AS draws,
           count_if(result = '0-1') AS black_wins
    FROM (SELECT DISTINCT game_id, position_key FROM moves WHERE ply <= {BOOK_PLIES})
    JOIN games USING (game_id)
    GROUP BY position_key
    HAVING count(*) >= {MIN_GAMES}
)"""

# A game is counted once per player in each state (time, material), not once per move.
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
        # Small tables in a single file: the stream reads them again in every micro-batch.
        spark.sql(query).coalesce(1).write.format("delta").mode("overwrite").save(f"/lake/curated/{name}")
        rows = spark.read.format("delta").load(f"/lake/curated/{name}").count()
        print(f"{name}: {rows} rows")
        if not rows:
            raise SystemExit(f"{name} is empty, has the transformation zone been filled?")
    # Reprocessing leaves old files behind, whole months of them. Deleting at once (0 hours) is safe only because
    # these two tables are used by the batch_processing DAG alone, and it never runs twice at the same time.
    spark.conf.set("spark.databricks.delta.retentionDurationCheck.enabled", "false")
    for name in ("games", "moves"):
        spark.sql(f"VACUUM delta.`/lake/transformed/{name}` RETAIN 0 HOURS")


if __name__ == "__main__":
    main()
