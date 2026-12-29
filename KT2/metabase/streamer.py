"""Dashboard for the streamer: what to say now and which game to show, then the five questions from the tournament."""
from charts import BROWN, DARK, GREEN, GREY, LIGHT, NO_TITLES, PAGE, PERCENT, WRAP, about, chart, columns, paint

RUN = "tournament = (SELECT tournament FROM latest_run)"
PLAYER = "[[AND player = {{player}}]]"  # filter by player; without a choice it shows everything


def clock(c):  # 75 -> 1:15
    return f"({c} / 60) || ':' || lpad(({c} % 60)::text, 2, '0')"


# Lines for the broadcast: first the running games (at most two of a kind), then facts about the tournament. Only the facts remain after it ends.
LINES = f"""
WITH w AS (SELECT * FROM games_to_watch WHERE true [[AND {{{{player}}}} IN (white, black)]]),
  finished AS (SELECT * FROM live_board WHERE result <> '*'),
  sides AS (SELECT white AS player, CASE result WHEN '1-0' THEN 1 WHEN '0-1' THEN 0 ELSE 0.5 END AS score FROM finished
            UNION ALL SELECT black, CASE result WHEN '0-1' THEN 1 WHEN '1-0' THEN 0 ELSE 0.5 END FROM finished),
  leader AS (SELECT player, sum(score) AS points, count(*) AS games FROM sides GROUP BY player ORDER BY 2 DESC, 3 LIMIT 1),
  upset AS (SELECT *, abs(white_elo - black_elo) AS gap FROM finished
            WHERE (result = '1-0' AND white_elo < black_elo) OR (result = '0-1' AND black_elo < white_elo) ORDER BY gap DESC LIMIT 1),
  opening AS (SELECT family, count(*) AS games, avg(CASE result WHEN '1-0' THEN 1 WHEN '0-1' THEN 0 ELSE 0.5 END) AS score
              FROM live_repertoire WHERE {RUN} GROUP BY family ORDER BY 2 DESC LIMIT 1),
  pressure AS (SELECT sum(checks) FILTER (WHERE low_time) / nullif(sum(moves) FILTER (WHERE low_time), 0) AS short,
                      sum(checks) FILTER (WHERE NOT low_time) / nullif(sum(moves) FILTER (WHERE NOT low_time), 0) AS normal, sum(moves) FILTER (WHERE low_time) AS short_moves
               FROM live_time_pressure WHERE {RUN}),
  low AS (SELECT *, CASE WHEN low_player = white THEN black ELSE white END AS other, CASE WHEN low_player = white THEN material ELSE -material END AS own FROM w),
  state AS (SELECT *, CASE WHEN own = 0 THEN 'level on material' ELSE abs(own) || CASE WHEN abs(own) = 1 THEN ' pawn ' ELSE ' pawns ' END
                || CASE WHEN own > 0 THEN 'ahead' ELSE 'behind' END END AS state FROM low),
  thinks AS (SELECT *, lag(CASE WHEN ply % 2 = 1 THEN white_clock ELSE black_clock END, 2) OVER (PARTITION BY game_id ORDER BY ply)
                 + split_part(time_control, '+', 2)::int - CASE WHEN ply % 2 = 1 THEN white_clock ELSE black_clock END AS spent
             FROM live_events WHERE {RUN} AND event = 'move' AND game_id IN (SELECT game_id FROM w)),
  lines(kind, rank, topic, line) AS (
    SELECT 1, row_number() OVER (ORDER BY low), 'Clock', low_player || ' has ' || {clock('low')} || ' left against ' || other || ' and is '
        || state || '.'
    FROM state WHERE low < 60
    UNION ALL
    SELECT 2, row_number() OVER (ORDER BY abs(white_elo - black_elo) DESC), 'Upset brewing', leader || ' (' || least(white_elo, black_elo) || ') is ' || lead || ' up against '
        || CASE WHEN leader = white THEN black ELSE white END || ' (' || greatest(white_elo, black_elo) || ').'
    FROM w WHERE lead IS NOT NULL AND abs(white_elo - black_elo) >= 100 AND (material > 0) = (white_elo < black_elo)
    UNION ALL
    SELECT 3, row_number() OVER (ORDER BY win_pct DESC), 'History', low_player || ' is ' || state || ' against ' || other || ' with ' || {clock('low')} || ' left. Players in that spot won '
        || round(win_pct)::int || '% of ' || to_char(history_games, 'FM999,999,999') || ' past games.' FROM state WHERE win_pct >= 60
    UNION ALL
    SELECT 3, row_number() OVER (ORDER BY abs(white_elo - black_elo) DESC), 'Underdog', CASE WHEN white_elo < black_elo THEN white ELSE black END || ' (' || least(white_elo, black_elo)
        || ') is holding ' || CASE WHEN white_elo < black_elo THEN black ELSE white END || ' (' || greatest(white_elo, black_elo) || ') after move ' || move || ', material is even.'
    FROM w WHERE material = 0 AND move >= 10 AND abs(white_elo - black_elo) >= 150
    UNION ALL
    SELECT 3, row_number() OVER (ORDER BY spent DESC), 'Long think', CASE WHEN ply % 2 = 1 THEN white ELSE black END || ' spent ' || {clock('spent')} || ' on '
        || (ply + 1) / 2 || CASE WHEN ply % 2 = 1 THEN '. ' ELSE '... ' END || san || ' against ' || CASE WHEN ply % 2 = 1 THEN black ELSE white END || '.' FROM thinks WHERE spent >= 45 AND event_time > now() - interval '3 minutes'
    UNION ALL
    SELECT 3, row_number() OVER (ORDER BY event_time DESC), 'Berserk', CASE WHEN white_clock < black_clock THEN white ELSE black END || ' gave up half the clock against '
        || CASE WHEN white_clock < black_clock THEN black ELSE white END || ' to play for an extra point.'
    FROM live_events WHERE {RUN} AND event = 'start' AND white_clock <> black_clock AND game_id IN (SELECT game_id FROM w)
    UNION ALL
    SELECT 4, row_number() OVER (ORDER BY white_elo + black_elo DESC), 'On the board', white || ' (' || white_elo || ') against ' || black || ' (' || black_elo || '), move ' || move || ', '
        || CASE WHEN material = 0 THEN 'material is even.' ELSE leader || ' is ' || coalesce(lead, abs(material) || CASE WHEN abs(material) = 1 THEN ' pawn' ELSE ' pawns' END) || ' up.' END FROM w
    UNION ALL
    SELECT 5, 1, 'Leader', player || CASE WHEN EXISTS (SELECT FROM live_board WHERE result = '*') THEN ' leads' ELSE ' finished first' END || ' with ' || trim_scale(points) || ' points from ' || games || ' games.' FROM leader WHERE games >= 3
    UNION ALL
    SELECT 6, 1, 'Biggest upset', CASE result WHEN '1-0' THEN white ELSE black END || ' (' || least(white_elo, black_elo) || ') beat '
        || CASE result WHEN '1-0' THEN black ELSE white END || ' (' || greatest(white_elo, black_elo) || '), rated ' || gap || ' points higher.' FROM upset
    UNION ALL
    SELECT 7, 1, 'Openings', family || ' is the most played opening: ' || games || ' games, White scores ' || round(100 * score)::int || '%.' FROM opening WHERE games >= 10
    UNION ALL
    SELECT 8, 1, 'Pressure', 'Short of time, players give check on ' || round(100 * short)::int || '% of moves, otherwise on ' || round(100 * normal)::int || '%.' FROM pressure WHERE short_moves >= 100
    UNION ALL
    SELECT 9, 1, 'Results', 'White won ' || round(100.0 * count(*) FILTER (WHERE result = '1-0') / count(*))::int || '% of ' || count(*) || ' finished games, Black '
        || round(100.0 * count(*) FILTER (WHERE result = '0-1') / count(*))::int || '%.' FROM finished HAVING count(*) >= 20
    UNION ALL
    SELECT 10, 1, 'Waiting', 'The tournament has not started. Games appear here with the first moves.' WHERE NOT EXISTS (SELECT FROM live_events))
SELECT topic AS "Topic", line AS "Say this" FROM lines WHERE rank <= CASE WHEN kind <= 2 THEN 2 ELSE 1 END ORDER BY kind, topic, rank"""

