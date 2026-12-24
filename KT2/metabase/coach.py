"""Kontrolne table za trenera."""
from charts import BROWN, DARK, GREEN, GREY, LIGHT, RED, chart, stacked

TEXT = {"dashcard.background": False}  # tekst bez okvira
PLAYERS = "SELECT player AS \"Player\", sum(games) AS \"Games\", round((sum(avg_elo * games) / sum(games))::numeric) AS \"Average rating\" FROM player_summary GROUP BY player ORDER BY 2 DESC, 1"
# Vrsta partija koju igrač najviše igra: sat se ne može porediti između njih.
FAVOURITE = "(SELECT time_class FROM player_summary WHERE player = {{player}} GROUP BY 1 ORDER BY sum(games) DESC LIMIT 1)"


def paint(colors):
    return {"series_settings": {name: {"color": color} for name, color in colors.items()}}


def percent(alias, suffix="%"):
    return {"column_settings": {f'["name","{alias}"]': {"suffix": suffix}}}


OPENINGS = """
SELECT family AS "Opening", sum(games) AS "Games", round((sum(score_pct * games) / sum(games))::numeric, 1) AS "Score (%)",
       round((sum(expected_pct * games) / sum(games))::numeric, 1) AS "Expected (%)",
       round((sum((score_pct - expected_pct) * games) / 100)::numeric, 1) AS "Points vs expected"
FROM player_openings WHERE player = {{{{player}}}} AND color = '{color}' GROUP BY family
HAVING sum(games) >= 15 ORDER BY sum((score_pct - expected_pct) * games) ASC LIMIT 100"""

# Vreme po preostalom satu: tabela player_time_trouble (Stockfish i Maia), redovi po kontroli i opadajućem vremenu.
TIME_TROUBLE = """
SELECT time_class AS "Time control", time_left AS "Time left", moves AS "Moves checked", round(move_seconds::numeric, 1) AS "Seconds per move",
       round(best_pct)::int AS "Engine's move (%)", round(typical_pct)::int AS "Typical human move (%)",
       round(pawns_lost::numeric, 2) AS "Pawns lost per move", round(blunder_pct::numeric, 1) AS "Blunders (%)"
FROM player_time_trouble WHERE player = {{player}}
ORDER BY CASE time_class WHEN 'rapid' THEN 1 WHEN 'blitz' THEN 2 ELSE 3 END,
         CASE time_left WHEN 'More than 3 minutes' THEN 1 WHEN '1 to 3 minutes' THEN 2 WHEN '30 to 60 seconds' THEN 3
                        WHEN '10 to 30 seconds' THEN 4 ELSE 5 END"""

OPENING_DECIMALS = {"column_settings": {f'["name","{c}"]': {"decimals": 1} for c in ("Score (%)", "Expected (%)", "Points vs expected")}}

# Otvaranja koja u nekom rejting opsegu mogu da uđu u prvih šest (upit nad q02_popularity_trend, 13 otvaranja).
POPULARITY = {"Sicilian Defense": DARK, "Queen's Pawn Game": GREEN, "Caro-Kann Defense": BROWN, "English Opening": "#7a9cb8",
              "French Defense": LIGHT, "Italian Game": "#8fbfa6", "King's Pawn Game": "#9a7b5a", "Modern Defense": GREY,
              "Nimzo-Larsen Attack": "#5b9a7b", "Queen's Gambit Declined": "#7d6f9e", "Scandinavian Defense": RED,
              "Benoni Defense": "#4f6d5a", "Hungarian Opening": "#b8b06a"}

# Predlog iz player_weak_spots: bolji poznat potez, ako ga ima (bar 3 poena bolji), inače kako isti potez prolazi drugima.
BETTER = "coalesce(better_move <> san AND better_pct >= coalesce(everyone_pct, 0) + 3, false)"
SUGGESTION = f"""CASE WHEN {BETTER} THEN 'Try ' || better_move || ': players rated ' || rating_band || ' score ' || round(better_pct)::int || '% with it'
       || coalesce(', ' || round(everyone_pct)::int || '% with this move', '')
  WHEN everyone_pct IS NOT NULL THEN 'Keep it: players rated ' || rating_band || ' score ' || round(everyone_pct)::int || '% with it, so study what follows'
  ELSE 'Not enough other games to compare' END AS "Suggestion" """

