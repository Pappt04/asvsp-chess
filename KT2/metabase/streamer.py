"""Kontrolna tabla za strimera: šta je sada zanimljivo, pa pet pitanja sa turnira."""
from charts import DARK, GREEN, LIGHT, chart

PLAYER = "[[AND player = {{player}}]]"  # filter po igraču; bez izbora prikazuje sve
WATCH = "[[AND {{player}} IN (white, black)]]"  # partije u kojima igra izabrani igrač


def clock(c):  # 75 -> 1:15
    return f"({c} / 60) || ':' || lpad(({c} % 60)::text, 2, '0')"


def worth(n):  # 3 -> 3 pawns' worth, 1 -> 1 pawn's worth
    return f"abs({n}) || ' pawn' || CASE WHEN abs({n}) = 1 THEN '''s' ELSE 's''' END || ' worth'"


def tenths(*names):  # procenti sa jednom decimalom, da 10 i 7.5 stoje jedno pod drugim
    return {"column_settings": {f'["name","{n}"]': {"decimals": 1} for n in names}}


def piece(d):  # razlika u materijalu kao figura
    return f"CASE WHEN abs({d}) >= 9 THEN 'a queen' WHEN abs({d}) >= 5 THEN 'a rook' WHEN abs({d}) >= 3 THEN 'a minor piece' ELSE 'a pawn' END"


# Materijal u pešacima (beli minus crni): razlika broja figura, pa vrednost 1, 3, 5, 9
MATERIAL = """length(replace(b, 'p', '')) - length(replace(b, 'P', ''))
    + 3 * (length(replace(b, 'n', '')) - length(replace(b, 'N', '')) + length(replace(b, 'b', '')) - length(replace(b, 'B', '')))
    + 5 * (length(replace(b, 'r', '')) - length(replace(b, 'R', '')))
    + 9 * (length(replace(b, 'q', '')) - length(replace(b, 'Q', '')))"""

# Partije u toku, sa najzanimljivijima na vrhu: kratak sat, velika razlika u materijalu, visok rejting
GAMES = f"""WITH g AS (
    SELECT game_id, tournament, white, black, coalesce(white_elo, 0) AS we, coalesce(black_elo, 0) AS be, ply,
           white_clock AS wc, black_clock AS bc, split_part(time_control, '+', 1)::int AS base, split_part(fen, ' ', 1) AS b
    FROM live_board WHERE result = '*' AND ply > 1 AND white_clock IS NOT NULL AND black_clock IS NOT NULL),
  m AS (SELECT *, {MATERIAL} AS d FROM g),
  s AS (SELECT *, least(wc, bc) AS low, CASE WHEN wc <= bc THEN 'White' ELSE 'Black' END AS side,
               we + be = max(we + be) OVER () AS top,
               (CASE WHEN least(wc, bc) < 0.1 * base THEN 50 ELSE 0 END) + (CASE WHEN abs(d) >= 3 THEN 30 ELSE 0 END)
               + (we + be - 3000) / 20.0 AS score FROM m)
SELECT s.white || ' (' || s.we || ') vs ' || s.black || ' (' || s.be || ')' AS "Game",
       (s.ply + 1) / 2 AS "Move", {clock('s.wc')} AS "White clock", {clock('s.bc')} AS "Black clock",
       CASE WHEN s.d = 0 THEN 'Even' WHEN s.d > 0 THEN 'White +' || s.d ELSE 'Black +' || -s.d END AS "Material",
       CASE WHEN s.low < 0.1 * s.base THEN s.side || ' has ' || {clock('s.low')} || ' left'
            WHEN abs(s.d) >= 3 AND ((s.d > 0 AND s.wc < s.bc) OR (s.d < 0 AND s.bc < s.wc))
                 THEN (CASE WHEN s.d > 0 THEN 'White' ELSE 'Black' END) || ' is ' || {piece('s.d')} || ' up but has '
                      || {clock('abs(s.wc - s.bc)')} || ' less'
            WHEN c.loss_pct >= 50 THEN s.side || ' lost ' || round(c.loss_pct)::int || '% of similar past games'
            WHEN c.win_pct >= 50 THEN s.side || ' won ' || round(c.win_pct)::int || '% of similar past games'
            WHEN c.draw_pct >= 50 THEN 'Draws in ' || round(c.draw_pct)::int || '% of similar past games'
            WHEN s.top THEN 'Highest rated pair: ' || s.we || ' and ' || s.be
            ELSE 'Even material at move ' || ((s.ply + 1) / 2) END AS "Why watch"
FROM s LEFT JOIN live_chances c ON c.tournament = s.tournament AND c.game_id = s.game_id
       AND c.color = CASE WHEN s.wc <= s.bc THEN 'white' ELSE 'black' END
WHERE true {WATCH}
ORDER BY s.score DESC, s.game_id LIMIT 10"""

