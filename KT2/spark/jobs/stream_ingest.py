"""Kafka -> sirova zona (Delta) i Kafka -> PostgreSQL (stanje svih tabli na turniru).

Ovo je samo uvlačenje toka. Pet obrada iz KT1 (pitanja u realnom vremenu) dolazi u KT3.
"""
from pyspark.sql import SparkSession, functions as F

EVENT = """event STRING, tournament STRING, game_id STRING, time_control STRING, white STRING, black STRING,
           white_elo INT, black_elo INT, ply INT, san STRING, uci STRING, fen STRING,
           white_clock INT, black_clock INT, result STRING, event_time TIMESTAMP"""

spark = SparkSession.builder.appName("stream_ingest").getOrCreate()

kafka = (
    spark.readStream.format("kafka")
    .option("kafka.bootstrap.servers", "kafka:9092")
    .option("subscribe", "tournament.moves,tournament.games")
    .option("startingOffsets", "earliest")
    .load()
    .withColumns({"key": F.col("key").cast("string"), "value": F.col("value").cast("string")})
)

# Sirova zona čuva poruku nepromenjenu, zajedno sa Kafka koordinatama.
(
    kafka.drop("timestampType")
    .writeStream.format("delta")
    .option("checkpointLocation", "/lake/_checkpoints/raw_tournament_events")
    .trigger(processingTime="30 seconds")
    .start("/lake/raw/tournament_events")
)


def to_serving(batch, _):
    (
        batch.write.format("jdbc")
        .option("url", "jdbc:postgresql://serving:5432/serving")
        .option("driver", "org.postgresql.Driver")
        .option("user", "chess")
        .option("password", "chess")
        .option("dbtable", "live_events")
        .mode("append")
        .save()
    )


(
    kafka.select(F.from_json("value", EVENT).alias("e")).select("e.*")
    .writeStream.foreachBatch(to_serving)
    .option("checkpointLocation", "/lake/_checkpoints/serving_live_events")
    .trigger(processingTime="2 seconds")
    .start()
)

spark.streams.awaitAnyTermination()
