"""Sirova zona -> zona transformacija za jedan mesec: PGN tekst -> tabele games i moves.

spark-submit transform.py 2018-01
"""
import re
import sys

from common import BASE, INCREMENT

# Potez i komentar iza njega; brojevi poteza i rezultat ne počinju slovom.
MOVE = r"([KQRBNOa-h][^\s{}]*)\s*(?:\{([^}]*)\})?"
CLOCK = r"%clk (\d+):(\d+):(\d+)"
PIECE_VALUES = {1: 1, 2: 3, 3: 3, 4: 5, 5: 9}  # pešak, skakač, lovac, top, dama


def replay(movetext):
    """[(ply, san, position_key, clock_seconds, white_material, black_material)], stanje posle svakog poteza."""
    import chess  # tek na izvršiocu: drajver u Airflow slici nema ovu biblioteku

    board = chess.Board()
    rows = []
    for ply, (san, comment) in enumerate(re.findall(MOVE, movetext), 1):
        san = san.rstrip("?!")
        board.push_san(san)
        clock = re.search(CLOCK, comment)
        seconds = int(clock[1]) * 3600 + int(clock[2]) * 60 + int(clock[3]) if clock else None
        material = [
            sum(value * chess.popcount(board.pieces_mask(piece, color)) for piece, value in PIECE_VALUES.items())
            for color in (chess.WHITE, chess.BLACK)
        ]
        rows.append((ply, san, board.epd(), seconds, *material))  # epd() = prva četiri polja FEN zapisa
    return rows


def header(name):
    return f"""nullif(regexp_extract(value, '\\\\[{name} "([^"]*)"\\\\]', 1), '')"""


def main(month):
    from pyspark.sql import SparkSession, functions as F

    spark = (
        SparkSession.builder.appName(f"transform {month}")
        .config("spark.sql.files.maxPartitionBytes", "32m")  # ponavljanje partija troši procesor, ne disk
        .getOrCreate()
    )
    games = (
        spark.read.text(f"/lake/raw/lichess_archive/month={month}/games.pgn", lineSep="[Event ")
        .where("value LIKE '%[Site %'")
        .select(
            F.expr(f"substring_index({header('Site')}, '/', -1) AS game_id"),
            F.expr(f"to_timestamp(concat({header('UTCDate')}, ' ', {header('UTCTime')}), 'yyyy.MM.dd HH:mm:ss') AS played_at"),
            F.expr(f"{header('White')} AS white"),
            F.expr(f"{header('Black')} AS black"),
            F.expr(f"try_cast({header('WhiteElo')} AS INT) AS white_elo"),
            F.expr(f"try_cast({header('BlackElo')} AS INT) AS black_elo"),
            F.expr(f"{header('Result')} AS result"),
            F.expr(f"{header('ECO')} AS eco"),
            F.expr(f"{header('Opening')} AS opening"),
            F.expr(f"nullif({header('TimeControl')}, '-') AS time_control"),  # '-' je dopisna partija
            F.expr(f"{header('Termination')} AS termination"),
            F.expr("split(value, '\\n\\n')[1] AS movetext"),
            F.lit(month).alias("month"),
        )
        .withColumn("base_seconds", F.expr(BASE))
        .withColumn("increment_seconds", F.expr(INCREMENT))
        # "Sicilian Defense: Najdorf Variation" -> "Sicilian Defense"; "Philidor Defense #3" -> "Philidor Defense"
        .withColumn("family", F.regexp_extract("opening", r"^([^:,#]+?)\s*(?:[:,#]|$)", 1))
        .withColumn("plies", F.size(F.regexp_extract_all("movetext", F.lit(MOVE), F.lit(1))))
        .where("result IN ('1-0', '0-1', '1/2-1/2') AND plies > 0")
    )
    moves = games.select(
        "game_id",
        "month",
        F.explode(
            F.udf(replay, "array<struct<ply INT, san STRING, position_key STRING, clock_seconds INT, "
                          "white_material INT, black_material INT>>", useArrow=False)("movetext")
        ).alias("m"),
    ).select("game_id", "m.*", "month")

    # replaceWhere menja samo ovaj mesec, u jednoj transakciji, pa je posao bezbedan za ponavljanje.
    for name, table in (("games", games.drop("movetext")), ("moves", moves)):
        columns = spark.read.format("delta").load(f"/lake/transformed/{name}").columns
        (
            table.select(columns).write.format("delta").mode("overwrite")
            .option("replaceWhere", f"month = '{month}'")
            .save(f"/lake/transformed/{name}")
        )

    where = f"month = '{month}'"
    written = spark.read.format("delta").load("/lake/transformed/games").where(where)
    count, plies = written.agg(F.count("*"), F.sum("plies")).first()
    rows = spark.read.format("delta").load("/lake/transformed/moves").where(where).count()
    print(f"{month}: {count} partija, {rows} poteza")
    if not count or plies != rows:
        raise SystemExit(f"broj poteza se ne slaže: games {plies}, moves {rows}")


if __name__ == "__main__":
    main(sys.argv[1])
