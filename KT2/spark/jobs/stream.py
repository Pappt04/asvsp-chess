"""The tournament stream: Kafka -> raw zone (Delta), Kafka -> PostgreSQL, and five processors for the real-time questions."""
import os

import psycopg2
from psycopg2.extras import execute_values
from pyspark.sql import SparkSession, functions as F

from common import BASE, BOOK_PLIES, CLOCK_BUCKET, INCREMENT, MATERIAL_DIFF, TIME_CLASS

EVENT = """event STRING, tournament STRING, game_id STRING, time_control STRING, white STRING, black STRING,
           white_elo INT, black_elo INT, ply INT, san STRING, uci STRING, fen STRING,
           white_clock INT, black_clock INT, result STRING, event_time TIMESTAMP"""

LOW_TIME = 0.1  # time trouble: below 10% of the starting time

spark = SparkSession.builder.appName("stream").getOrCreate()


def upsert(table, keys, newer=None):
    """foreachBatch writer; `newer` is a column that may only grow (an older row does not overwrite a newer one)."""

    def write(batch, _):
        columns = batch.columns
        # One INSERT may not touch the same row twice, so only the last row per key is kept.
        found = sorted(batch.collect(), key=lambda row: row[newer]) if newer else batch.collect()
        rows = {tuple(row[k] for k in keys): tuple(row) for row in found}
        if not rows:
            return
        updates = ", ".join(f"{c} = EXCLUDED.{c}" for c in columns if c not in keys)
        sql = (
            f"INSERT INTO {table} ({', '.join(columns)}) VALUES %s "
            f"ON CONFLICT ({', '.join(keys)}) DO UPDATE SET {updates}"
        )
        if newer:
            sql += f" WHERE EXCLUDED.{newer} >= {table}.{newer}"
        connection = psycopg2.connect(
            host="postgres", dbname="serving", user="chess", password=os.environ["POSTGRES_PASSWORD"],
            options="-c timezone=UTC",
        )
        try:
            with connection, connection.cursor() as cursor:
                execute_values(cursor, sql, rows.values(), page_size=1000)
        finally:
            connection.close()

    return write


def start(frame, name, sink, every="5 seconds", mode="append"):
    return (
        frame.writeStream.queryName(name).outputMode(mode).foreachBatch(sink)
        .option("checkpointLocation", f"/lake/_checkpoints/{name}")
        .trigger(processingTime=every).start()
    )


kafka = (
    spark.readStream.format("kafka")
    .option("kafka.bootstrap.servers", "kafka:9092")
    .option("subscribe", "tournament.moves,tournament.games")
    .option("startingOffsets", "earliest")
    .load()
    .withColumns({"key": F.col("key").cast("string"), "value": F.col("value").cast("string")})
)

# The raw zone keeps the message unchanged, together with its Kafka coordinates.
(
    kafka.drop("timestampType")
    .writeStream.queryName("raw_tournament_events").format("delta")
    .option("checkpointLocation", "/lake/_checkpoints/raw_tournament_events")
    .trigger(processingTime="30 seconds")
    .start("/lake/raw/tournament_events")
)

events = kafka.select(F.from_json("value", EVENT).alias("e")).select("e.*")
start(events, "live_events", upsert("live_events", ["tournament", "game_id", "event", "ply"]), "2 seconds")

moves = (
    events.where("event = 'move'")
    .withWatermark("event_time", "1 minute")
    .withColumns({
        "color": F.expr("if(ply % 2 = 1, 'white', 'black')"),
        "player": F.expr("if(ply % 2 = 1, white, black)"),
        "clock_seconds": F.expr("if(ply % 2 = 1, white_clock, black_clock)"),
        "base_seconds": F.expr(BASE),
        "increment_seconds": F.expr(INCREMENT),
        "piece": F.expr("CASE WHEN san LIKE 'O%' THEN 'K' WHEN substr(san, 1, 1) IN ('N', 'B', 'R', 'Q', 'K') "
                        "THEN substr(san, 1, 1) ELSE 'P' END"),
        "board": F.expr("substring_index(fen, ' ', 1)"),
    })
)