LINES_LOOK = {**columns(**{"Say this": WRAP}), "table.column_widths": [110, 300],
              **about("Ready sentences. Games in progress come first, then facts about the tournament. Choose a player at the top to hear only about their game.")}

# Question 4: chances of the player with less time in the running games; after the tournament, wins against the smallest chances
CHANCES = f"""
SELECT c.player AS "Player", CASE c.color WHEN 'white' THEN b.black ELSE b.white END AS "Opponent", {clock('c.clock_seconds')} AS "Clock",
       CASE WHEN c.material_diff = 0 THEN 'even' ELSE to_char(c.material_diff, 'FMSG99') END AS "Material",
       c.win_pct AS "Won", c.draw_pct AS "Drew", c.loss_pct AS "Lost", c.history_games AS "Past games",
       CASE WHEN b.result = '*' THEN 'playing' WHEN b.result = '1/2-1/2' THEN 'drew' WHEN (b.result = '1-0') = (c.color = 'white') THEN 'won' ELSE 'lost' END AS "This game"
FROM live_chances c JOIN live_board b USING (tournament, game_id)
WHERE (b.result = '*' OR c.clock_seconds > 0) {PLAYER}
ORDER BY b.result <> '*', CASE WHEN b.result = '*' THEN c.clock_seconds WHEN (b.result = '1-0') = (c.color = 'white') AND b.result <> '1/2-1/2' THEN c.win_pct ELSE 1000 END, c.game_id LIMIT 12"""

