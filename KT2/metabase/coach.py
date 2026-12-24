"""Kontrolne table za trenera."""
from charts import chart, stacked

GREEN, BROWN, GREY, DARK, LIGHT, RED = "#2f6f4f", "#b5835a", "#a5a5a5", "#5f6b7a", "#d9c7a3", "#b5493c"
TEXT = {"dashcard.background": False}  # tekst bez okvira
PLAYERS = "SELECT player AS \"Player\", sum(games) AS \"Games\" FROM player_summary GROUP BY player ORDER BY 2 DESC, 1"
# Vrsta partija koju igrač najviše igra: sat se ne može porediti između njih.
FAVOURITE = "(SELECT time_class FROM player_summary WHERE player = {{player}} GROUP BY 1 ORDER BY sum(games) DESC LIMIT 1)"


def paint(colors):
    return {"series_settings": {name: {"color": color} for name, color in colors.items()}}


def percent(alias, suffix="%"):
    return {"column_settings": {f'["name","{alias}"]': {"suffix": suffix}}}


# Poeni iznad ili ispod očekivanog: pobeda je 1, remi pola. Samo otvaranja sa bar 15 partija.
OPENING_POINTS = """
WITH o AS (SELECT family, sum(games) AS games, sum((score_pct - expected_pct) * games) / 100 AS pts
           FROM player_openings WHERE player = {{{{player}}}} AND color = '{color}' GROUP BY family HAVING sum(games) >= 15),
     r AS (SELECT *, row_number() OVER (ORDER BY pts DESC) AS best, row_number() OVER (ORDER BY pts) AS worst FROM o)
SELECT family || ' (' || games || ' games)' AS "Opening", round(greatest(pts, 0)::numeric, 1) AS "Points above expected",
       round(least(pts, 0)::numeric, 1) AS "Points below expected"
FROM r WHERE best <= 6 OR worst <= 6 ORDER BY pts DESC"""

OPENINGS = """
SELECT family AS "Opening", sum(games) AS "Games", round((sum(score_pct * games) / sum(games))::numeric) AS "Score (%)",
       round((sum(expected_pct * games) / sum(games))::numeric) AS "Expected (%)",
       round((sum((score_pct - expected_pct) * games) / 100)::numeric, 1) AS "Points vs expected"
FROM player_openings WHERE player = {{{{player}}}} AND color = '{color}' GROUP BY family ORDER BY 2 DESC LIMIT 100"""

# Predlog poteza iz player_weak_spots: ili je potez u redu, ili treba probati bolji poznat potez.
SUGGESTION = """CASE WHEN better_move IS NULL THEN 'Not enough other games to compare'
  WHEN better_move = san OR better_pct < everyone_pct + 3 THEN 'The move is fine, practise the positions after it'
  ELSE 'Try ' || better_move || ': others score ' || round(better_pct)::int || '% with it, '
       || round(everyone_pct)::int || '% with this move' END AS "Suggestion" """

