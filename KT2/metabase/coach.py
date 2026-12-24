"""Kontrolne table za trenera."""
from charts import chart, stacked

PLAYERS = "SELECT player AS \"Player\", sum(games) AS \"Games\" FROM player_summary GROUP BY player ORDER BY 2 DESC, 1"
# Vrsta partija koju igrač najviše igra: sat se ne može porediti između njih.
FAVOURITE = "(SELECT time_class FROM player_summary WHERE player = {{player}} GROUP BY 1 ORDER BY sum(games) DESC LIMIT 1)"

OPENINGS = """
SELECT family AS "Opening family", sum(games) AS "Games", round(sum(share_pct)::numeric, 1) AS "Share (%)",
       round((sum(score_pct * games) / sum(games))::numeric, 1) AS "Score (%)",
       round((sum(expected_pct * games) / sum(games))::numeric, 1) AS "Predicted (%)",
       round((sum((score_pct - expected_pct) * games) / sum(games))::numeric, 1) AS "Difference"
FROM player_openings WHERE player = {{{{player}}}} AND color = '{color}' GROUP BY family ORDER BY 2 DESC LIMIT 100"""

DASHBOARDS = {
    "Coach: opening history": {
        "filters": {"opening": "Opening"},
        "board": ("?opening={{opening}}", 0, 13),
        "cards": [
            ("1. White's results by opening, rating 1800-2199", "row",
             "SELECT family AS \"Opening\", white_pct AS \"White wins\", draw_pct AS \"Draw\", black_pct AS \"Black wins\" FROM q01_results_by_opening "
             "WHERE rating_band = '1800-2199' ORDER BY white_rank LIMIT 15",
             stacked("Opening", "White wins", "Draw", "Black wins"), (0, 0, 12, 8)),
            ("2. Openings whose popularity changed the most", "line",
             "SELECT year::text AS \"Year\", family AS \"Opening\", share_pct AS \"Share (%)\" FROM q02_popularity_trend WHERE family IN ("
             "SELECT family FROM q02_popularity_trend GROUP BY family ORDER BY max(share_pct) - min(share_pct) DESC LIMIT 6) "
             "ORDER BY year", chart("Year", "Share (%)", series="Opening"), (12, 0, 12, 8)),
            ("3. Ten most played openings in the latest year", "table",
             "SELECT position AS \"Rank\", family AS \"Opening\", games AS \"Games\", previous_position AS \"Rank last year\", "
             "places_gained AS \"Places gained\" FROM q03_top_openings WHERE year = (SELECT max(year) FROM q03_top_openings) "
             "ORDER BY position", {}, (0, 8, 10, 7)),
            ("5. Draw rate by rating gap, 3-year moving average (%)", "line",
             "SELECT year::text AS \"Year\", elo_gap AS \"Rating gap\", draw_pct_3y AS \"Draws (%)\" FROM q05_draws ORDER BY year, elo_gap",
             chart("Year", "Draws (%)", series="Rating gap"), (10, 8, 14, 7)),
            ("4. Average game length by opening, rating 1800-2199", "row",
             "SELECT family AS \"Opening\", round((sum(avg_moves * games) / sum(games))::numeric, 1) AS \"Moves\" FROM q04_game_length "
             "WHERE rating_band = '1800-2199' GROUP BY family ORDER BY sum(games) DESC LIMIT 12",
             chart("Opening", "Moves"), (0, 15, 12, 8)),
            ("8. How deep players follow theory (half-moves)", "row",
             "SELECT family AS \"Opening\", avg_theory_ply AS \"Half-moves\" FROM q08_theory_exit ORDER BY avg_theory_ply DESC LIMIT 12",
             chart("Opening", "Half-moves"), (12, 15, 12, 8)),
            ("9. Where the lower-rated player wins most often (%)", "row",
             "SELECT family || ' (' || underdog_color || ')' AS \"Opening and color\", "
             "upset_pct AS \"Win rate (%)\" FROM q09_upsets ORDER BY upset_pct DESC LIMIT 12", chart("Opening and color", "Win rate (%)"), (0, 23, 12, 8)),
            ("10. Win rate by remaining time and material, blitz (%)", "line",
             "SELECT clock_decile AS \"Time left (decile)\", material AS \"Material\", win_pct AS \"Win rate (%)\" FROM q10_clock_and_material "
             "WHERE time_class = 'blitz' ORDER BY clock_decile", chart("Time left (decile)", "Win rate (%)", series="Material"),
             (12, 23, 12, 8)),
            ("6. Best players by opening and color", "table",
             "SELECT family AS \"Opening\", color AS \"Color\", place AS \"Rank\", player AS \"Player\", games AS \"Games\", "
             "score_pct AS \"Score (%)\", avg_elo AS \"Rating\" FROM q06_best_players ORDER BY family, color, place", {}, (0, 31, 12, 8)),
            ("7. Longest winning streaks", "table",
             "SELECT player AS \"Player\", wins AS \"Wins\", avg_elo AS \"Rating\", avg_opponent_elo AS \"Opponent rating\", "
             "first_win AS \"From\", last_win AS \"To\" FROM q07_win_streaks ORDER BY wins DESC LIMIT 50", {}, (12, 31, 12, 8)),
        ],
    },
    "Coach: player analysis": {
        "filters": {"player": "Player", "show": "Show on board"},
        "board": ("?player={{player}}&show={{show}}", 3, 13),
        "cards": [
            ("Games analyzed", "scalar", "SELECT sum(games) FROM player_summary WHERE player = {{player}}", {}, (0, 0, 6, 3)),
            ("Score (%)", "scalar",
             "SELECT round((sum(score_pct * games) / sum(games))::numeric, 1) FROM player_summary WHERE player = {{player}}",
             {}, (6, 0, 6, 3)),
            ("Score predicted by ratings (%)", "scalar",
             "SELECT round((sum(expected_pct * games) / sum(games))::numeric, 1) FROM player_summary WHERE player = {{player}}",
             {}, (12, 0, 6, 3)),
            ("Latest rating, most played time control", "scalar",
             f"SELECT elo FROM player_progress WHERE player = {{{{player}}}} AND time_class = {FAVOURITE} ORDER BY month DESC LIMIT 1",
             {}, (18, 0, 6, 3)),
            ("Moves that cost the most points", "table",
             "SELECT line AS \"Position\", color AS \"Color\", san AS \"Plays\", games AS \"Times\", score_pct AS \"Score (%)\", "
             "expected_pct AS \"Predicted (%)\", points_lost AS \"Points lost\", "
             "CASE WHEN better_move <> san THEN better_move END AS \"Best-scoring common move\", "
             "CASE WHEN better_move <> san THEN better_pct END AS \"Its score, all players (%)\" "
             "FROM player_weak_spots WHERE player = {{player}} ORDER BY points_lost DESC LIMIT 50", {}, (0, 3, 24, 8)),
            ("Openings as White", "table", OPENINGS.format(color="white"), {}, (0, 11, 12, 8)),
            ("Openings as Black", "table", OPENINGS.format(color="black"), {}, (12, 11, 12, 8)),
            ("Rating by month", "line",
             "SELECT to_date(month, 'YYYY-MM') AS \"Month\", time_class AS \"Time control\", elo AS \"Rating\" FROM player_progress "
             "WHERE player = {{player}} ORDER BY 1", {**chart("Month", "Rating", series="Time control"), "graph.y_axis.unpin_from_zero": True}, (0, 19, 11, 8)),
            ("Results by time control and color", "table",
             "SELECT time_class AS \"Time control\", color AS \"Color\", games AS \"Games\", win_pct AS \"Won (%)\", "
             "draw_pct AS \"Drawn (%)\", loss_pct AS \"Lost (%)\", score_pct AS \"Score (%)\", expected_pct AS \"Predicted (%)\" "
             "FROM player_summary WHERE player = {{player}} ORDER BY games DESC", {}, (11, 19, 13, 8)),
            ("Clock left by move number, most played time control (%)", "line",
             "SELECT move_number AS \"Move\", outcome AS \"Game\", clock_pct AS \"Clock left (%)\" FROM player_clock "
             f"WHERE player = {{{{player}}}} AND time_class = {FAVOURITE} AND move_number <= 60 ORDER BY 1",
             chart("Move", "Clock left (%)", series="Game"), (0, 27, 12, 8)),
            ("How games end", "bar",
             "SELECT outcome AS \"Result\", ending AS \"Ending\", games AS \"Games\" FROM player_endings WHERE player = {{player}} "
             "ORDER BY CASE outcome WHEN 'won' THEN 1 WHEN 'drawn' THEN 2 ELSE 3 END, ending",
             {**chart("Result", "Games", series="Ending"), "stackable.stack_type": "stacked"}, (12, 27, 12, 8)),
            ("Pieces moved by stage of the game (moves 1-10, 11-25, 26+)", "bar",
             "SELECT phase AS \"Moves\", piece AS \"Piece\", share_pct AS \"Share (%)\" FROM player_pieces WHERE player = {{player}} "
             "ORDER BY phase, piece", {**chart("Moves", "Share (%)", series="Piece"), "stackable.stack_type": "stacked"},
             (0, 35, 10, 9)),
            ("Games, newest first", "table",
             "SELECT game_id AS \"Game\", played_at::date AS \"Date\", CASE color WHEN 'white' THEN black ELSE white END AS \"Opponent\", "
             "color AS \"Color\", CASE score WHEN 1 THEN 'won' WHEN 0 THEN 'lost' ELSE 'drawn' END AS \"Result\", "
             "opening AS \"Played opening\", time_class AS \"Time control\" FROM player_games WHERE player = {{player}} "
             "ORDER BY played_at DESC LIMIT 1000", {}, (10, 35, 14, 9)),
            ("Players", "table", PLAYERS, {}, (0, 44, 24, 6)),
        ],
    },
}