# Question 1: what changes as time runs out; moves after the tenth, clock before the move
TIME_RANGES = f"""
WITH k AS (
    SELECT game_id, ply, san, CASE WHEN ply % 2 = 1 THEN white ELSE black END AS player,
           CASE WHEN ply % 2 = 1 THEN white_clock ELSE black_clock END AS now, split_part(time_control, '+', 2)::int AS inc
    FROM live_events WHERE event = 'move' AND {RUN}),
  t AS (SELECT *, LAG(now, 2) OVER (PARTITION BY game_id ORDER BY ply) AS before FROM k)
SELECT CASE WHEN before > 180 THEN 'More than 3 minutes' WHEN before > 60 THEN '1 to 3 minutes'
            WHEN before > 30 THEN '30 to 60 seconds' WHEN before > 10 THEN '10 to 30 seconds' ELSE '10 seconds or less' END AS "Time left",
       round(100.0 * avg((san LIKE '%x%')::int), 1) AS "Captures (%)", round(100.0 * avg((san LIKE '%+' OR san LIKE '%#')::int), 1) AS "Checks (%)",
       round(avg(before - now + inc), 1) AS "Seconds per move"
FROM t WHERE ply > 20 AND before IS NOT NULL {PLAYER} GROUP BY 1 HAVING count(*) >= 30 ORDER BY max(before) DESC"""

# Question 1: who attacks most then; the sliding windows overlap, and every fifth one gives a split without repetition
AGGRESSIVE = f"""
SELECT player AS "Player", sum(moves) AS "Moves short of time", round(sum(capture_pct * moves) / sum(moves), 1) AS "Captures", round(sum(check_pct * moves) / sum(moves), 1) AS "Checks"
FROM player_time_pressure WHERE low_time AND extract(minute FROM window_start)::int % 5 = 0 {PLAYER}
GROUP BY player HAVING sum(moves) >= 20 ORDER BY (sum(capture_pct * moves) + sum(check_pct * moves)) / sum(moves) DESC LIMIT 12"""

