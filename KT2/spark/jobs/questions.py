"""The ten batch questions from KT1. The result goes to the curated zone (Delta) and to the serving database (PostgreSQL).

spark-submit questions.py q01_results_by_opening
"""
import os
import sys

from common import BOOK_PLIES, MATERIAL_DIFF, TIME_CLASS, rating_band
from curated import MIN_GAMES

THEORY_GAMES = 50  # a position is theory as long as at least this many games reach it


def bands(elo):
    """A row counts both in its own rating group and in the group 'All ratings', so every answer exists for both."""
    return f"explode(array_compact(array('All ratings', {rating_band(elo)}))) AS rating_band"


# Games by rating group, using the average of the two players.
RATED = f"SELECT *, {bands('(white_elo + black_elo) / 2')} FROM games"

# Every game twice, once from each player's side; the group follows that player's rating.
SIDES = f"""
    SELECT {bands('white_elo')}, game_id, played_at, month, family, 'white' AS color, white AS player, white_elo AS elo,
           black_elo AS opponent_elo, CASE result WHEN '1-0' THEN 1.0 WHEN '0-1' THEN 0.0 ELSE 0.5 END AS score FROM games
    UNION ALL
    SELECT {bands('black_elo')}, game_id, played_at, month, family, 'black', black, black_elo, white_elo,
           CASE result WHEN '0-1' THEN 1.0 WHEN '1-0' THEN 0.0 ELSE 0.5 END FROM games"""

