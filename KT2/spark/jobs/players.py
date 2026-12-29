"""Analysis of individual players for the coach: openings, moves, time and progress. The result goes to the curated zone and to PostgreSQL.

spark-submit players.py [player ...]    the named players have all their games in player_games; the others come from the archive
"""
import sys

from common import BOOK_PLIES, TIME_CLASS, rating_band
from questions import save

MIN_ARCHIVE_GAMES = 100  # players from the archive with fewer games do not have enough for conclusions
MIN_SPOT_GAMES = 8       # how many times a player must repeat a move in the same position for it to be rated
START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq -"


def sides(table):
    """Every game twice, once from each player's side."""
    columns = """game_id, played_at, month, family, opening, base_seconds, increment_seconds, termination, result, plies,
                 white, black, white_elo, black_elo"""
    return f"""
        SELECT {columns}, 'white' AS color, white AS player, white_elo AS elo, black_elo AS opponent_elo,
               CASE result WHEN '1-0' THEN 1.0 WHEN '0-1' THEN 0.0 ELSE 0.5 END AS score FROM {table}
        UNION ALL
        SELECT {columns}, 'black', black, black_elo, white_elo,
               CASE result WHEN '0-1' THEN 1.0 WHEN '1-0' THEN 0.0 ELSE 0.5 END FROM {table}"""


# Expected score by the Elo formula: without it, strong opponents would look like a weak opening.
SCORE = """count(*) AS games, round(100 * avg(int(score = 1)), 1) AS win_pct, round(100 * avg(int(score = 0.5)), 1) AS draw_pct,
           round(100 * avg(int(score = 0)), 1) AS loss_pct, round(100 * avg(score), 1) AS score_pct,
           round(100 * avg(expected), 1) AS expected_pct"""