# Pitanje 1: sekunde po potezu prema vremenu na satu pre poteza, potezi posle desetog
TIME_RANGES = f"""WITH k AS (
    SELECT game_id, ply, san, CASE WHEN ply % 2 = 1 THEN white ELSE black END AS player,
           CASE WHEN ply % 2 = 1 THEN white_clock ELSE black_clock END AS now, split_part(time_control, '+', 2)::int AS inc
    FROM live_events WHERE event = 'move' AND tournament = (SELECT tournament FROM latest_run)),
  t AS (SELECT *, LAG(now, 2) OVER (PARTITION BY game_id ORDER BY ply) AS before FROM k)
SELECT CASE WHEN before > 180 THEN 'More than 3 minutes' WHEN before > 60 THEN '1 to 3 minutes'
            WHEN before > 30 THEN '30 to 60 seconds' WHEN before > 10 THEN '10 to 30 seconds' ELSE '10 seconds or less' END AS "Time left before the move",
       count(*) AS "Moves", round(avg(before - now + inc), 1) AS "Average seconds per move",
       round(100.0 * avg(CASE WHEN san LIKE '%x%' THEN 1 ELSE 0 END), 1) AS "Captures (%)",
       round(100.0 * avg(CASE WHEN san LIKE '%+' OR san LIKE '%#' THEN 1 ELSE 0 END), 1) AS "Checks (%)"
FROM t WHERE ply > 20 AND before IS NOT NULL {PLAYER} GROUP BY 1 ORDER BY max(before) DESC"""

# Pitanje 1: kome su najagresivniji potezi kada je vreme pri kraju; klizni prozori se preklapaju, svaki peti daje podelu bez ponavljanja
AGGRESSIVE = f"""SELECT player AS "Player", sum(moves) AS "Moves short of time", round(sum(capture_pct * moves) / sum(moves), 1) AS "Captures (%)",
       round(sum(check_pct * moves) / sum(moves), 1) AS "Checks (%)", round(avg(seconds_per_move), 1) AS "Seconds per move"
FROM player_time_pressure WHERE low_time AND extract(minute FROM window_start)::int % 5 = 0 {PLAYER}
GROUP BY player HAVING sum(moves) >= 10 ORDER BY (sum(capture_pct * moves) + sum(check_pct * moves)) / sum(moves) DESC LIMIT 10"""

# Pitanje 2: lovci ili skakači, udeo poteza
MINORS = f"""SELECT player AS "Player", moves AS "Moves", round(100.0 * bishop_moves / moves, 1) AS "Bishop moves (%)",
       round(100.0 * knight_moves / moves, 1) AS "Knight moves (%)", round(100.0 * bishop_pair_moves / moves, 1) AS "With bishop pair (%)"
FROM live_minor_pieces WHERE tournament = (SELECT tournament FROM latest_run) {PLAYER} ORDER BY moves DESC LIMIT 10"""

# Pitanje 3: figure po boji, u celom turniru
PIECES = f"""SELECT CASE piece WHEN 'P' THEN 'pawn' WHEN 'N' THEN 'knight' WHEN 'B' THEN 'bishop' WHEN 'R' THEN 'rook'
       WHEN 'Q' THEN 'queen' ELSE 'king' END AS "Piece", color AS "Color", sum(moves) AS "Moves"
FROM live_pieces WHERE tournament = (SELECT tournament FROM latest_run) {PLAYER} GROUP BY 1, 2 ORDER BY 3 DESC"""

# Pitanje 4: praktične šanse za partije u toku, po igraču koji je poslednji igrao
def chances(order, limit):
    return f"""SELECT c.player AS "Player", {clock('c.clock_seconds')} AS "Clock",
       CASE WHEN c.material_diff = 0 THEN 'even' ELSE (CASE WHEN c.material_diff > 0 THEN 'up ' ELSE 'down ' END || {worth('c.material_diff')}) END AS "Material",
       CASE WHEN c.win_pct >= greatest(c.draw_pct, c.loss_pct) THEN 'Usually wins, ' || round(c.win_pct)::int || '%'
            WHEN c.draw_pct >= c.loss_pct THEN 'Usually draws, ' || round(c.draw_pct)::int || '%'
            ELSE 'Usually loses, ' || round(c.loss_pct)::int || '%' END AS "Usual result",
       c.history_games AS "Past games"
FROM live_chances c JOIN live_board b USING (tournament, game_id) WHERE b.result = '*' {PLAYER} ORDER BY {order} LIMIT {limit}"""