# Question 2: bishops or knights; the players with the most moves
MINORS = f"""
SELECT player AS "Player", round(100.0 * bishop_moves / moves, 1) AS "Bishop moves", round(100.0 * knight_moves / moves, 1) AS "Knight moves"
FROM live_minor_pieces WHERE {RUN} AND moves >= 40 {PLAYER} ORDER BY moves DESC LIMIT 12"""

BISHOP_PAIR = f"""
SELECT player AS "Player", moves AS "Moves", round(100.0 * bishop_pair_moves / moves, 1) AS "Moves with both bishops"
FROM live_minor_pieces WHERE {RUN} AND moves >= 100 {PLAYER} ORDER BY 3 DESC LIMIT 12"""

# Question 3: pieces by colour, per game, so that the numbers can be said out loud
PIECES = f"""
SELECT CASE piece WHEN 'P' THEN 'Pawn' WHEN 'N' THEN 'Knight' WHEN 'B' THEN 'Bishop' WHEN 'R' THEN 'Rook' WHEN 'Q' THEN 'Queen' ELSE 'King' END AS "Piece",
       round(100.0 * sum(moves) FILTER (WHERE color = 'white') / nullif(sum(sum(moves) FILTER (WHERE color = 'white')) OVER (), 0), 1) AS "White",
       round(100.0 * sum(moves) FILTER (WHERE color = 'black') / nullif(sum(sum(moves) FILTER (WHERE color = 'black')) OVER (), 0), 1) AS "Black"
FROM live_pieces WHERE {RUN} {PLAYER} GROUP BY piece ORDER BY sum(moves) DESC"""

# Question 5: the repertoire in this tournament, without ECO codes
REPERTOIRE = f"""
SELECT player AS "Player", initcap(color) AS "Color", family AS "Opening", games AS "Games", score_pct AS "Score"
FROM player_repertoire WHERE true {PLAYER} ORDER BY games DESC, score_pct DESC, player LIMIT 50"""

STANDINGS = """
WITH s AS (SELECT white AS player, white_elo AS elo, CASE result WHEN '1-0' THEN 1 WHEN '0-1' THEN 0 ELSE 0.5 END AS score FROM live_board WHERE result <> '*'
           UNION ALL SELECT black, black_elo, CASE result WHEN '0-1' THEN 1 WHEN '1-0' THEN 0 ELSE 0.5 END FROM live_board WHERE result <> '*')
SELECT rank() OVER (ORDER BY sum(score) DESC) AS "Place", player AS "Player", max(elo) AS "Rating", sum(score) AS "Points", count(*) AS "Games",
       count(*) FILTER (WHERE score = 1) AS "Won", count(*) FILTER (WHERE score = 0.5) AS "Drawn", count(*) FILTER (WHERE score = 0) AS "Lost"
FROM s GROUP BY player ORDER BY sum(score) DESC, count(*), player LIMIT 100"""

OPENINGS = f"""
SELECT family AS "Opening", count(*) FILTER (WHERE result = '1-0') AS "White wins", count(*) FILTER (WHERE result = '1/2-1/2') AS "Draw", count(*) FILTER (WHERE result = '0-1') AS "Black wins"
FROM live_repertoire WHERE {RUN} GROUP BY family ORDER BY count(*) DESC LIMIT 12"""

SHARES = {"Captures (%)": BROWN, "Checks (%)": GREEN}

