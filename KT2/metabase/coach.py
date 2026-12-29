"""Dashboards for the coach: one player (lesson preparation) and opening history (the ten questions from the specification)."""
from charts import (BROWN, DARK, GREEN, GREY, LIGHT, NO_TITLES, PAGE, PERCENT, PERCENT_BAR, RED, WRAP, about, chart, columns, paint)

PLAYERS = "SELECT player AS \"Player\", sum(games) AS \"Games\", round((sum(avg_elo * games) / sum(games))::numeric) AS \"Average rating\" FROM player_summary GROUP BY player ORDER BY 2 DESC, 1"
# The type of game the player plays most: the clock cannot be compared between types.
FAVOURITE = "(SELECT time_class FROM player_summary WHERE player = {{player}} GROUP BY 1 ORDER BY sum(games) DESC LIMIT 1)"
CONTROLS = "CASE time_class WHEN 'bullet' THEN 1 WHEN 'blitz' THEN 2 WHEN 'rapid' THEN 3 ELSE 4 END"
CLOCK = "array_position(ARRAY['More than 3 minutes', '1 to 3 minutes', '30 to 60 seconds', '10 to 30 seconds', '10 seconds or less'], time_left)"
SPEEDS = {"Bullet": DARK, "Blitz": GREEN, "Rapid": BROWN, "Classical": GREY}

# Findings for the lesson, each from one table. Rows without enough games are left out.
FINDINGS = f"""
WITH families AS (
    SELECT family, color, sum(games) AS games, sum(score_pct * games) / sum(games) AS score, sum(expected_pct * games) / sum(games) AS expected,
           sum((score_pct - expected_pct) * games) / 100 AS points
    FROM player_openings WHERE player = {{{{player}}}} GROUP BY family, color HAVING sum(games) >= 30),
  worst AS (SELECT * FROM families WHERE points < -1 ORDER BY points LIMIT 1),
  best AS (SELECT * FROM families WHERE points > 1 ORDER BY points DESC LIMIT 1),
  fix AS (SELECT * FROM player_weak_spots WHERE player = {{{{player}}}} AND games >= 20 AND better_move <> san
          AND better_pct >= coalesce(everyone_pct, 0) + 3 ORDER BY points_lost DESC LIMIT 1),
  clock AS (
    SELECT time_class, (array_agg(time_left ORDER BY {CLOCK} DESC))[1] AS short, (array_agg(blunder_pct ORDER BY {CLOCK} DESC))[1] AS short_pct,
           (array_agg(time_left ORDER BY {CLOCK}))[1] AS long, (array_agg(blunder_pct ORDER BY {CLOCK}))[1] AS long_pct
    FROM player_time_trouble WHERE player = {{{{player}}}} AND moves >= 100 GROUP BY time_class HAVING count(*) > 1),
  slump AS (SELECT * FROM clock WHERE short_pct - long_pct >= 5 ORDER BY short_pct - long_pct DESC LIMIT 1),
  speed AS (SELECT sum(move_seconds * games) / sum(games) AS own, sum(opponent_move_seconds * games) / sum(games) AS other
            FROM player_summary WHERE player = {{{{player}}}} AND time_class = {FAVOURITE}),
  form AS (
    SELECT elo, month, first_value(elo) OVER w AS before, first_value(month) OVER w AS since, row_number() OVER (ORDER BY month DESC) AS n
    FROM player_progress WHERE player = {{{{player}}}} AND time_class = {FAVOURITE}
    WINDOW w AS (ORDER BY to_date(month, 'YYYY-MM') RANGE BETWEEN '1 year' PRECEDING AND CURRENT ROW)),
  found(n, topic, finding) AS (
    SELECT 1, 'Fix this move', 'After ' || line || ' stop playing ' || move || ': it scores ' || round(score_pct)::int || '% in ' || games || ' games. Try '
        || better_move || ', which scores ' || round(better_pct)::int || '% for players rated ' || rating_band || '.' FROM fix
    UNION ALL
    SELECT 2, 'Weak opening', family || ' as ' || initcap(color) || ' scores ' || round(score::numeric)::int || '% in ' || games || ' games. The ratings predict '
        || round(expected::numeric)::int || '%, so it cost about ' || round(-points)::int || ' points.' FROM worst
    UNION ALL
    SELECT 3, 'Short of time', 'In ' || time_class || ', blunders rise from ' || round(long_pct::numeric)::int || '% of moves (' || lower(long) || ' left) to '
        || round(short_pct::numeric)::int || '% (' || lower(short) || ' left).' FROM slump
    UNION ALL
    SELECT 4, 'Keep playing', family || ' as ' || initcap(color) || ' scores ' || round(score::numeric)::int || '% in ' || games || ' games, '
        || round((score - expected)::numeric)::int || ' percentage points above the prediction.' FROM best
    UNION ALL
    SELECT 5, 'Pace', 'Spends ' || round(own::numeric, 1) || ' seconds per move in ' || {FAVOURITE} || ', opponents ' || round(other::numeric, 1) || '.' FROM speed WHERE own IS NOT NULL
    UNION ALL
    SELECT 6, 'Form', initcap({FAVOURITE}) || ' rating ' || CASE WHEN elo > before THEN 'rose' WHEN elo < before THEN 'fell' ELSE 'stayed level' END || ' from ' || before || ' to ' || elo
        || ' between ' || to_char(to_date(since, 'YYYY-MM'), 'FMMonth YYYY') || ' and ' || to_char(to_date(month, 'YYYY-MM'), 'FMMonth YYYY') || '.' FROM form WHERE n = 1 AND since <> month)
SELECT topic AS "Topic", finding AS "What the games show" FROM found ORDER BY n"""