RESULTS = {
    # Time per move: the difference between two consecutive states of the same clock, plus the increment. The first move has no previous state.
    "player_summary": f"""
        WITH spent AS (
            SELECT game_id, ply % 2 = 1 AS by_white,
                   LAG(clock_seconds, 2) OVER (PARTITION BY game_id ORDER BY ply) - clock_seconds AS used
            FROM steps),
        times AS (
            SELECT player, color, time_class, round(avg(if(by_white = (color = 'white'), seconds, NULL)), 1) AS move_seconds,
                   round(avg(if(by_white <> (color = 'white'), seconds, NULL)), 1) AS opponent_move_seconds
            -- an opponent can give time as a gift, so the difference is sometimes negative
            FROM (SELECT *, if(used + increment_seconds >= 0, used + increment_seconds, NULL) AS seconds
                  FROM spent JOIN sides USING (game_id)) GROUP BY 1, 2, 3)
        SELECT * FROM (
            SELECT player, color, time_class, {SCORE}, round(avg(elo)) AS avg_elo, round(avg(opponent_elo)) AS avg_opponent_elo,
                   min(played_at) AS first_game, max(played_at) AS last_game
            FROM sides GROUP BY 1, 2, 3) LEFT JOIN times USING (player, color, time_class)""",

    "player_openings": f"""
        SELECT *, round(100 * games / SUM(games) OVER (PARTITION BY player, color), 1) AS share_pct
        FROM (SELECT player, color, family, opening, {SCORE} FROM sides WHERE family <> '' GROUP BY 1, 2, 3, 4)""",

    # Progress by month; for every type of game the last rating of the month and the moving score.
    "player_progress": f"""
        SELECT *, elo - LAG(elo) OVER w AS elo_change,
               round(AVG(score_pct) OVER (PARTITION BY player, time_class ORDER BY month
                                         ROWS BETWEEN 2 PRECEDING AND CURRENT ROW), 1) AS score_pct_3m
        FROM (SELECT player, time_class, month, max_by(elo, played_at) AS elo, {SCORE} FROM sides GROUP BY 1, 2, 3)
        WINDOW w AS (PARTITION BY player, time_class ORDER BY month)""",

    "player_endings": """
        SELECT player, CASE score WHEN 1 THEN 'won' WHEN 0 THEN 'lost' ELSE 'drawn' END AS outcome,
               CASE WHEN last_san LIKE '%#' THEN 'checkmate' WHEN score = 0.5 THEN 'draw'
                    WHEN termination = 'Time forfeit' THEN 'time' WHEN termination = 'Normal' THEN 'resignation'
                    ELSE 'other' END AS ending,
               count(*) AS games, round(avg(plies) / 2, 1) AS avg_moves
        FROM sides JOIN (SELECT game_id, max_by(san, ply) AS last_san FROM steps GROUP BY 1) USING (game_id)
        GROUP BY 1, 2, 3""",

    # How much time the player has left, separately in won and lost games.
    "player_clock": """
        SELECT player, time_class, CASE score WHEN 1 THEN 'won' ELSE 'lost' END AS outcome, 5 * ceil(ply / 10) AS move_number,
               count(DISTINCT game_id) AS games, round(avg(100 * clock_seconds / base_seconds), 1) AS clock_pct
        FROM steps JOIN sides USING (game_id)
        WHERE (ply % 2 = 1) = (color = 'white') AND score <> 0.5 AND base_seconds > 0 AND clock_seconds IS NOT NULL
        GROUP BY 1, 2, 3, 4 HAVING count(DISTINCT game_id) >= 5""",

    "player_pieces": """
        SELECT *, round(100 * moves / SUM(moves) OVER (PARTITION BY player, phase), 1) AS share_pct
        FROM (
            SELECT player, CASE WHEN ply <= 20 THEN '1-10' WHEN ply <= 50 THEN '11-25' ELSE '26+' END AS phase,
                   CASE WHEN san LIKE 'O-O%' THEN 'castling' WHEN san LIKE 'N%' THEN 'knight' WHEN san LIKE 'B%' THEN 'bishop'
                        WHEN san LIKE 'R%' THEN 'rook' WHEN san LIKE 'Q%' THEN 'queen' WHEN san LIKE 'K%' THEN 'king'
                        ELSE 'pawn' END AS piece,
                   count(*) AS moves, count_if(san LIKE '%x%') AS captures,
                   count_if(san LIKE '%+' OR san LIKE '%#') AS checks
            FROM steps JOIN sides USING (game_id) WHERE (ply % 2 = 1) = (color = 'white') GROUP BY 1, 2, 3)""",

    # What was played in this player's games, both their moves and the opponent's; the same columns as next_moves.
    "player_next_moves": f"""
        SELECT *, round(100 * games / position_games, 1) AS share_pct
        FROM (
            SELECT *, SUM(games) OVER (PARTITION BY player, color, position_key) AS position_games
            FROM (
                SELECT player, color, position_key, san, count(*) AS games, count_if(result = '1-0') AS white_wins,
                       count_if(result = '1/2-1/2') AS draws, count_if(result = '0-1') AS black_wins
                FROM steps JOIN sides USING (game_id) WHERE ply <= {BOOK_PLIES} GROUP BY 1, 2, 3, 4))
        WHERE position_games >= 2""",

    # Moves the player repeats that bring less than the rating predicts, with the score of the same move and the best
    # common move among players of the same rating group. A forced continuation (same number of games two plies later) is not a new decision.
    "player_weak_spots": f"""
        WITH own AS (
            SELECT player, color, position_key, san, mode(line) AS line, mode(family) AS family, count(*) AS games,
                   count_if(score = 1) AS wins, count_if(score = 0.5) AS draws, count_if(score = 0) AS losses,
                   round(100 * avg(score), 1) AS score_pct, round(100 * avg(expected), 1) AS expected_pct,
                   round(sum(expected - score), 1) AS points_lost
            FROM steps JOIN sides USING (game_id)
            WHERE ply BETWEEN 3 AND {BOOK_PLIES} AND (ply % 2 = 1) = (color = 'white')
            GROUP BY 1, 2, 3, 4 HAVING count(*) >= {MIN_SPOT_GAMES} AND sum(expected - score) >= 1),
        everyone AS (
            SELECT *, round(100 * (if(split(position_key, ' ')[1] = 'w', white_wins, black_wins) + draws / 2) / games, 1) AS pct
            FROM next_moves WHERE games >= 100 AND share_pct >= 5),
        best AS (
            SELECT rating_band, position_key, max_by(san, struct(pct, san)) AS better_move, max(pct) AS better_pct FROM everyone GROUP BY 1, 2),
        level AS (SELECT player, {rating_band('avg(elo)')} AS rating_band FROM sides GROUP BY 1)
        SELECT player, color, family, array_join(transform(split(line, ' '), (move, i) ->
                   concat(if(i % 2 = 0, concat(int(i / 2 + 1), '. '), ''), move)), ' ') AS line,
               concat(int(size(split(line, ' ')) / 2 + 1), if(color = 'white', '. ', '... '), san) AS move, san, games, wins, draws, losses, score_pct, expected_pct, points_lost,
               pct AS everyone_pct, better_move, better_pct, rating_band
        FROM own JOIN level USING (player) LEFT JOIN best USING (rating_band, position_key)
        LEFT JOIN (SELECT rating_band, position_key, san, pct FROM everyone) USING (rating_band, position_key, san)
        WHERE NOT EXISTS (
            SELECT 1 FROM own AS earlier
            WHERE earlier.player = own.player AND earlier.color = own.color AND earlier.games = own.games
              AND own.line LIKE concat(earlier.line, ' ', earlier.san, ' %')
              AND size(split(own.line, ' ')) = size(split(earlier.line, ' ')) + 2)""",

    "player_games": """
        SELECT player, color, game_id, played_at, time_class, white, black, white_elo, black_elo, result, score, opening, moves
        FROM sides JOIN (SELECT game_id, array_join(transform(array_sort(collect_list(struct(ply, san))), m -> m.san), ' ') AS moves
                         FROM steps GROUP BY 1) USING (game_id)""",
}