DASHBOARDS = {
    "Coach: opening history": {
        "filters": {"opening": "Opening"},
        "board": ("?opening={{opening}}", 0, 13),
        "cards": [
            ("## Openings that win", "text", "## Openings that win", TEXT, (0, 0, 24, 1)),
            ("Which openings score best for White? (question 1)", "row",
             "SELECT family AS \"Opening\", white_pct AS \"White wins\", draw_pct AS \"Draw\", black_pct AS \"Black wins\" FROM q01_results_by_opening "
             "WHERE rating_band = '1800-2199' ORDER BY white_rank LIMIT 15",
             {**stacked("Opening", "White wins", "Draw", "Black wins"), **paint({"White wins": LIGHT, "Draw": GREY, "Black wins": DARK}),
              "card.description": "Players rated 1800-2199. Each bar shows how the games in that opening ended. Sorted by White's win rate."},
             (0, 1, 24, 9)),
            ("## Popularity", "text", "## Popularity", TEXT, (0, 10, 24, 1)),
            ("Which openings became more or less popular? (question 2)", "line",
             "SELECT year::text AS \"Year\", family AS \"Opening\", share_pct AS \"Share (%)\" FROM q02_popularity_trend WHERE family IN ("
             "SELECT family FROM q02_popularity_trend GROUP BY family HAVING count(*) = (SELECT count(DISTINCT year) FROM q02_popularity_trend) ORDER BY max(share_pct) - min(share_pct) DESC LIMIT 6) "
             "ORDER BY year", {**chart("Year", "Share (%)", series="Opening"), "graph.y_axis.title_text": "Share of games (%)",
              **paint({"Sicilian Defense": DARK, "Queen's Pawn Game": GREEN, "Caro-Kann Defense": BROWN, "Italian Game": "#8fbfa6",
                       "Modern Defense": GREY, "Queen's Gambit Declined": LIGHT}),
              "card.description": "The six openings whose share of games changed the most. Openings that Lichess renamed in the meantime are left out."},
             (0, 11, 12, 8)),
            ("Which openings were played most in the latest year? (question 3)", "table",
             "SELECT position AS \"Rank\", family AS \"Opening\", games AS \"Games\", previous_position AS \"Rank last year\", "
             "places_gained AS \"Places gained\" FROM q03_top_openings WHERE year = (SELECT max(year) FROM q03_top_openings) "
             "ORDER BY position", {"card.description": "The ten most played openings. Click an opening to see it on the board."}, (12, 11, 12, 8)),
            ("## Game length and draws", "text", "## Game length and draws", TEXT, (0, 19, 24, 1)),
            ("How many moves do games last in each opening? (question 4)", "row",
             "SELECT family AS \"Opening\", round((sum(avg_moves * games) / sum(games))::numeric, 1) AS \"Moves\" FROM q04_game_length "
             "WHERE rating_band = '1800-2199' GROUP BY family ORDER BY sum(games) DESC LIMIT 12",
             {**chart("Opening", "Moves"), **paint({"Moves": GREEN}), "card.description": "Players rated 1800-2199. Average number of moves per game."},
             (0, 20, 12, 8)),
            ("How many moves do players follow known theory? (question 8)", "row",
             "SELECT family AS \"Opening\", round((avg_theory_ply / 2)::numeric, 1) AS \"Moves in known theory\" FROM q08_theory_exit "
             "ORDER BY avg_theory_ply DESC LIMIT 12",
             {**chart("Opening", "Moves in known theory"), **paint({"Moves in known theory": GREEN}),
              "card.description": "Average number of moves before the players leave the known book moves."}, (12, 20, 12, 8)),
            ("How often do games end in a draw, by rating gap? (question 5)", "line",
             "SELECT year::text AS \"Year\", elo_gap AS \"Rating gap\", draw_pct_3y AS \"Draws (%)\" FROM q05_draws ORDER BY year, split_part(replace(elo_gap, '+', '-'), '-', 1)::int",
             {**chart("Year", "Draws (%)", series="Rating gap"), **paint({"0-49": "#1f4a37", "50-99": "#5b9a7b", "100-199": "#c9a27e", "200+": BROWN}),
              "card.description": "Share of games drawn, averaged over 3 years, by the rating gap between the players."},
             (0, 28, 24, 8)),
            ("## Upsets and time", "text", "## Upsets and time", TEXT, (0, 36, 24, 1)),
            ("Where does the lower-rated player win most often? (question 9)", "row",
             "SELECT family || ' (as ' || initcap(underdog_color) || ')' AS \"Opening and color\", "
             "upset_pct AS \"Win rate (%)\" FROM q09_upsets ORDER BY upset_pct DESC LIMIT 12",
             {**chart("Opening and color", "Win rate (%)"), **paint({"Win rate (%)": GREEN}),
              "card.description": "Share of games won by the lower-rated player, by opening and the color they played."}, (0, 37, 12, 8)),
            ("How does time left on the clock change the win rate? (question 10)", "line",
             "SELECT CASE WHEN clock_decile = 10 THEN round(low)::int || '% or more' "
             "ELSE round(low)::int || '-' || round(high)::int || '%' END AS \"Time left on the clock (% of the start)\", "
             "material AS \"Material\", win_pct AS \"Win rate (%)\" FROM "
             "(SELECT *, min(clock_pct_from) OVER (PARTITION BY clock_decile) AS low, max(clock_pct_to) OVER (PARTITION BY clock_decile) AS high "
             "FROM q10_clock_and_material WHERE time_class = 'blitz') t "
             "ORDER BY clock_decile, array_position(ARRAY['+3 or more', '+1 to +2', 'even', '-1 to -2', '-3 or less'], material)",
             {**chart("Time left on the clock (% of the start)", "Win rate (%)", series="Material"),
              **paint({"+3 or more": GREEN, "+1 to +2": "#8fbfa6", "even": GREY, "-1 to -2": "#dba08f", "-3 or less": RED}),
              "card.description": "Blitz games only. Each line is a material balance in pawns: +3 or more means the player is at least a piece up."}, (12, 37, 12, 8)),
            ("## Players", "text", "## Players", TEXT, (0, 45, 24, 1)),
            ("Who scores best in each opening? (question 6)", "table",
             "SELECT family AS \"Opening\", " + ", ".join(
                 f"coalesce(max(player) FILTER (WHERE color = '{color}'), '-') AS \"Best player with {color.title()}\", "
                 f"coalesce(max(round(score_pct)::int || '% in ' || games || ' games') FILTER (WHERE color = '{color}'), '-') AS \"Score with {color.title()}\""
                 for color in ("white", "black")) +
             " FROM q06_best_players LEFT JOIN (SELECT DISTINCT family, family_games FROM opening_variations) v USING (family) "
             "WHERE place = 1 GROUP BY family, family_games ORDER BY family_games DESC NULLS LAST, family",
             {"card.description": "One row per opening, most played first. The more games behind a score, the more it counts, so 90% in 100 games ranks "
              "above 100% in 10. Players need at least 10 games in that opening and color, a dash means nobody has that many."}, (0, 46, 24, 8)),
            ("Who had the longest winning streaks? (question 7)", "table",
             "SELECT player AS \"Player\", wins AS \"Wins\", avg_elo AS \"Rating\", avg_opponent_elo AS \"Opponent rating\", "
             "first_win AS \"From\", last_win AS \"To\" FROM q07_win_streaks ORDER BY wins DESC LIMIT 50", {}, (0, 54, 24, 8)),
        ],
    },
    "Coach: player analysis": {
        "filters": {"player": "Player", "show": "Show on board"},
        "board": ("?player={{player}}&show={{show}}", 3, 13),
        "cards": [
            ("Games", "scalar", "SELECT sum(games) AS \"Games\" FROM player_summary WHERE player = {{player}}",
             {"card.description": "Games in the database, all colors and time controls."}, (0, 0, 4, 3)),
            ("Score (%)", "scalar",
             "SELECT round((sum(score_pct * games) / sum(games))::numeric) AS \"Score\" FROM player_summary WHERE player = {{player}}",
             {"card.description": "Points per game as a percent. A win is 1, a draw is half, a loss is 0.", **percent("Score")}, (4, 0, 5, 3)),
            ("Expected score (%)", "scalar",
             "SELECT round((sum(expected_pct * games) / sum(games))::numeric) AS \"Expected\" FROM player_summary WHERE player = {{player}}",
             {"card.description": "The score the two ratings predict. About 50% between equal players. Below this, the player loses more than the rating suggests.",
              **percent("Expected")}, (9, 0, 5, 3)),
            ("Rating", "scalar",
             f"SELECT elo AS \"Rating\" FROM player_progress WHERE player = {{{{player}}}} AND time_class = {FAVOURITE} ORDER BY month DESC LIMIT 1",
             {"card.description": "Latest rating in the most played time control."}, (14, 0, 5, 3)),
            ("Seconds per move", "scalar",
             f"SELECT round((sum(move_seconds * games) / sum(games))::numeric, 1) AS \"Seconds\" FROM player_summary "
             f"WHERE player = {{{{player}}}} AND time_class = {FAVOURITE}",
             {"card.description": "Average time the player spends on one move, in the most played time control.", **percent("Seconds", " s")}, (19, 0, 5, 3)),
            ("## Moves to review", "text",
             "## Moves to review\n\n**Score** is points per game as a percent. **Expected** is the score the two ratings predict, "
             "about 50% between equal players.\n\nClick a position to see it on the board. Only positions with at least 10 games are listed.",
             TEXT, (0, 3, 24, 3)),
            ("Moves that lose the most points", "table",
             "SELECT family AS \"Opening\", line AS \"Position\", move AS \"Move played\", games AS \"Games\", "
             "wins || '-' || draws || '-' || losses AS \"Won-drawn-lost\", "
             "round(score_pct)::int || '% vs ' || round(expected_pct)::int || '% expected' AS \"Score vs expected\", "
             + SUGGESTION + " FROM player_weak_spots WHERE player = {{player}} AND games >= 10 ORDER BY points_lost DESC LIMIT 12",
             {"card.description": "Moves the player repeats in the same position and that score below expected. Click a position to see it on the board."},
             (0, 6, 24, 9)),
            ("## Openings", "text", "## Openings", TEXT, (0, 15, 24, 1)),
            ("Openings as White: points above or below expected", "row", OPENING_POINTS.format(color="white"),
             {**chart("Opening", "Points above expected", "Points below expected"), "stackable.stack_type": "stacked",
              **paint({"Points above expected": GREEN, "Points below expected": DARK}),
              "card.description": "A point is a win, or half a point for a draw. Points above expected: wins the ratings did not predict. Only openings with at least 15 games."},
             (0, 16, 12, 9)),
            ("Openings as Black: points above or below expected", "row", OPENING_POINTS.format(color="black"),
             {**chart("Opening", "Points above expected", "Points below expected"), "stackable.stack_type": "stacked",
              **paint({"Points above expected": GREEN, "Points below expected": DARK}),
              "card.description": "A point is a win, or half a point for a draw. Points above expected: wins the ratings did not predict. Only openings with at least 15 games."},
             (12, 16, 12, 9)),
            ("Full list: openings as White", "table", OPENINGS.format(color="white"),
             {"card.description": "Points vs expected: how many more or fewer points than the ratings predict, over all games."},
             (0, 25, 12, 9)),
            ("Full list: openings as Black", "table", OPENINGS.format(color="black"),
             {"card.description": "Points vs expected: how many more or fewer points than the ratings predict, over all games."},
             (12, 25, 12, 9)),
            ("## Results, time and rating", "text", "## Results, time and rating", TEXT, (0, 34, 24, 1)),
            ("Results by time control and color", "table",
             "SELECT time_class AS \"Time control\", initcap(color) AS \"Color\", games AS \"Games\", "
             "round(games * win_pct / 100)::int || '-' || round(games * draw_pct / 100)::int || '-' || round(games * loss_pct / 100)::int AS \"Won-drawn-lost\", "
             "round(score_pct)::int AS \"Score (%)\", round(expected_pct)::int AS \"Expected (%)\" "
             "FROM player_summary WHERE player = {{player}} ORDER BY games DESC",
             {"card.description": "Won-drawn-lost is the number of games. Score and expected are percents, see the explanation above the moves table."}, (0, 35, 12, 7)),
            ("Seconds per move: player and opponents", "bar",
             "SELECT time_class AS \"Time control\", round((sum(move_seconds * games) / sum(games))::numeric, 1) AS \"This player\", "
             "round((sum(opponent_move_seconds * games) / sum(games))::numeric, 1) AS \"Opponents\" FROM player_summary "
             "WHERE player = {{player}} AND time_class IN ('bullet', 'blitz', 'rapid') GROUP BY time_class "
             "ORDER BY CASE time_class WHEN 'bullet' THEN 1 WHEN 'blitz' THEN 2 ELSE 3 END",
             {**chart("Time control", "This player", "Opponents"), **paint({"This player": GREEN, "Opponents": BROWN}), "graph.show_values": True,
              "graph.y_axis.title_text": "Seconds per move", "card.description": "Shorter bars mean faster moves."}, (12, 35, 12, 7)),
            ("How has the rating changed?", "line",
             "SELECT to_date(month, 'YYYY-MM') AS \"Month\", time_class AS \"Time control\", elo AS \"Rating\" FROM player_progress "
             "WHERE player = {{player}} ORDER BY 1",
             {**chart("Month", "Rating", series="Time control"), "graph.y_axis.unpin_from_zero": True,
              **paint({"bullet": DARK, "blitz": GREEN, "rapid": BROWN, "classical": GREY})}, (0, 42, 12, 8)),
            ("Clock time left during the game, most played time control", "line",
             "SELECT move_number AS \"Move\", CASE outcome WHEN 'won' THEN 'Won' ELSE 'Lost' END AS \"Result\", clock_pct AS \"Clock left (%)\" "
             f"FROM player_clock WHERE player = {{{{player}}}} AND time_class = {FAVOURITE} AND move_number <= 60 ORDER BY 1",
             {**chart("Move", "Clock left (%)", series="Result"), **paint({"Won": GREEN, "Lost": DARK}),
              "card.description": "Share of the starting clock still left at each move, averaged over games. Up to move 60."}, (12, 42, 12, 8)),
            ("## Endings and games", "text", "## Endings and games", TEXT, (0, 50, 24, 1)),
            ("How games end", "bar",
             "SELECT CASE outcome WHEN 'won' THEN 'Won' WHEN 'drawn' THEN 'Drawn' ELSE 'Lost' END AS \"Result\", "
             "CASE ending WHEN 'checkmate' THEN 'Checkmate' WHEN 'resignation' THEN 'Resignation' WHEN 'time' THEN 'Time out' "
             "WHEN 'draw' THEN 'Draw' ELSE 'Other' END AS \"How it ended\", games AS \"Games\" "
             "FROM player_endings WHERE player = {{player}} ORDER BY 1, 2",
             {**chart("Result", "Games", series="How it ended"), "stackable.stack_type": "stacked",
              **paint({"Checkmate": GREEN, "Resignation": "#8fbfa6", "Time out": BROWN, "Draw": GREY, "Other": LIGHT})}, (0, 51, 24, 8)),
            ("## Recent games", "text", "## Recent games", TEXT, (0, 59, 24, 1)),
            ("Recent games (click a game to see it on the board)", "table",
             "SELECT game_id AS \"Game\", played_at::date AS \"Date\", CASE color WHEN 'white' THEN black ELSE white END AS \"Opponent\", "
             "color AS \"Color\", CASE score WHEN 1 THEN 'won' WHEN 0 THEN 'lost' ELSE 'drawn' END AS \"Result\", "
             "opening AS \"Played opening\", time_class AS \"Time control\" FROM player_games WHERE player = {{player}} "
             "ORDER BY played_at DESC LIMIT 1000", {}, (0, 60, 24, 10)),
            ("## Players", "text", "## Players\n\nChoose a player in the filter at the top of the page.", TEXT, (0, 70, 24, 2)),
            ("Players", "table", PLAYERS, {}, (0, 72, 24, 8)),
        ],
    },
}