FINDINGS_LOOK = {**columns(**{"What the games show": WRAP}), "table.column_widths": [110, 300],
                 **about("Written from the player's own games. Blunder: a move that loses two pawns or more according to Stockfish, a chess engine.")}


def points_by_opening(color):
    """The most points lost and won compared with the expected score, as two series so that each has its own colour."""
    return f"""
WITH f AS (SELECT family, sum(games) AS games, sum((score_pct - expected_pct) * games) / 100 AS points FROM player_openings
           WHERE player = {{{{player}}}} AND color = '{color}' GROUP BY family HAVING sum(games) >= 15),
  r AS (SELECT *, row_number() OVER (ORDER BY points) AS low, row_number() OVER (ORDER BY points DESC) AS high FROM f)
SELECT family || ' (' || games || ')' AS "Opening (games)", round(least(points, 0)::numeric, 1) AS "Points lost", round(greatest(points, 0)::numeric, 1) AS "Points gained"
FROM r WHERE low <= 6 OR high <= 6 ORDER BY points"""


POINTS = {**chart("Opening (games)", "Points lost", "Points gained"), "stackable.stack_type": "stacked", **paint({"Points lost": BROWN, "Points gained": GREEN}), **NO_TITLES,
          **about("Points against what the ratings predict: a win is 1 point, a draw is half. Openings with at least 15 games.")}

# Openings that can reach the top six in some rating range (query over q02_popularity_trend, 13 openings).
POPULARITY = {"Sicilian Defense": DARK, "Queen's Pawn Game": GREEN, "Caro-Kann Defense": BROWN, "English Opening": "#7a9cb8",
              "French Defense": LIGHT, "Italian Game": "#8fbfa6", "King's Pawn Game": "#9a7b5a", "Modern Defense": GREY,
              "Nimzo-Larsen Attack": "#5b9a7b", "Queen's Gambit Declined": "#7d6f9e", "Scandinavian Defense": RED,
              "Benoni Defense": "#4f6d5a", "Hungarian Opening": "#b8b06a"}

POPULARITY_TREND = ("SELECT year::text AS \"Year\", family AS \"Opening\", share_pct AS \"Share (%)\" FROM q02_popularity_trend WHERE rating_band = {{rating}} AND family IN ("
                    "SELECT family FROM q02_popularity_trend WHERE rating_band = {{rating}} GROUP BY family HAVING count(*) = (SELECT count(DISTINCT year) FROM q02_popularity_trend) ORDER BY max(share_pct) - min(share_pct) DESC LIMIT 6) "
                    "ORDER BY year")
POPULARITY_LOOK = {**chart("Year", "Share (%)", series="Opening"), "graph.y_axis.title_text": "Share of games (%)", "graph.x_axis.title_text": " ", **paint(POPULARITY),
                   **about("The six openings whose share of games changed the most. Openings that Lichess renamed are left out.", 2)}

