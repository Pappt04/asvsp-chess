"""Kontrolna tabla za strimera: šta je sada zanimljivo, pa pet pitanja sa turnira."""
from charts import chart

PLAYER = "[[AND player = {{player}}]]"  # filter po igraču; bez izbora prikazuje sve
WATCH = "[[AND {{player}} IN (white, black)]]"  # partije u kojima igra izabrani igrač


def clock(c):  # 75 -> 1:15
    return f"({c} / 60) || ':' || lpad(({c} % 60)::text, 2, '0')"


def worth(n):  # 3 -> 3 pawns' worth, 1 -> 1 pawn's worth
    return f"abs({n}) || ' pawn' || CASE WHEN abs({n}) = 1 THEN '''s' ELSE 's''' END || ' worth'"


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
               we + be = max(we + be) OVER () AS top FROM m)
SELECT s.white || ' (' || s.we || ') vs ' || s.black || ' (' || s.be || ')' AS "Game",
       'move ' || ((s.ply + 1) / 2) AS "Move",
       {clock('s.low')} || ' (' || s.side || ')' AS "Lowest clock",
       CASE WHEN s.d = 0 THEN 'even' ELSE (CASE WHEN s.d > 0 THEN 'White up ' ELSE 'Black up ' END || {worth('s.d')}) END AS "Material",
       CASE WHEN s.low < 0.1 * s.base THEN 'Time trouble for ' || s.side
            WHEN abs(s.d) >= 3 AND ((s.d > 0 AND s.bc > s.wc) OR (s.d < 0 AND s.wc > s.bc)) THEN 'Behind on material but more time left'
            WHEN c.loss_pct >= 60 THEN 'Similar past positions: ' || s.side || ' mostly lost'
            WHEN c.win_pct >= 60 THEN 'Similar past positions: ' || s.side || ' mostly won'
            WHEN c.draw_pct >= 50 THEN 'Similar past positions: mostly drawn'
            WHEN s.top THEN 'Highest rated game'
            WHEN abs(s.d) >= 3 THEN CASE WHEN s.d > 0 THEN 'White' ELSE 'Black' END || ' is clearly ahead'
            ELSE 'Strong players, close game' END AS "Why watch"
FROM s LEFT JOIN live_chances c ON c.tournament = s.tournament AND c.game_id = s.game_id
       AND c.color = CASE WHEN s.wc <= s.bc THEN 'white' ELSE 'black' END
WHERE true {WATCH}
ORDER BY s.low < 0.1 * s.base DESC, abs(s.d) >= 3 DESC, s.we + s.be DESC, s.game_id LIMIT 10"""

# Pitanje 1: koliko brzo se igra kada je vreme pri kraju, prosek za sve poteze
RUSH = f"""SELECT CASE WHEN low_time THEN 'Short of time' ELSE 'Normal' END AS "Clock",
       round(avg(seconds_per_move), 1) AS "Seconds per move"
FROM player_time_pressure WHERE seconds_per_move IS NOT NULL {PLAYER} GROUP BY 1 ORDER BY 1"""

# Pitanje 1: kome su najagresivniji potezi kada nema vremena; klizni prozori se preklapaju, svaki peti daje podelu bez ponavljanja
AGGRESSIVE = f"""SELECT player AS "Player", sum(moves) AS "Moves short of time", round(sum(capture_pct * moves) / sum(moves), 1) AS "Captures (%)",
       round(sum(check_pct * moves) / sum(moves), 1) AS "Checks (%)", round(avg(seconds_per_move), 1) AS "Seconds per move"
FROM player_time_pressure WHERE low_time AND extract(minute FROM window_start)::int % 5 = 0 {PLAYER}
GROUP BY player HAVING sum(moves) >= 10 ORDER BY (sum(capture_pct * moves) + sum(check_pct * moves)) / sum(moves) DESC LIMIT 10"""

# Pitanje 2: lovci ili skakači, udeo poteza
MINORS = f"""SELECT player AS "Player", moves AS "Moves", round(100.0 * bishop_moves / moves) AS "Bishop moves (%)",
       round(100.0 * knight_moves / moves) AS "Knight moves (%)", round(100.0 * bishop_pair_moves / moves) AS "With bishop pair (%)"
