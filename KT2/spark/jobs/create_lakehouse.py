"""Definition of the lakehouse: Delta tables in all three zones. Safe to run again."""
from pyspark.sql import SparkSession

# position_key = the first four fields of the FEN record (pieces, side to move, castling, en passant)
TABLES = {
    # Raw zone. The PGN archive sits next to this, as text: /lake/raw/lichess_archive/month=YYYY-MM/
    "raw/tournament_events": (
        "key STRING, value STRING, topic STRING, partition INT, offset BIGINT, timestamp TIMESTAMP",
        None,
    ),
    # Transformation zone: one row per game and one row per move.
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
    # Curated zone: the two tables the tournament stream is joined with.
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

# Games of individual players are kept apart, so that they do not distort the questions about the archive.
for name in ("games", "moves"):
    TABLES[f"transformed/player_{name}"] = (TABLES[f"transformed/{name}"][0], None)

spark = SparkSession.builder.appName("create_lakehouse").getOrCreate()
for path, (columns, partition) in TABLES.items():
    spark.sql(
        f"CREATE TABLE IF NOT EXISTS delta.`/lake/{path}` ({columns}) USING DELTA"
        + (f" PARTITIONED BY ({partition})" if partition else "")
    )
    print(f"OK /lake/{path}")