# The same split as rating_band in spark/jobs/common.py; the first value covers all games.
LEVELS = ["All ratings", "Under 1200", "1200-1399", "1400-1599", "1600-1799", "1800-1999", "2000-2199", "2200 and over"]
LEVEL = "1600-1799"  # initial choice: the group of the player Papp04
LATEST = "(SELECT max(year) FROM q03_top_openings)"

RESULTS = {**chart("Opening", "White wins", "Draw", "Black wins"), "stackable.stack_type": "stacked", **paint({"White wins": LIGHT, "Draw": GREY, "Black wins": DARK}), **NO_TITLES,
           "graph.y_axis.auto_range": False, "graph.y_axis.min": 0, "graph.y_axis.max": 100,
           **columns(**{c: PERCENT for c in ("White wins", "Draw", "Black wins")}), **about("How the games ended, sorted by points for that color. Openings with at least 200 games. Click a bar to choose the opening, then see it in the Explore tab.", 1)}

MOST_PLAYED = ("SELECT position AS \"Rank\", family AS \"Opening\", games AS \"Games\", "
               "CASE WHEN previous_position IS NULL THEN 'new' WHEN places_gained > 0 THEN 'up ' || places_gained WHEN places_gained < 0 THEN 'down ' || -places_gained ELSE 'same' END AS \"Since last year\" "
               f"FROM q03_top_openings WHERE rating_band = {{{{rating}}}} AND year = {LATEST} ORDER BY position")