def main(names):
    from pyspark.sql import SparkSession, functions as F

    spark = SparkSession.builder.appName("players").getOrCreate()
    read = lambda path: spark.read.format("delta").load(f"/lake/{path}")
    read("transformed/games").createOrReplaceTempView("games")
    read("transformed/player_games").createOrReplaceTempView("player_games")
    read("curated/next_moves").createOrReplaceTempView("next_moves")

    archive = spark.sql(sides("games"))
    downloaded = spark.sql(sides("player_games")).where(F.col("player").isin(names))
    missing = set(names) - {row.player for row in downloaded.select("player").distinct().collect()}
    if missing:
        raise SystemExit(f"no games for: {', '.join(sorted(missing))} (the file name must be exactly the player name)")
    regulars = archive.groupBy("player").count().where(f"count >= {MIN_ARCHIVE_GAMES}").select("player")
    chosen = archive.join(F.broadcast(regulars), "player").where(~F.col("player").isin(names)).unionByName(downloaded)
    chosen = chosen.selectExpr("*", f"{TIME_CLASS} AS time_class",
                               "1 / (1 + pow(10, (opponent_elo - elo) / 400)) AS expected").cache()
    chosen.createOrReplaceTempView("sides")
    print(f"{chosen.select('player').distinct().count()} players, {chosen.count()} games")

    ids = F.broadcast(chosen.select("game_id").distinct())
    (
        read("transformed/moves").unionByName(read("transformed/player_moves")).join(ids, "game_id")
        .dropDuplicates(["game_id", "ply"]).createOrReplaceTempView("found")
    )
    # In the lakehouse position_key is the state after the move; here we need the position in which the move was chosen.
    spark.sql(f"""
        SELECT game_id, ply, san, clock_seconds, coalesce(LAG(position_key) OVER w, '{START}') AS position_key,
               array_join(CASE WHEN ply <= {BOOK_PLIES} THEN collect_list(san) OVER (
                   PARTITION BY game_id ORDER BY ply ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING) END, ' ') AS line
        FROM found WINDOW w AS (PARTITION BY game_id ORDER BY ply)""").cache().createOrReplaceTempView("steps")
    for name, sql in RESULTS.items():
        save(spark, name, sql)

    # Data damaged on the way (faulty memory) raises no error, so the moves are counted as in transform.py.
    wrong = (
        read("curated/player_games").select("game_id", F.size(F.split("moves", " ")).alias("found"))
        .join(read("transformed/games").select("game_id", "plies").unionByName(
            read("transformed/player_games").select("game_id", "plies")), "game_id")
        .where("found != plies").count()
    )
    if wrong:
        raise SystemExit(f"the number of moves does not match in {wrong} games, run the job again")


if __name__ == "__main__":
    main(sys.argv[1:])
