"""Kontrolna tabla za strimera."""
from charts import chart

PLAYER = "[[AND player = {{player}}]]"  # filter po igraču na tabli; bez izbora prikazuje sve

DASHBOARDS = {
    "Streamer: live tournament": {
        "filters": {"player": "Player"},
        "board": ("", 3, 13),
        "cards": [
            ("Games in progress", "scalar", "SELECT count(*) FROM live_board WHERE result = '*'", {}, (0, 0, 6, 3)),
            ("Finished games", "scalar", "SELECT count(*) FROM live_board WHERE result <> '*'", {}, (6, 0, 6, 3)),
            ("Moves played", "scalar",
             "SELECT count(*) FROM live_events WHERE event = 'move' AND tournament = (SELECT tournament FROM latest_run)",
             {}, (12, 0, 6, 3)),
            ("Boards in time trouble", "scalar",
             "SELECT count(*) FROM live_board WHERE result = '*' "
             "AND least(white_clock, black_clock) < 0.1 * split_part(time_control, '+', 1)::int", {}, (18, 0, 6, 3)),
            ("4. Practical chances in games in progress", "table",
             "SELECT player AS \"Player\", color AS \"Color\", c.ply AS \"Half-move\", clock_seconds AS \"Clock (s)\", material_diff AS \"Material\", "
             "round(win_pct::numeric, 1) AS \"Win (%)\", round(draw_pct::numeric, 1) AS \"Draw (%)\", round(loss_pct::numeric, 1) AS \"Loss (%)\", "
             "history_games AS \"Past games\" FROM live_chances c JOIN live_board b USING (tournament, game_id) "
             f"WHERE b.result = '*' {PLAYER} ORDER BY c.event_time DESC LIMIT 200", {}, (0, 3, 14, 8)),
            ("1. Time per move: normal and in time trouble", "line",
             "SELECT window_start AS \"Window\", CASE WHEN low_time THEN 'time trouble' ELSE 'normal' END AS \"State\", "
             "round(avg(seconds_per_move), 1) AS \"Seconds\" FROM player_time_pressure WHERE seconds_per_move IS NOT NULL "
             f"{PLAYER} GROUP BY 1, 2 ORDER BY 1", chart("Window", "Seconds", series="State"), (14, 3, 10, 8)),
            ("1. Play in time trouble by player", "table",
             "SELECT player AS \"Player\", sum(moves) AS \"Moves\", round(sum(capture_pct * moves) / sum(moves), 1) AS \"Captures (%)\", "
             "round(sum(check_pct * moves) / sum(moves), 1) AS \"Checks (%)\", round(avg(seconds_per_move), 1) AS \"Seconds per move\" "
             "FROM player_time_pressure WHERE low_time "
             # klizni prozori se preklapaju; svaki peti daje podelu bez ponavljanja poteza
             f"AND extract(minute FROM window_start)::int % 5 = 0 {PLAYER} GROUP BY player ORDER BY 2 DESC LIMIT 200",
             {}, (0, 11, 12, 7)),
            ("2. Bishops or knights", "table",
             "SELECT player AS \"Player\", moves AS \"Moves\", round(100.0 * bishop_moves / moves, 1) AS \"Bishop moves (%)\", "
             "round(100.0 * knight_moves / moves, 1) AS \"Knight moves (%)\", round(100.0 * bishop_pair_moves / moves, 1) AS \"With bishop pair (%)\" "
             f"FROM live_minor_pieces WHERE tournament = (SELECT tournament FROM latest_run) {PLAYER} "
             "ORDER BY moves DESC LIMIT 200", {}, (12, 11, 12, 7)),
            ("3. Moves by piece and color", "bar",
             "SELECT CASE piece WHEN 'P' THEN 'pawn' WHEN 'N' THEN 'knight' WHEN 'B' THEN 'bishop' WHEN 'R' THEN 'rook' "
             "WHEN 'Q' THEN 'queen' ELSE 'king' END AS \"Piece\", color AS \"Color\", "
             f"sum(moves) AS \"Moves\" FROM live_pieces WHERE tournament = (SELECT tournament FROM latest_run) {PLAYER} "
             "GROUP BY 1, 2 ORDER BY 3 DESC", chart("Piece", "Moves", series="Color"), (0, 18, 10, 7)),
            ("5. Opening repertoire", "table",
             "SELECT player AS \"Player\", color AS \"Color\", eco AS \"ECO\", family AS \"Opening\", games AS \"Games\", score_pct AS \"Score (%)\" "
             f"FROM player_repertoire WHERE true {PLAYER} ORDER BY games DESC, player LIMIT 200", {}, (10, 18, 14, 7)),
        ],
    },
}