# Ista podela kao rating_band u spark/jobs/common.py; prva vrednost obuhvata sve partije.
LEVELS = ["All ratings", "Under 1200", "1200-1399", "1400-1599", "1600-1799", "1800-1999", "2000-2199", "2200 and over"]
LEVEL = "1600-1799"  # početni izbor: grupa igrača Papp04

DASHBOARDS = {
    "Coach: opening history": {
        "filters": {"rating": "Rating", "opening": "Opening"},
        "board": ("?opening={{opening}}&rating={{rating}}", 0, 13),
        "cards": [
            ("Results by opening", "row",
             "SELECT family AS \"Opening\", white_pct AS \"White wins\", draw_pct AS \"Draw\", black_pct AS \"Black wins\" FROM q01_results_by_opening "
             "WHERE rating_band = {{rating}} ORDER BY white_rank LIMIT 15",
             {**chart("Opening", "White wins", "Draw", "Black wins"), "stackable.stack_type": "stacked", **paint({"White wins": LIGHT, "Draw": GREY, "Black wins": DARK}),
              "graph.y_axis.auto_range": False, "graph.y_axis.min": 0, "graph.y_axis.max": 100, "graph.y_axis.title_text": " ", "graph.x_axis.title_text": " ", "graph.y_axis.decimals": 0, "graph.x_axis.decimals": 0, "column_settings": {f'["name","{c}"]': {"decimals": 0, "suffix": "%"} for c in ("White wins", "Draw", "Black wins")},
              "card.description": "Assignment question 1. Which openings score best for White? Each bar shows how the games ended, sorted by White's win rate."},
             (0, 0, 24, 9)),
            ("Popularity by year", "line",
             "SELECT year::text AS \"Year\", family AS \"Opening\", share_pct AS \"Share (%)\" FROM q02_popularity_trend WHERE rating_band = {{rating}} AND family IN ("
             "SELECT family FROM q02_popularity_trend WHERE rating_band = {{rating}} GROUP BY family HAVING count(*) = (SELECT count(DISTINCT year) FROM q02_popularity_trend) ORDER BY max(share_pct) - min(share_pct) DESC LIMIT 6) "
             "ORDER BY year", {**chart("Year", "Share (%)", series="Opening"), "graph.y_axis.title_text": "Share of games (%)",
              **paint(POPULARITY),
              "card.description": "Assignment question 2. The six openings whose share of games changed the most. Openings that Lichess renamed are left out."},
             (0, 9, 15, 8)),
            ("Most played, latest year", "table",
             "SELECT position AS \"Rank\", family AS \"Opening\", games AS \"Games\", previous_position AS \"Rank last year\", "
             "places_gained AS \"Places gained\" FROM q03_top_openings WHERE rating_band = {{rating}} AND year = (SELECT max(year) FROM q03_top_openings) "
             "ORDER BY position", {"card.description": "Assignment question 3. The ten most played openings. Click an opening to see it on the board."}, (15, 9, 9, 8)),
            ("Game length by opening", "row",
             "SELECT family AS \"Opening\", round((sum(avg_moves * games) / sum(games))::numeric, 1) AS \"Moves\" FROM q04_game_length "
             "WHERE rating_band = {{rating}} GROUP BY family ORDER BY sum(games) DESC LIMIT 12",
             {**chart("Opening", "Moves"), **paint({"Moves": GREEN}), "graph.y_axis.title_text": " ", "graph.x_axis.title_text": " ", "card.description": "Assignment question 4. Average number of moves per game."},
             (0, 17, 12, 8)),
            ("Theory depth by opening", "row",
             "SELECT family AS \"Opening\", round((avg_theory_ply / 2)::numeric, 1) AS \"Moves in known theory\" FROM q08_theory_exit "
             "WHERE rating_band = {{rating}} ORDER BY avg_theory_ply DESC LIMIT 12",
             {**chart("Opening", "Moves in known theory"), **paint({"Moves in known theory": GREEN}),
              "graph.y_axis.title_text": " ", "graph.x_axis.title_text": " ", "card.description": "Assignment question 8. Average number of moves before the players leave the known book moves."}, (12, 17, 12, 8)),
            ("Draw rate by rating gap", "line",
             "SELECT year::text AS \"Year\", elo_gap AS \"Rating gap\", draw_pct_3y AS \"Draws (%)\" FROM q05_draws WHERE rating_band = {{rating}} ORDER BY year, split_part(replace(elo_gap, '+', '-'), '-', 1)::int",
             {**chart("Year", "Draws (%)", series="Rating gap"), **paint({"0-49": GREEN, "50-99": "#8fbfa6", "100-199": GREY, "200+": BROWN}),
              "card.description": "Assignment question 5. Share of games drawn, averaged over 3 years, by the rating gap between the players."},
             (0, 25, 12, 8)),
            ("Upsets by opening", "row",
             "SELECT family || ' (as ' || initcap(underdog_color) || ')' AS \"Opening and color\", "
             "upset_pct AS \"Win rate (%)\" FROM q09_upsets WHERE rating_band = {{rating}} ORDER BY upset_pct DESC LIMIT 12",
             {**chart("Opening and color", "Win rate (%)"), **paint({"Win rate (%)": GREEN}),
              "graph.y_axis.title_text": " ", "graph.x_axis.title_text": " ", "card.description": "Assignment question 9. Share of games won by the lower-rated player, by opening and the color they played."}, (12, 25, 12, 8)),
            ("Win rate by time left on the clock, blitz", "line",
             "SELECT CASE WHEN clock_decile = 10 THEN round(low)::int || '% or more' "
             "ELSE round(low)::int || '-' || round(high)::int || '%' END AS \"Time left on the clock (% of the start)\", "
             "material AS \"Material\", win_pct AS \"Win rate (%)\" FROM "
             "(SELECT *, min(clock_pct_from) OVER (PARTITION BY clock_decile) AS low, max(clock_pct_to) OVER (PARTITION BY clock_decile) AS high "
             "FROM q10_clock_and_material WHERE rating_band = {{rating}} AND time_class = 'blitz') t "
             "ORDER BY clock_decile, array_position(ARRAY['+3 or more', '+1 to +2', 'even', '-1 to -2', '-3 or less'], material)",
             {**chart("Time left on the clock (% of the start)", "Win rate (%)", series="Material"),
              **paint({"+3 or more": GREEN, "+1 to +2": "#8fbfa6", "even": GREY, "-1 to -2": "#dba08f", "-3 or less": RED}),
              "card.description": "Assignment question 10. Blitz games only. Each line is a material balance in pawns, +3 or more means at least a piece up."}, (0, 33, 24, 8)),
            ("Best scores by opening", "table",
             "SELECT family AS \"Opening\", " + ", ".join(
                 f"coalesce(max(player) FILTER (WHERE color = '{color}'), '-') AS \"Best player with {color.title()}\", "
                 f"coalesce(max(round(score_pct)::int || '% in ' || games || ' games') FILTER (WHERE color = '{color}'), '-') AS \"Score with {color.title()}\""
                 for color in ("white", "black")) +
             " FROM q06_best_players LEFT JOIN (SELECT DISTINCT family, family_games FROM opening_variations WHERE rating_band = {{rating}}) v USING (family) "
             "WHERE rating_band = {{rating}} AND place = 1 GROUP BY family, family_games ORDER BY family_games DESC NULLS LAST, family",
             {"card.description": "Assignment question 6. One row per opening, most played first. Players need at least 10 games in that opening and color, "
              "a dash means nobody has that many."}, (0, 41, 24, 8)),
            ("Longest winning streaks", "table",
             "SELECT player AS \"Player\", wins AS \"Wins\", avg_elo AS \"Rating\", avg_opponent_elo AS \"Opponent rating\", "
             "first_win AS \"From\", last_win AS \"To\" FROM q07_win_streaks WHERE rating_band = {{rating}} ORDER BY wins DESC LIMIT 50",
             {"card.description": "Assignment question 7. Longest runs of consecutive wins."}, (0, 49, 24, 8)),
        ],
    },
    "Coach: player analysis": {
        "filters": {"player": "Player", "show": "Show on board"},
        "board": ("?player={{player}}&show={{show}}", 2, 13),
        "cards": [
            ("Games", "scalar", "SELECT sum(games) AS \"Games\" FROM player_summary WHERE player = {{player}}",
             {"card.description": "Games in the database, all colors and time controls."}, (0, 0, 4, 2)),
            ("Score", "scalar",
             "SELECT round((sum(score_pct * games) / sum(games))::numeric) AS \"Score\" FROM player_summary WHERE player = {{player}}",
             {"card.description": "Points per game as a percent. A win is 1, a draw is half, a loss is 0.", **percent("Score")}, (4, 0, 5, 2)),
            ("Expected score", "scalar",
             "SELECT round((sum(expected_pct * games) / sum(games))::numeric) AS \"Expected\" FROM player_summary WHERE player = {{player}}",
             {"card.description": "The score the two ratings predict. About 50% between equal players. Below this, the player loses more than the rating suggests.",
              **percent("Expected")}, (9, 0, 5, 2)),
            ("Rating", "scalar",
             f"SELECT elo AS \"Rating\" FROM player_progress WHERE player = {{{{player}}}} AND time_class = {FAVOURITE} ORDER BY month DESC LIMIT 1",
             {"card.description": "Latest rating in the most played time control."}, (14, 0, 5, 2)),
            ("Seconds per move", "scalar",
             f"SELECT round((sum(move_seconds * games) / sum(games))::numeric, 1) AS \"Seconds\" FROM player_summary "
             f"WHERE player = {{{{player}}}} AND time_class = {FAVOURITE}",
             {"card.description": "Average time the player spends on one move, in the most played time control.", **percent("Seconds", " s")}, (19, 0, 5, 2)),
            ("Moves that lose the most points", "table",
             "SELECT family AS \"Opening\", line AS \"Position\", move AS \"Move played\", games AS \"Games\", "
             "wins || '-' || draws || '-' || losses AS \"Won-drawn-lost\", "
             "round(score_pct)::int || '% vs ' || round(expected_pct)::int || '% expected' AS \"Score vs expected\", "
             + SUGGESTION + " FROM player_weak_spots WHERE player = {{player}} AND games >= 10 " + f"ORDER BY {BETTER} DESC, points_lost DESC LIMIT 12",
             {"card.description": "Moves the player repeats in the same position and that score below expected. Only positions with at least 10 games. "
              "Rows with a better common move come first, then the rest, each group by points lost. Click a position to see it on the board."},
             (0, 2, 24, 9)),
            ("Play by time left on the clock", "table", TIME_TROUBLE,
             {"card.description": "A sample of moves after move 10, from positions where neither side is more than three pawns ahead. Engine's move: how often the player found the best move of Stockfish, a chess engine. "
              "Typical human move: how often the player chose the move Maia, a model of human play, expects at that rating. Pawns lost: how much worse the move was than the best one. "
              "Blunder: a move that loses two pawns or more.", "column_settings": {'["name","Blunders (%)"]': {"decimals": 1}}}, (0, 11, 24, 11)),
            ("Openings as White", "table", OPENINGS.format(color="white"),
             {"card.description": "Sorted by points lost against expected. A point is a win, or half a point for a draw. Only openings with at least 15 games.",
              **OPENING_DECIMALS},
             (0, 22, 12, 10)),
            ("Openings as Black", "table", OPENINGS.format(color="black"),
             {"card.description": "Sorted by points lost against expected. A point is a win, or half a point for a draw. Only openings with at least 15 games.",
              **OPENING_DECIMALS},
             (12, 22, 12, 10)),
            ("Results by time control and color", "table",
             "SELECT time_class AS \"Time control\", initcap(color) AS \"Color\", games AS \"Games\", "
             "round(games * win_pct / 100)::int || '-' || round(games * draw_pct / 100)::int || '-' || round(games * loss_pct / 100)::int AS \"Won-drawn-lost\", "
             "round(score_pct)::int AS \"Score (%)\", round(expected_pct)::int AS \"Expected (%)\" "
             "FROM player_summary WHERE player = {{player}} ORDER BY games DESC",
             {"card.description": "Won-drawn-lost is the number of games. Score and expected are percents."}, (0, 32, 12, 7)),
            ("Seconds per move: player and opponents", "bar",
             "SELECT time_class AS \"Time control\", round((sum(move_seconds * games) / sum(games))::numeric, 1) AS \"This player\", "
             "round((sum(opponent_move_seconds * games) / sum(games))::numeric, 1) AS \"Opponents\" FROM player_summary "
             "WHERE player = {{player}} AND time_class IN ('bullet', 'blitz', 'rapid') GROUP BY time_class "
             "ORDER BY CASE time_class WHEN 'bullet' THEN 1 WHEN 'blitz' THEN 2 ELSE 3 END",
             {**chart("Time control", "This player", "Opponents"), **paint({"This player": GREEN, "Opponents": BROWN}), "graph.show_values": True,
              "graph.y_axis.title_text": "Seconds per move", "card.description": "Shorter bars mean faster moves."}, (12, 32, 12, 7)),
            ("Rating by month", "line",
             "SELECT to_date(month, 'YYYY-MM') AS \"Month\", time_class AS \"Time control\", elo AS \"Rating\" FROM player_progress "
             "WHERE player = {{player}} ORDER BY 1",
             {**chart("Month", "Rating", series="Time control"), "graph.y_axis.unpin_from_zero": True,
              **paint({"bullet": DARK, "blitz": GREEN, "rapid": BROWN, "classical": GREY})}, (0, 39, 12, 8)),
            ("Clock time left during the game", "line",
             "SELECT move_number AS \"Move\", CASE outcome WHEN 'won' THEN 'Won' ELSE 'Lost' END AS \"Result\", clock_pct AS \"Clock left (%)\" "
             f"FROM player_clock WHERE player = {{{{player}}}} AND time_class = {FAVOURITE} AND move_number <= 60 ORDER BY 1",
             {**chart("Move", "Clock left (%)", series="Result"), **paint({"Won": GREEN, "Lost": DARK}),
              "card.description": "Most played time control. Share of the starting clock still left at each move, averaged over games. Up to move 60."}, (12, 39, 12, 8)),
            ("How games end", "bar",
             "SELECT CASE outcome WHEN 'won' THEN 'Won' WHEN 'drawn' THEN 'Drawn' ELSE 'Lost' END AS \"Result\", "
             "CASE ending WHEN 'checkmate' THEN 'Checkmate' WHEN 'resignation' THEN 'Resignation' WHEN 'time' THEN 'Time out' "
             "WHEN 'draw' THEN 'Draw' ELSE 'Other' END AS \"How it ended\", games AS \"Games\" "
             "FROM player_endings WHERE player = {{player}} ORDER BY 1, 2",
             {**chart("Result", "Games", series="How it ended"), "stackable.stack_type": "stacked",
              **paint({"Checkmate": GREEN, "Resignation": "#8fbfa6", "Time out": BROWN, "Draw": GREY, "Other": LIGHT})}, (0, 47, 24, 7)),
            ("Recent games", "table",
             "SELECT game_id AS \"Game\", played_at::date AS \"Date\", CASE color WHEN 'white' THEN black ELSE white END AS \"Opponent\", "
             "color AS \"Color\", CASE score WHEN 1 THEN 'won' WHEN 0 THEN 'lost' ELSE 'drawn' END AS \"Result\", "
             "opening AS \"Played opening\", time_class AS \"Time control\" FROM player_games WHERE player = {{player}} "
             "ORDER BY played_at DESC LIMIT 1000", {"card.description": "Click a game to see it on the board."}, (0, 54, 24, 10)),
            ("Players", "table", PLAYERS, {}, (0, 64, 24, 8)),
        ],
    },
}