DASHBOARDS = {
    "Streamer: live tournament": {
        "filters": {"player": "Player"},
        "tabs": {
            "Live": [
                ("Board", "page", "?view=live&player={{player}}", {}, PAGE),
                ("Games on now", "scalar", "SELECT count(*) FROM live_board WHERE result = '*'", {}, (16, 0, 4, 2)),
                ("Players under 30 seconds", "scalar",
                 "SELECT coalesce(sum((white_clock < 30)::int + (black_clock < 30)::int), 0) FROM live_board WHERE result = '*'", {}, (20, 0, 4, 2)),
                ("Say this now", "table", LINES,
                 LINES_LOOK, (16, 2, 8, 8)),
                ("How games like these ended", "table", CHANCES,
                 {**columns(Won=PERCENT, Drew=PERCENT, Lost=PERCENT),
                  **about("Past games where a player had the same share of the clock and the same material. Material counts pawns: a knight or bishop is 3, a rook 5, a queen 9. "
                          "Clock is the one after the player's last move. After the tournament: wins against the odds.", 4)}, (0, 10, 24, 7)),
            ],
            "Players": [
                ("Openings played here", "table", REPERTOIRE,
                 {**columns(Score=PERCENT), **about("Finished games of this tournament. A win counts 100%, a draw 50%.", 5)}, (0, 0, 12, 10)),
                ("Bishops or knights", "row", MINORS,
                 {**chart("Player", "Bishop moves", "Knight moves"), **paint({"Bishop moves": GREEN, "Knight moves": BROWN}), **NO_TITLES, "graph.show_values": True,
                  **columns(**{"Bishop moves": PERCENT, "Knight moves": PERCENT}), **about("Share of the player's moves made by each piece. The 12 players with the most moves.", 2)}, (12, 0, 12, 10)),
                ("Who attacks when short of time", "row", AGGRESSIVE,
                 {**chart("Player", "Captures", "Checks"), **paint({"Captures": BROWN, "Checks": GREEN}), **NO_TITLES, "graph.show_values": True,
                  **columns(Captures=PERCENT, Checks=PERCENT),
                  **about("Share of moves that capture or give check with under 10% of the starting clock left. A move can be both. Players with at least 20 such moves.", 1)}, (0, 10, 12, 10)),
                ("Who keeps both bishops", "table", BISHOP_PAIR,
                 {**columns(**{"Moves with both bishops": PERCENT}), **about("Share of the player's moves made while they still had two bishops. At least 100 moves.", 2)}, (12, 10, 12, 10)),
            ],
            "Tournament so far": [
                ("Games finished", "scalar", "SELECT count(*) FROM live_board WHERE result <> '*'", {}, (0, 0, 8, 2)),
                ("Moves played", "scalar", f"SELECT count(*) FROM live_events WHERE event = 'move' AND {RUN}", {}, (8, 0, 8, 2)),
                ("Players", "scalar", "SELECT count(DISTINCT p) FROM live_board, unnest(ARRAY[white, black]) p", {}, (16, 0, 8, 2)),
                ("Standings", "table", STANDINGS,
                 {**columns(Points={"decimals": 1}), **about("One point for a win and half for a draw. The arena on Lichess counts differently: it adds points for winning streaks and for berserk wins.")}, (0, 2, 12, 11)),
                ("Openings and results", "row", OPENINGS,
                 {**chart("Opening", "White wins", "Draw", "Black wins"), "stackable.stack_type": "stacked", **paint({"White wins": LIGHT, "Draw": GREY, "Black wins": DARK}), **NO_TITLES,
                  "graph.show_values": True, **about("Finished games by opening.", 5)}, (12, 2, 12, 11)),
                ("What changes as time runs out", "line", TIME_RANGES,
                 {**chart("Time left", "Captures (%)", "Checks (%)"), **paint(SHARES), "graph.x_axis.title_text": " ", "graph.y_axis.title_text": "Share of moves (%)", "graph.show_values": True,
                  **about("Moves after move 10, by the time the player had before the move. A time range needs at least 30 moves.", 1)}, (0, 13, 12, 9)),
                ("Which pieces move", "row", PIECES,
                 {**chart("Piece", "White", "Black"), **paint({"White": LIGHT, "Black": DARK}), **NO_TITLES, "graph.show_values": True, **columns(White=PERCENT, Black=PERCENT),
                  **about("Share of all moves made by each piece, by color.", 3)}, (12, 13, 12, 9)),
            ],
        },
    },
}