# 1. How does the player handle time trouble? Sliding window of 5 minutes, every minute.
start(
    moves.withColumn("low_time", F.expr(f"clock_seconds < {LOW_TIME} * base_seconds"))
    .groupBy(F.window("event_time", "5 minutes", "1 minute").alias("w"), "tournament", "player", "game_id", "low_time")
    .agg(
        F.count("*").alias("moves"),
        F.expr("count_if(san LIKE '%x%')").alias("captures"),
        F.expr("count_if(san LIKE '%+' OR san LIKE '%#')").alias("checks"),
        F.max("clock_seconds").alias("clock_from"),
        F.min("clock_seconds").alias("clock_to"),
        F.max("increment_seconds").alias("increment"),
    )
    .select(F.col("w.start").alias("window_start"), F.col("w.end").alias("window_end"), "tournament", "player",
            "game_id", "low_time", "moves", "captures", "checks", "clock_from", "clock_to", "increment"),
    "time_pressure",
    upsert("live_time_pressure", ["tournament", "window_start", "player", "game_id", "low_time"]),
    mode="update",
)

# 2. Bishops or knights, and how long does the player keep the bishop pair?
own_bishops = "if(color = 'white', length(board) - length(replace(board, 'B', '')), length(board) - length(replace(board, 'b', '')))"
start(
    moves.groupBy("tournament", "player").agg(
        F.count("*").alias("moves"),
        F.expr("count_if(piece = 'B')").alias("bishop_moves"),
        F.expr("count_if(piece = 'N')").alias("knight_moves"),
        F.expr(f"count_if({own_bishops} >= 2)").alias("bishop_pair_moves"),
    ),
    "minor_pieces",
    upsert("live_minor_pieces", ["tournament", "player"]),
    mode="update",
)

# 3. Which pieces does the player use most? Consecutive windows of 5 minutes.
start(
    moves.groupBy(F.window("event_time", "5 minutes").alias("w"), "tournament", "player", "color", "piece")
    .agg(F.count("*").alias("moves"))
    .select(F.col("w.start").alias("window_start"), F.col("w.end").alias("window_end"),
            "tournament", "player", "color", "piece", "moves"),
    "pieces",
    upsert("live_pieces", ["tournament", "window_start", "player", "color", "piece"]),
    mode="update",
)

# 4. Practical chances with this time and material: join of the stream with history (win_odds).
win_odds = spark.read.format("delta").load("/lake/curated/win_odds")


def material(pieces):
    values = zip(pieces, (1, 3, 3, 5, 9))
    return " + ".join(f"{v} * (length(board) - length(replace(board, '{p}', '')))" for p, v in values)


start(
    moves.withColumns({"white_material": F.expr(material("PNBRQ")), "black_material": F.expr(material("pnbrq"))})
    .withColumns({
        "time_class": F.expr(TIME_CLASS),
        "clock_pct_bucket": F.expr(CLOCK_BUCKET),
        "material_diff": F.expr(MATERIAL_DIFF),
    })
    .join(F.broadcast(win_odds), ["time_class", "clock_pct_bucket", "material_diff"])
    .selectExpr("tournament", "game_id", "color", "player", "ply", "clock_seconds", "material_diff",
                "games AS history_games", "100 * wins / games AS win_pct", "100 * draws / games AS draw_pct",
                "100 * losses / games AS loss_pct", "event_time"),
    "chances",
    upsert("live_chances", ["tournament", "game_id", "color"], newer="ply"),
)

# 5. Repertoire: moves are joined with the opening book (history), then with the end of the same game (the second stream).
book = spark.read.format("delta").load("/lake/curated/opening_book").select("position_key", "eco", "opening", "family")
in_book = (
    moves.where(f"ply <= {BOOK_PLIES}")
    .withColumn("position_key", F.expr("substring_index(fen, ' ', 4)"))
    .join(F.broadcast(book), "position_key")
    .select("tournament", "game_id", "ply", "eco", "opening", "family", "event_time")
)
ends = (
    events.where("event = 'end'")
    .select("tournament", "game_id", "white", "black", "result", F.col("event_time").alias("ended"))
    .withWatermark("ended", "1 minute")
)
save_repertoire = upsert("live_repertoire", ["tournament", "game_id"], newer="book_ply")


def deepest_opening(batch, batch_id):
    """The opening of a game is the last position that is still in the book."""
    save_repertoire(
        batch.groupBy("tournament", "game_id", "white", "black", "result", "ended")
        .agg(F.expr("max_by(struct(eco, opening, family), ply)").alias("best"), F.max("ply").alias("book_ply"))
        .select("tournament", "game_id", "white", "black", "result", "best.*", "book_ply", "ended"),
        batch_id,
    )


start(
    in_book.alias("m").join(
        ends.alias("e"),
        F.expr("m.tournament = e.tournament AND m.game_id = e.game_id "
               "AND m.event_time BETWEEN e.ended - INTERVAL 3 HOURS AND e.ended"),
    ).select("e.*", "m.ply", "m.eco", "m.opening", "m.family"),
    "repertoire",
    deepest_opening,
)

spark.streams.awaitAnyTermination()
