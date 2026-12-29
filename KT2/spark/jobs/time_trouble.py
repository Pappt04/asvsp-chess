"""How a player plays when time is running out. A sample of moves is rated on the executors by Stockfish (how good the move is) and
Maia (would people of that rating choose it most often).

spark-submit time_trouble.py [player ...]    the named players get a larger sample; runs after players.py
"""
import sys

from questions import save

ENGINE = "/usr/games/stockfish"
NODES = 15000            # about 20 ms per position: enough for a player's blunders, not enough to analyse grandmasters
SAMPLE, BIG_SAMPLE = 120, 800  # moves per player, type of game and remaining time
MIN_MOVES = 30
AFTER_PLY = 20           # the first ten moves are mostly memorised, so they say nothing about how the player copes
CAP = 1000               # hundredths of a pawn; beyond that the game is decided
BLUNDER = 200
BALANCED = 300           # decided positions are skipped: even a bad move barely changes the evaluation there, and they are more common when time is short

TIME_LEFT = """CASE WHEN clock_before > 180 THEN 'More than 3 minutes' WHEN clock_before > 60 THEN '1 to 3 minutes'
                    WHEN clock_before > 30 THEN '30 to 60 seconds' WHEN clock_before > 10 THEN '10 to 30 seconds'
                    ELSE '10 seconds or less' END"""


def judge(engine, board, move):
    """(is it the engine's first choice, loss in hundredths of a pawn) for a move in the given position; None if it is decided."""
    import chess.engine

    limit, side = chess.engine.Limit(nodes=NODES), board.turn
    value = lambda info: max(-CAP, min(CAP, info["score"].pov(side).score(mate_score=100000)))
    # A new game clears the engine's memory, so the evaluation does not depend on earlier positions and reprocessing gives the same.
    before = engine.analyse(board, limit, game=object())
    if abs(value(before)) > BALANCED:
        return None
    if before["pv"][0] == move:
        return True, 0
    board.push(move)
    after = engine.analyse(board, limit, game=object())
    board.pop()
    return False, max(0, value(before) - value(after))


def judge_games(rows):
    """Rows (player, time_class, elo, opponent_elo, moves, [(ply, time_left, seconds)]) -> one row for every sampled move."""
    import chess.engine
    import predict

    if predict.session is None:  # a worker process handles several partitions
        predict.load(threads=1)
    engine = chess.engine.SimpleEngine.popen_uci(ENGINE)
    try:
        engine.configure({"Threads": 1, "Hash": 16})
        for row in rows:
            chosen, board = {pick.ply: pick for pick in row.picks}, chess.Board()
            for ply, san in enumerate(row.moves.split(), 1):
                move = board.parse_san(san)
                if ply in chosen:
                    judged = judge(engine, board, move)
                    if judged:
                        typical = predict.predict(board, row.elo, row.opponent_elo)[0][0] == move
                        yield row.player, row.time_class, chosen[ply].time_left, chosen[ply].seconds, *judged, typical
                board.push(move)
    finally:
        engine.quit()


def main(names):
    from pyspark.sql import SparkSession

    spark = SparkSession.builder.appName("time_trouble").getOrCreate()
    read = lambda path: spark.read.format("delta").load(f"/lake/{path}")
    spark.sparkContext.addPyFile("/board/predict.py")
    read("curated/player_games").createOrReplaceTempView("mine")
    for table in ("games", "moves", "player_games", "player_moves"):
        read(f"transformed/{table}").createOrReplaceTempView(f"t_{table}")
    big = ", ".join(f"'{name}'" for name in ["", *names])
    games = spark.sql(f"""
        WITH clocks AS (
            SELECT DISTINCT game_id, ply, clock_seconds FROM (
                SELECT game_id, ply, clock_seconds FROM t_moves UNION ALL SELECT game_id, ply, clock_seconds FROM t_player_moves)
            WHERE game_id IN (SELECT game_id FROM mine)),
        spent AS (
            SELECT game_id, ply, clock_seconds, LAG(clock_seconds, 2) OVER (PARTITION BY game_id ORDER BY ply) AS clock_before
            FROM clocks),
        increments AS (
            SELECT DISTINCT game_id, increment_seconds FROM (
                SELECT game_id, increment_seconds FROM t_games UNION ALL SELECT game_id, increment_seconds FROM t_player_games)),
        own AS (
            SELECT player, time_class, game_id, moves, if(color = 'white', white_elo, black_elo) AS elo,
                   if(color = 'white', black_elo, white_elo) AS opponent_elo, ply, {TIME_LEFT} AS time_left,
                   greatest(clock_before + increment_seconds - clock_seconds, 0) AS seconds
            FROM mine JOIN spent USING (game_id) JOIN increments USING (game_id)
            WHERE (ply % 2 = 1) = (color = 'white') AND ply > {AFTER_PLY} AND clock_before IS NOT NULL
              AND white_elo IS NOT NULL AND black_elo IS NOT NULL
              AND time_class IN ('bullet', 'blitz', 'rapid')),
        sampled AS (
            SELECT *, ROW_NUMBER() OVER (PARTITION BY player, time_class, time_left ORDER BY xxhash64(game_id, ply)) AS place
            FROM own)
        SELECT player, time_class, elo, opponent_elo, moves, collect_list(struct(ply, time_left, seconds)) AS picks
        FROM sampled WHERE place <= if(player IN ({big}), {BIG_SAMPLE}, {SAMPLE})
        GROUP BY player, time_class, game_id, elo, opponent_elo, moves""")
    judged = games.repartition(64).rdd.mapPartitions(judge_games)
    spark.createDataFrame(
        judged, "player string, time_class string, time_left string, seconds int, best boolean, loss int, typical boolean"
    ).createOrReplaceTempView("judged")
    save(spark, "player_time_trouble", f"""
        SELECT player, time_class, time_left, count(*) AS moves, round(avg(seconds), 1) AS move_seconds,
               round(100 * avg(int(best)), 1) AS best_pct, round(100 * avg(int(typical)), 1) AS typical_pct,
               round(avg(loss) / 100, 2) AS pawns_lost,
               round(100 * avg(int(loss >= {BLUNDER})), 1) AS blunder_pct
        FROM judged GROUP BY 1, 2, 3 HAVING count(*) >= {MIN_MOVES}""")


if __name__ == "__main__":
    main(sys.argv[1:])