QUESTIONS = {
    # 1. Results by opening family and rating group, with the rank of the family inside the group.
    "q01_results_by_opening": f"""
        SELECT rating_band, family, games, white_pct, draw_pct, black_pct,
               RANK() OVER (PARTITION BY rating_band ORDER BY white_pct + draw_pct / 2 DESC) AS white_rank
        FROM (
            SELECT rating_band, family, count(*) AS games,
                   round(100 * avg(int(result = '1-0')), 1) AS white_pct,
                   round(100 * avg(int(result = '1/2-1/2')), 1) AS draw_pct,
                   round(100 * avg(int(result = '0-1')), 1) AS black_pct
            FROM rated GROUP BY 1, 2 HAVING count(*) >= 200)""",

    # 2. Popularity: share of the family in the games of a year, then the change from the previous year.
    "q02_popularity_trend": """
        WITH yearly AS (
            SELECT rating_band, year(to_date(month, 'yyyy-MM')) AS year, family, count(*) AS games FROM rated GROUP BY 1, 2, 3),
        shares AS (
            SELECT *, 100 * games / SUM(games) OVER (PARTITION BY rating_band, year) AS share_pct,
                   SUM(games) OVER (PARTITION BY rating_band, family) AS family_games FROM yearly)
        SELECT rating_band, year, family, games, round(share_pct, 2) AS share_pct,
               round(share_pct - CASE WHEN LAG(year) OVER w = year - 1 THEN LAG(share_pct) OVER w END, 2) AS change_pp
        FROM shares WHERE family_games >= 1000
        WINDOW w AS (PARTITION BY rating_band, family ORDER BY year)""",

    # 3. The ten most played families by year and how far they moved in the ranking.
    "q03_top_openings": """
        WITH ranked AS (
            SELECT *, DENSE_RANK() OVER (PARTITION BY rating_band, year ORDER BY games DESC) AS position
            FROM (SELECT rating_band, year(to_date(month, 'yyyy-MM')) AS year, family, count(*) AS games FROM rated GROUP BY 1, 2, 3)),
        moved AS (
            SELECT *, CASE WHEN LAG(year) OVER w = year - 1 THEN LAG(position) OVER w END AS previous_position
            FROM ranked WINDOW w AS (PARTITION BY rating_band, family ORDER BY year))
        SELECT *, previous_position - position AS places_gained FROM moved WHERE position <= 10""",

    # 4. Average game length.
    "q04_game_length": f"""
        SELECT family, result, rating_band, count(*) AS games, round(avg(plies) / 2, 1) AS avg_moves
        FROM rated
        GROUP BY 1, 2, 3 HAVING count(*) >= 50""",

    # 5. Draws over the years by rating difference, with a three-year moving average.
    "q05_draws": """
        SELECT *, round(AVG(draw_pct) OVER (PARTITION BY rating_band, elo_gap ORDER BY year ROWS BETWEEN 2 PRECEDING AND CURRENT ROW), 2)
                  AS draw_pct_3y
        FROM (
            SELECT rating_band, year(to_date(month, 'yyyy-MM')) AS year,
                   CASE WHEN abs(white_elo - black_elo) < 50 THEN '0-49' WHEN abs(white_elo - black_elo) < 100 THEN '50-99'
                        WHEN abs(white_elo - black_elo) < 200 THEN '100-199' ELSE '200+' END AS elo_gap,
                   count(*) AS games, round(100 * avg(int(result = '1/2-1/2')), 2) AS draw_pct
            FROM rated WHERE white_elo IS NOT NULL AND black_elo IS NOT NULL GROUP BY 1, 2, 3)""",

    # 6. The best players by opening family and colour.
    # Ordered by the lower bound of the Wilson interval (95%), not by the score itself: 90 out of 100 is worth more than 10 out of 10.
    "q06_best_players": f"""
        SELECT rating_band, family, color, player, games, score_pct, avg_elo, place FROM (
            SELECT *, ROW_NUMBER() OVER (PARTITION BY rating_band, family, color ORDER BY
                          (p + 1.9208 / games - 1.96 * sqrt(p * (1 - p) / games + 0.9604 / (games * games))) / (1 + 3.8416 / games)
                          DESC, avg_elo DESC, player) AS place
            FROM (
                SELECT rating_band, family, color, player, count(*) AS games, round(100 * avg(score), 1) AS score_pct,
                       round(avg(elo)) AS avg_elo, CAST(avg(score) AS DOUBLE) AS p
                FROM ({SIDES}) GROUP BY 1, 2, 3, 4 HAVING count(*) >= 10))
        WHERE place <= 10""",

    # 7. The longest winning streaks. The sample has gaps between months, so a streak does not carry over from month to month.
    "q07_win_streaks": f"""
        WITH numbered AS (
            SELECT *, ROW_NUMBER() OVER (PARTITION BY rating_band, player, month ORDER BY played_at, game_id)
                    - ROW_NUMBER() OVER (PARTITION BY rating_band, player, month, score = 1 ORDER BY played_at, game_id) AS island
            FROM ({SIDES}))
        SELECT * FROM (
            SELECT *, ROW_NUMBER() OVER (PARTITION BY rating_band ORDER BY wins DESC, avg_opponent_elo DESC, player) AS place
            FROM (
                SELECT rating_band, player, count(*) AS wins, min(played_at) AS first_win, max(played_at) AS last_win,
                       round(avg(elo)) AS avg_elo, round(avg(opponent_elo)) AS avg_opponent_elo
                FROM numbered WHERE score = 1 GROUP BY rating_band, player, month, island))
        WHERE place <= 50""",

    # 8. The ply after which a game leaves theory.
    "q08_theory_exit": f"""
        WITH seen AS (
            SELECT game_id, ply, COUNT(*) OVER (PARTITION BY position_key) AS position_games
            FROM moves WHERE ply <= {BOOK_PLIES}),
        exits AS (
            SELECT DISTINCT game_id,
                   MAX(CASE WHEN position_games >= {THEORY_GAMES} THEN ply END) OVER (PARTITION BY game_id) AS last_theory_ply
            FROM seen)
        SELECT rating_band, family, count(*) AS games, round(avg(last_theory_ply), 1) AS avg_theory_ply,
               percentile_approx(last_theory_ply, 0.5) AS median_theory_ply, max(last_theory_ply) AS max_theory_ply
        FROM exits JOIN rated USING (game_id)
        GROUP BY 1, 2 HAVING count(*) >= 200""",

    # 9. Openings in which a player rated at least 100 points lower wins most often.
    "q09_upsets": f"""
        SELECT rating_band, family, color AS underdog_color, count(*) AS games, round(100 * avg(int(score = 1)), 1) AS upset_pct,
               round(avg(opponent_elo - elo)) AS avg_elo_gap
        FROM ({SIDES}) WHERE opponent_elo - elo >= 100
        GROUP BY 1, 2, 3 HAVING count(*) >= 200""",

    # 10. Outcome by remaining time (deciles) and material; time per move from the previous state of the clock.
    # Every fifth move of a player is taken: neighbouring moves are almost the same state, and there is five times less to sort.
    # game_id and ply break ties between equal times, so that reprocessing gives the same result.
    "q10_clock_and_material": f"""
        WITH timed AS (
            SELECT game_id, ply, clock_seconds, white_material, black_material,
                   LAG(clock_seconds, 2) OVER (PARTITION BY game_id ORDER BY ply) AS previous_clock
            FROM moves),
        states AS (
            SELECT game_id, ply, rating_band, {TIME_CLASS} AS time_class, 100 * clock_seconds / base_seconds AS clock_pct,
                   previous_clock + increment_seconds - clock_seconds AS seconds_spent,
                   CASE WHEN {MATERIAL_DIFF} <= -3 THEN '-3 or less' WHEN {MATERIAL_DIFF} < 0 THEN '-1 to -2'
                        WHEN {MATERIAL_DIFF} = 0 THEN 'even' WHEN {MATERIAL_DIFF} < 3 THEN '+1 to +2'
                        ELSE '+3 or more' END AS material,
                   CASE WHEN result = '1/2-1/2' THEN 0.5 WHEN (result = '1-0') = (ply % 2 = 1) THEN 1.0 ELSE 0.0 END AS score
            FROM timed JOIN rated USING (game_id)
            WHERE previous_clock IS NOT NULL AND base_seconds > 0 AND ply % 10 IN (0, 1)),
        tiles AS (SELECT *, NTILE(10) OVER (PARTITION BY rating_band, time_class ORDER BY clock_pct, game_id, ply) AS clock_decile FROM states)
        SELECT rating_band, time_class, clock_decile, material, count(*) AS positions,
               round(min(clock_pct), 1) AS clock_pct_from, round(max(clock_pct), 1) AS clock_pct_to,
               round(avg(seconds_spent), 1) AS avg_seconds_spent,
               round(100 * avg(int(score = 1)), 1) AS win_pct, round(100 * avg(int(score = 0.5)), 1) AS draw_pct,
               round(100 * avg(int(score = 0)), 1) AS loss_pct
        FROM tiles GROUP BY 1, 2, 3, 4""",
    # The next two are not among the ten questions; they serve the display of games and openings (board/).
    # Variations inside an opening, e.g. all Sicilian Defenses, with their share and outcome.
    "opening_variations": f"""
        WITH counted AS (
            SELECT rating_band, family, opening, count(*) AS games, count_if(result = '1-0') AS white_wins,
                   count_if(result = '1/2-1/2') AS draws, count_if(result = '0-1') AS black_wins
            FROM rated WHERE family <> '' GROUP BY 1, 2, 3),
        shares AS (SELECT *, SUM(games) OVER (PARTITION BY rating_band, family) AS family_games FROM counted)
        SELECT *, round(100 * games / family_games, 1) AS share_pct FROM shares WHERE games >= {MIN_GAMES}""",
    # What has been played so far in a position from the book, and with what outcome.
    "next_moves": f"""
        WITH steps AS (
            SELECT game_id, ply, san, coalesce(
                       LAG(position_key) OVER (PARTITION BY game_id ORDER BY ply),
                       'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq -') AS position_key
            FROM moves WHERE ply <= {BOOK_PLIES}),
        counted AS (
            SELECT rating_band, position_key, san, count(*) AS games, count_if(result = '1-0') AS white_wins,
                   count_if(result = '1/2-1/2') AS draws, count_if(result = '0-1') AS black_wins
            FROM steps JOIN rated USING (game_id) GROUP BY 1, 2, 3),
        shares AS (SELECT *, SUM(games) OVER (PARTITION BY rating_band, position_key) AS position_games FROM counted)
        SELECT *, round(100 * games / position_games, 1) AS share_pct FROM shares WHERE position_games >= {MIN_GAMES}""",
}


def save(spark, name, sql):
    """Writes the query result to the curated zone and to PostgreSQL."""
    path = f"/lake/curated/{name}"
    (
        spark.sql(sql).coalesce(1).write.format("delta")
        .mode("overwrite").option("overwriteSchema", "true").save(path)
    )
    result = spark.read.format("delta").load(path)
    rows = result.count()
    if not rows:
        raise SystemExit(f"{name} has no results")
    (
        result.write.format("jdbc")
        .option("url", "jdbc:postgresql://postgres:5432/serving")
        .option("driver", "org.postgresql.Driver")
        .option("user", "chess").option("password", os.environ["POSTGRES_PASSWORD"])
        .option("dbtable", name).option("truncate", "true")
        .mode("overwrite").save()
    )
    print(f"{name}: {rows} rows")


def main(name):
    from pyspark.sql import SparkSession

    spark = SparkSession.builder.appName(name).getOrCreate()
    for table in ("games", "moves"):
        spark.read.format("delta").load(f"/lake/transformed/{table}").createOrReplaceTempView(table)
    spark.sql(RATED).createOrReplaceTempView("rated")
    save(spark, name, QUESTIONS[name])


if __name__ == "__main__":
    main(sys.argv[1])