DASHBOARDS = {
    "Coach: player analysis": {
        "filters": {"player": "Player"},
        "tabs": {
            "Lesson plan": [
                ("Board", "page", "?view=player&player={{player}}", {}, PAGE),
                ("Rating", "scalar",
                 f"SELECT elo AS \"Rating\" FROM player_progress WHERE player = {{{{player}}}} AND time_class = {FAVOURITE} ORDER BY month DESC LIMIT 1",
                 about("Latest rating in the time control the player uses most."), (16, 0, 4, 2)),
                ("Games analysed", "scalar", "SELECT sum(games) AS \"Games\" FROM player_summary WHERE player = {{player}}",
                 about("All colors and time controls."), (20, 0, 4, 2)),
                ("Score", "scalar", "SELECT round((sum(score_pct * games) / sum(games))::numeric) AS \"Score\" FROM player_summary WHERE player = {{player}}",
                 {**columns(Score=PERCENT), **about("Points per game as a percent. A win is 1, a draw is half, a loss is 0.")}, (16, 2, 4, 2)),
                ("Score the ratings predict", "scalar",
                 "SELECT round((sum(expected_pct * games) / sum(games))::numeric) AS \"Expected\" FROM player_summary WHERE player = {{player}}",
                 {**columns(Expected=PERCENT), **about("Expected score from both players' ratings. About 50% between equal players.")}, (20, 2, 4, 2)),
                ("What to work on", "table", FINDINGS,
                 FINDINGS_LOOK, (16, 4, 8, 6)),
            ],
            "Openings": [
                ("As White: points against the rating prediction", "row", points_by_opening("white"), POINTS, (0, 0, 12, 10)),
                ("As Black: points against the rating prediction", "row", points_by_opening("black"), POINTS, (12, 0, 12, 10)),
                ("Moves that cost the most points", "table",
                 "SELECT family AS \"Opening\", initcap(color) AS \"Color\", CASE line WHEN '' THEN 'Starting position' ELSE line END AS \"Position\", move AS \"Move played\", games AS \"Games\", "
                 "score_pct AS \"Score\", expected_pct AS \"Expected\", coalesce(round(everyone_pct)::int || '%', '-') AS \"Peers with this move\", "
                 "CASE WHEN better_move <> san AND better_pct >= coalesce(everyone_pct, 0) + 3 THEN better_move || ', ' || round(better_pct)::int || '%' ELSE '-' END AS \"Better move for peers\" "
                 "FROM player_weak_spots WHERE player = {{player}} AND games >= 10 ORDER BY points_lost DESC LIMIT 15",
                 {**columns(Score=PERCENT, Expected=PERCENT),
                  **about("Moves repeated in at least 10 games that score below the prediction. Peers are players in the same rating range. "
                          "A dash under Better move means that peers have no clearly better choice, so study what follows the move. The rows with a better move are on the board in the Lesson plan tab.")}, (0, 10, 24, 9)),
            ],
            "Clock": [
                ("Blunders by time left on the clock", "line",
                 f"SELECT time_left AS \"Time left\", initcap(time_class) AS \"Time control\", blunder_pct AS \"Blunders (%)\" FROM player_time_trouble WHERE player = {{{{player}}}} ORDER BY {CLOCK}, {CONTROLS}",
                 {**chart("Time left", "Blunders (%)", series="Time control"), **paint(SPEEDS), "graph.x_axis.title_text": " ", "graph.y_axis.title_text": "Moves that are blunders (%)", "graph.show_values": True,
                  **about("Blunder: a move that loses two pawns or more. Sample of moves after move 10 from positions where neither side is more than three pawns ahead.")}, (0, 0, 24, 9)),
                ("Move quality in detail", "table",
                 "SELECT initcap(time_class) AS \"Time control\", time_left AS \"Time left\", moves AS \"Moves checked\", move_seconds AS \"Seconds per move\", blunder_pct AS \"Blunders\", "
                 "pawns_lost AS \"Pawns lost per move\", best_pct AS \"Found the best move\", typical_pct AS \"Played the typical human move\" "
                 f"FROM player_time_trouble WHERE player = {{{{player}}}} ORDER BY {CONTROLS}, {CLOCK}",
                 {**columns(**{"Blunders": {**PERCENT_BAR, "decimals": 1}, "Found the best move": PERCENT, "Played the typical human move": PERCENT,
                               "Seconds per move": {"decimals": 1}, "Pawns lost per move": {"decimals": 2}}),
                  **about("Best move: the first choice of Stockfish, a chess engine. Typical human move: the first choice of Maia-3, a model trained on human games, at the player's rating.")}, (0, 9, 24, 7)),
                ("Seconds per move", "bar",
                 "SELECT initcap(time_class) AS \"Time control\", round((sum(move_seconds * games) / sum(games))::numeric, 1) AS \"This player\", "
                 "round((sum(opponent_move_seconds * games) / sum(games))::numeric, 1) AS \"Opponents\" FROM player_summary "
                 f"WHERE player = {{{{player}}}} AND time_class IN ('bullet', 'blitz', 'rapid') GROUP BY time_class ORDER BY {CONTROLS}",
                 {**chart("Time control", "This player", "Opponents"), **paint({"This player": GREEN, "Opponents": GREY}), "graph.show_values": True, **NO_TITLES,
                  **about("Average time spent on one move.")}, (0, 16, 12, 8)),
                ("Clock left during the game", "line",
                 "SELECT move_number AS \"Move\", CASE outcome WHEN 'won' THEN 'Won games' ELSE 'Lost games' END AS \"Result\", clock_pct AS \"Clock left (%)\" "
                 f"FROM player_clock WHERE player = {{{{player}}}} AND time_class = {FAVOURITE} AND move_number <= 60 ORDER BY 1",
                 {**chart("Move", "Clock left (%)", series="Result"), **paint({"Won games": GREEN, "Lost games": BROWN}), "graph.y_axis.title_text": "Starting clock left (%)",
                  **about("Most played time control, average over games, up to move 60.")}, (12, 16, 12, 8)),
            ],
            "Progress": [
                ("Rating by month", "line",
                 "SELECT to_date(month, 'YYYY-MM') AS \"Month\", initcap(time_class) AS \"Time control\", elo AS \"Rating\" FROM player_progress WHERE player = {{player}} ORDER BY 1",
                 {**chart("Month", "Rating", series="Time control"), "graph.y_axis.auto_range": True, "graph.y_axis.unpin_from_zero": True, **paint(SPEEDS), "graph.x_axis.title_text": " ",
                  **about("The last rating of each month with games.")}, (0, 0, 24, 9)),
                ("Results by time control and color", "table",
                 "SELECT initcap(time_class) AS \"Time control\", initcap(color) AS \"Color\", games AS \"Games\", round(games * win_pct / 100)::int AS \"Won\", "
                 "round(games * draw_pct / 100)::int AS \"Drawn\", round(games * loss_pct / 100)::int AS \"Lost\", score_pct AS \"Score\", expected_pct AS \"Expected\" "
                 "FROM player_summary WHERE player = {{player}} ORDER BY games DESC",
                 {**columns(Score=PERCENT, Expected=PERCENT), **about("Expected is the score the ratings predict.")}, (0, 9, 12, 7)),
                ("How wins and losses end", "bar",
                 "SELECT CASE outcome WHEN 'won' THEN 'Won' ELSE 'Lost' END AS \"Result\", "
                 "CASE ending WHEN 'checkmate' THEN 'Checkmate' WHEN 'resignation' THEN 'Resignation' WHEN 'time' THEN 'Time out' ELSE 'Other' END AS \"How it ended\", round(100.0 * games / sum(games) OVER (PARTITION BY outcome), 1) AS \"Games (%)\" "
                 "FROM player_endings WHERE player = {{player}} AND outcome <> 'drawn' ORDER BY outcome DESC, 2",
                 {**chart("Result", "Games (%)", series="How it ended"), "stackable.stack_type": "stacked", "graph.show_values": True, "graph.show_stack_values": "series", "graph.y_axis.auto_range": False, "graph.y_axis.max": 100, "graph.x_axis.title_text": " ",
                  **paint({"Checkmate": GREEN, "Resignation": "#8fbfa6", "Time out": BROWN, "Other": LIGHT})}, (12, 9, 12, 7)),
                ("Choose another player", "table", PLAYERS, about("Click a name to analyse that player."), (0, 16, 24, 8)),
            ],
        },
    },
    "Coach: opening history": {
        "filters": {"rating": "Rating", "opening": "Opening"},
        "tabs": {
            "Explore": [
                ("Board", "page", "?view=openings&opening={{opening}}&rating={{rating}}", {}, PAGE),
                ("Games in this rating range", "scalar",
                 "SELECT max(position_games) AS \"Games\" FROM next_moves WHERE rating_band = {{rating}} AND position_key = 'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq -'",
                 about("Archive games whose two players average this rating. January of each year from 2018 to 2026."), (16, 0, 8, 2)),
                ("Most played this year", "table",
                 MOST_PLAYED,
                 about("Click an opening to see it on the board. The latest year in the archive.", 3), (16, 2, 8, 8)),
                ("Popularity by year", "line",
                 POPULARITY_TREND, POPULARITY_LOOK, (0, 10, 24, 8)),
            ],
            "What scores": [
                ("Best results for White", "row",
                 "SELECT family AS \"Opening\", white_pct AS \"White wins\", draw_pct AS \"Draw\", black_pct AS \"Black wins\" FROM q01_results_by_opening WHERE rating_band = {{rating}} ORDER BY white_rank LIMIT 10",
                 RESULTS, (0, 0, 12, 10)),
                ("Best results for Black", "row",
                 "SELECT family AS \"Opening\", white_pct AS \"White wins\", draw_pct AS \"Draw\", black_pct AS \"Black wins\" FROM q01_results_by_opening WHERE rating_band = {{rating}} ORDER BY white_rank DESC LIMIT 10",
                 RESULTS, (12, 0, 12, 10)),
                ("Where the lower-rated player wins most", "row",
                 "SELECT family || ' as ' || initcap(underdog_color) AS \"Opening and color\", upset_pct AS \"Lower-rated player wins\" FROM q09_upsets WHERE rating_band = {{rating}} ORDER BY upset_pct DESC LIMIT 12",
                 {**chart("Opening and color", "Lower-rated player wins"), **paint({"Lower-rated player wins": GREEN}), **NO_TITLES, "graph.show_values": True, **columns(**{"Lower-rated player wins": PERCENT}),
                  **about("Share of games won by the lower-rated player, by opening and the color they played.", 9)}, (0, 10, 12, 10)),
                ("Best scores by opening", "table",
                 "SELECT family AS \"Opening\", " + ", ".join(
                     f"coalesce(max(player || ', ' || round(score_pct)::int || '% in ' || games) FILTER (WHERE color = '{color}' AND score_pct > 50), '-') AS \"Best with {color.title()}\"" for color in ("white", "black")) +
                 " FROM q06_best_players LEFT JOIN (SELECT DISTINCT family, family_games FROM opening_variations WHERE rating_band = {{rating}}) v USING (family) "
                 "WHERE rating_band = {{rating}} AND place = 1 GROUP BY family, family_games ORDER BY family_games DESC NULLS LAST, family",
                 about("Score and number of games. Players need at least 10 games in that opening and color, and more games count for more. A dash means that nobody with enough games scores above 50%.", 6), (12, 10, 12, 10)),
            ],
            "How games go": [
                ("Win rate by clock and material, blitz", "line",
                 "SELECT CASE WHEN clock_decile = 10 THEN round(low)::int || '% or more' "
                 "ELSE round(low)::int || '-' || round(high)::int || '%' END AS \"Clock left (% of the start)\", "
                 "CASE material WHEN 'even' THEN 'Even' ELSE material || ' pawns' END AS \"Material\", win_pct AS \"Win rate (%)\" FROM "
                 "(SELECT *, min(clock_pct_from) OVER (PARTITION BY clock_decile) AS low, max(clock_pct_to) OVER (PARTITION BY clock_decile) AS high "
                 "FROM q10_clock_and_material WHERE rating_band = {{rating}} AND time_class = 'blitz') t "
                 "ORDER BY clock_decile, array_position(ARRAY['+3 or more', '+1 to +2', 'even', '-1 to -2', '-3 or less'], material)",
                 {**chart("Clock left (% of the start)", "Win rate (%)", series="Material"),
                  **paint({"+3 or more pawns": GREEN, "+1 to +2 pawns": "#8fbfa6", "Even": GREY, "-1 to -2 pawns": "#dba08f", "-3 or less pawns": RED}),
                  **about("How often a player wins with that much time and material. Three pawns is worth a knight or a bishop.", 10)}, (0, 0, 24, 9)),
                ("Game length, in moves above or below average", "row",
                 "WITH f AS (SELECT family, sum(avg_moves * games) / sum(games) AS moves, sum(games) AS games FROM q04_game_length WHERE rating_band = {{rating}} GROUP BY family), "
                 "a AS (SELECT sum(moves * games) / sum(games) AS usual FROM f) "
                 "SELECT family AS \"Opening\", round(least(moves - usual, 0)::numeric, 1) AS \"Shorter\", round(greatest(moves - usual, 0)::numeric, 1) AS \"Longer\" "
                 "FROM (SELECT * FROM f ORDER BY games DESC LIMIT 12) t, a ORDER BY moves - usual DESC",
                 {**chart("Opening", "Shorter", "Longer"), "stackable.stack_type": "stacked", **paint({"Shorter": BROWN, "Longer": GREEN}), **NO_TITLES,
                  **about("Difference from the average number of moves, for the 12 most played openings.", 4)}, (0, 9, 12, 9)),
                ("Moves in known theory", "row",
                 "SELECT family AS \"Opening\", round((avg_theory_ply / 2)::numeric, 1) AS \"Moves in known theory\" FROM q08_theory_exit WHERE rating_band = {{rating}} ORDER BY avg_theory_ply DESC LIMIT 12",
                 {**chart("Opening", "Moves in known theory"), **paint({"Moves in known theory": GREEN}), **NO_TITLES, "graph.show_values": True,
                  **about("Average number of moves before the players leave the opening book. The 12 deepest openings.", 8)}, (12, 9, 12, 9)),
                ("Draws by rating gap", "line",
                 "SELECT year::text AS \"Year\", elo_gap || ' points apart' AS \"Rating gap\", draw_pct_3y AS \"Draws (%)\" FROM q05_draws WHERE rating_band = {{rating}} ORDER BY year, split_part(replace(elo_gap, '+', '-'), '-', 1)::int",
                 {**chart("Year", "Draws (%)", series="Rating gap"), "graph.x_axis.title_text": " ",
                  **paint({"0-49 points apart": GREEN, "50-99 points apart": "#8fbfa6", "100-199 points apart": GREY, "200+ points apart": BROWN}),
                  **about("Share of games drawn, averaged over 3 years, by the rating gap between the players.", 5)}, (0, 18, 12, 9)),
                ("Longest winning streaks", "table",
                 "SELECT player AS \"Player\", wins AS \"Wins in a row\", avg_elo AS \"Rating\", avg_opponent_elo AS \"Opponents\", "
                 "to_char(first_win, 'FMMonth YYYY') AS \"When\" FROM q07_win_streaks WHERE rating_band = {{rating}} ORDER BY wins DESC LIMIT 20",
                 {**columns(**{"Wins in a row": {"show_mini_bar": True}}), **about("Consecutive wins among the player's games in the archive.", 7)}, (12, 18, 12, 9)),
            ],
        },
    },
}