CHANCES = chances("c.clock_seconds", 10)
BEST = chances("c.win_pct DESC", 5)

# Pitanje 5: repertoar igrača na ovom turniru, bez ECO oznaka
REPERTOIRE = f"""SELECT player AS "Player", initcap(color) AS "Color", family AS "Opening", games AS "Games", score_pct AS "Score (%)"
FROM player_repertoire WHERE true {PLAYER} ORDER BY games DESC, player LIMIT 10"""

COLORS = {"series_settings": {"white": {"color": LIGHT, "title": "White"}, "black": {"color": DARK, "title": "Black"}}}

DASHBOARDS = {
    "Streamer: live tournament": {
        "filters": {"player": "Player"},
        "board": ("", 2, 13),
        "cards": [
            ("Games being played", "scalar", "SELECT count(*) FROM live_board WHERE result = '*'", {}, (0, 0, 6, 2)),
            ("Games finished", "scalar", "SELECT count(*) FROM live_board WHERE result <> '*'", {}, (6, 0, 6, 2)),
            ("Moves played", "scalar",
             "SELECT count(*) FROM live_events WHERE event = 'move' AND tournament = (SELECT tournament FROM latest_run)",
             {}, (12, 0, 6, 2)),
            ("Players low on time", "scalar",
             "SELECT coalesce(sum((white_clock < 0.1 * b)::int + (black_clock < 0.1 * b)::int), 0) FROM "
             "(SELECT white_clock, black_clock, split_part(time_control, '+', 1)::int AS b FROM live_board WHERE result = '*') t",
             {"card.description": "Players with less than 10% of their starting clock left."}, (18, 0, 6, 2)),
            ("Games to watch now", "table", GAMES, {"card.description": "Sorted by excitement: low clocks first, then big material "
             "gaps, then high ratings. Material counts pawns: a knight or bishop is 3, a rook 5 and a queen 9.",
             **tenths()}, (0, 2, 24, 8)),
            ("Time per move by time left", "table", TIME_RANGES,
             {"card.description": "Assignment question 1. Moves after move 10. Average time for one move, by the time the player had "
              "before the move.", **tenths("Captures (%)", "Checks (%)", "Average seconds per move")}, (0, 10, 12, 5)),
            ("Best winning chances now", "table", BEST,
             {"card.description": "Assignment question 4. The five positions with the highest win chance in similar past games.",
              **tenths()}, (0, 15, 12, 5)),
            ("Most aggressive when short of time", "table", AGGRESSIVE,
             {"card.description": "Assignment question 1. Short of time means under 10% of the starting clock. Captures and checks "
              "as a share of those moves. Only players with at least 10 such moves.",
              **tenths("Captures (%)", "Checks (%)", "Seconds per move")}, (12, 10, 12, 9)),
            ("Bishop and knight moves", "table", MINORS,
             {"card.description": "Assignment question 2. Share of each player's moves made by a bishop or a knight. "
              "Bishop pair: two bishops on the board.",
              **tenths("Bishop moves (%)", "Knight moves (%)", "With bishop pair (%)")}, (0, 20, 12, 9)),
            ("Pieces moved", "row", PIECES,
             {**chart("Piece", "Moves", series="Color"), **COLORS, "graph.x_axis.title_text": " ", "graph.y_axis.title_text": " ",
              "card.description": "Assignment question 3. Moves per piece in this tournament, by colour."}, (12, 20, 12, 9)),
            ("Win, draw and loss in similar positions", "table", CHANCES,
             {"card.description": "Assignment question 4. Win, draw and loss from past games where a player had the same clock "
              "and material. Clock is the one when the player last moved.", **tenths()}, (0, 29, 24, 7)),
            ("Openings played in this tournament", "table", REPERTOIRE,
             {"card.description": "Assignment question 5. Openings in finished games, grouped by family. Score: a win counts 1, "
              "a draw 0.5, a loss 0. The table fills in as games finish.", **tenths("Score (%)")}, (0, 36, 24, 7)),
        ],
    },
}