FROM live_minor_pieces WHERE tournament = (SELECT tournament FROM latest_run) {PLAYER} ORDER BY moves DESC LIMIT 10"""

# Pitanje 3: figure po boji, u celom turniru
PIECES = f"""SELECT CASE piece WHEN 'P' THEN 'pawn' WHEN 'N' THEN 'knight' WHEN 'B' THEN 'bishop' WHEN 'R' THEN 'rook'
       WHEN 'Q' THEN 'queen' ELSE 'king' END AS "Piece", color AS "Color", sum(moves) AS "Moves"
FROM live_pieces WHERE tournament = (SELECT tournament FROM latest_run) {PLAYER} GROUP BY 1, 2 ORDER BY 3 DESC"""

# Pitanje 4: praktične šanse za partije u toku, po igraču koji je poslednji igrao
CHANCES = f"""SELECT c.player AS "Player", {clock('c.clock_seconds')} AS "Clock",
       CASE WHEN c.material_diff = 0 THEN 'even' ELSE (CASE WHEN c.material_diff > 0 THEN 'up ' ELSE 'down ' END || {worth('c.material_diff')}) END AS "Material",
       'wins ' || round(c.win_pct)::int || '%, draws ' || round(c.draw_pct)::int || '%, loses ' || round(c.loss_pct)::int || '%' AS "How it usually ends",
       c.history_games AS "Past games"
FROM live_chances c JOIN live_board b USING (tournament, game_id) WHERE b.result = '*' {PLAYER} ORDER BY c.clock_seconds LIMIT 10"""

# Pitanje 5: repertoar igrača na ovom turniru, bez ECO oznaka
REPERTOIRE = f"""SELECT player AS "Player", initcap(color) AS "Color", family AS "Opening", games AS "Games", score_pct AS "Score (%)"
FROM player_repertoire WHERE true {PLAYER} ORDER BY games DESC, player LIMIT 10"""

COLORS = {"series_settings": {"white": {"color": "#d9c7a3", "title": "White"}, "black": {"color": "#5f6b7a", "title": "Black"}}}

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
            # ispod table ide tekst, a zatim spisak partija
            ("Heading: games", "text", "## Games to watch now", {"dashcard.background": False}, (0, 2, 24, 1)),
            ("Low clocks first, then material gaps, then ratings", "table", GAMES, {"card.description": "Sorted by excitement: low clocks first, then big material "
             "gaps, then high ratings. Material: pawn 1, knight and bishop 3, rook 5, queen 9."},
             (0, 3, 24, 8)),
            ("Heading: time pressure", "text", "## Time pressure\n\nShort of time means under 10% of the starting clock, for example under 60 seconds in a 10 minute game.",
             {"dashcard.background": False}, (0, 11, 24, 2)),
            ("Do players rush when short of time? (question 1)", "bar", RUSH,
             {**chart("Clock", "Seconds per move"), "graph.show_values": True,
              "series_settings": {"Seconds per move": {"color": "#2f6f4f"}},
              "card.description": "Average time for one move, normal and short of time."}, (0, 13, 12, 8)),
            ("Most aggressive when short of time (question 1)", "table", AGGRESSIVE,
             {"card.description": "Captures and checks as a share of the moves played short of time. Only players with at least 10 such moves."},
             (12, 13, 12, 8)),
            ("Heading: pieces", "text", "## Pieces", {"dashcard.background": False}, (0, 21, 24, 1)),
            ("Do players prefer bishops or knights? (question 2)", "table", MINORS,
             {"card.description": "Share of each player's moves made by a bishop or a knight. Bishop pair: two bishops on the board."},
             (0, 22, 12, 8)),
            ("Which pieces do players move most? (question 3)", "bar", PIECES,
             {**chart("Piece", "Moves", series="Color"), "graph.show_values": True, **COLORS,
              "card.description": "Moves per piece in this tournament, by colour."}, (12, 22, 12, 8)),
            ("Heading: practical chances", "text", "## Practical chances", {"dashcard.background": False}, (0, 30, 24, 1)),
            ("How often do positions like this one win? (question 4)", "table", CHANCES,
             {"card.description": "Win, draw and loss from past games where a player had the same clock and material. "
              "Clock is the one when the player last moved."}, (0, 31, 24, 8)),
            ("Heading: openings", "text", "## Openings", {"dashcard.background": False}, (0, 39, 24, 1)),
            ("Which openings do players in this tournament choose? (question 5)", "table", REPERTOIRE,
             {"card.description": "Openings in finished games, grouped by family. Score: a win counts 1, a draw 0.5, a loss 0. "
              "The table fills in as games finish."}, (0, 40, 24, 8)),
        ],
    },
}
