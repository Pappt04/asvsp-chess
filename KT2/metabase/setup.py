"""Podešava Metabase: admin nalog, veza ka uslužnoj bazi i kontrolne table za obe persone.

python3 metabase/setup.py   (klaster mora da radi; ponovno pokretanje zamenjuje obe table)
"""
import json
import urllib.error
import urllib.request
from pathlib import Path

URL = "http://localhost:3000/api"
ENV = dict(line.split("=", 1) for line in (Path(__file__).parent.parent / ".env").read_text().split() if "=" in line)
ADMIN = {"first_name": "Admin", "last_name": "Chess", "email": "admin@chess.local",
         "password": ENV["METABASE_PASSWORD"]}
PLAYER = "[[AND player = {{player}}]]"  # filter po igraču na tabli; bez izbora prikazuje sve
PLAYERS = "SELECT player AS \"Player\", sum(games) AS \"Games\" FROM player_summary GROUP BY player ORDER BY 2 DESC, 1"
# Vrsta partija koju igrač najviše igra: sat se ne može porediti između njih.
FAVOURITE = "(SELECT time_class FROM player_summary WHERE player = {{player}} GROUP BY 1 ORDER BY sum(games) DESC LIMIT 1)"

# Stranica sa tablom (servis board) stoji unutar kontrolnih tabli: tabla -> (adresa, red); ostalo se pomera ispod nje.
BOARD_HOST = "localhost:8090"
BOARD_HEIGHT = 13
BOARDS = {
    "Coach: opening history": (f"http://{BOARD_HOST}/?opening={{{{opening}}}}", 0),
    "Coach: player analysis": (f"http://{BOARD_HOST}/?player={{{{player}}}}&show={{{{show}}}}", 3),
    "Streamer: live tournament": (f"http://{BOARD_HOST}/", 3),
}
FILTERS = {
    "Coach: opening history": {"opening": "Opening"},
    "Coach: player analysis": {"player": "Player", "show": "Show on board"},
    "Streamer: live tournament": {"player": "Player"},
}
# Klik na kolonu postavlja filter, pa tabla pokaže izabrano: kolona -> filter
CLICKS = {"Opening": "opening", "Position": "show", "Game": "show", "Player": "player"}


def chart(x, *y, series=None):
    return {"graph.dimensions": [x] + ([series] if series else []), "graph.metrics": list(y)}


def stacked(x, *y):
    return {**chart(x, *y), "stackable.stack_type": "normalized"}


OPENINGS = """
SELECT family AS "Opening family", sum(games) AS "Games", round(sum(share_pct)::numeric, 1) AS "Share (%)",
       round((sum(score_pct * games) / sum(games))::numeric, 1) AS "Score (%)",
       round((sum(expected_pct * games) / sum(games))::numeric, 1) AS "Predicted (%)",
       round((sum((score_pct - expected_pct) * games) / sum(games))::numeric, 1) AS "Difference"
FROM player_openings WHERE player = {{{{player}}}} AND color = '{color}' GROUP BY family ORDER BY 2 DESC LIMIT 100"""

# tabla -> [(naziv, prikaz, SQL, podešavanja, (kolona, red, širina, visina))]
DASHBOARDS = {
    "Coach: opening history": [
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
         "SELECT family || ' (' || underdog_color || ')' AS \"Opening\", "
         "upset_pct AS \"Win rate (%)\" FROM q09_upsets ORDER BY upset_pct DESC LIMIT 12", chart("Opening", "Win rate (%)"), (0, 23, 12, 8)),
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
    "Coach: player analysis": [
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
    "Streamer: live tournament": [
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
}


def api(method, path, body=None, session=None):
    req = urllib.request.Request(URL + path, method=method, data=json.dumps(body).encode() if body else None,
                                 headers={"Content-Type": "application/json",
                                          **({"X-Metabase-Session": session} if session else {})})
    try:
        with urllib.request.urlopen(req) as r:
            return json.loads(r.read() or "null")
    except urllib.error.HTTPError as error:
        raise SystemExit(f"{method} {path}: {error.code} {error.read().decode()[:500]}")


def main():
    properties = api("GET", "/session/properties")
    if not properties["has-user-setup"]:
        setup = {"token": properties["setup-token"], "user": ADMIN, "prefs": {"site_name": "Chess"}}
        session = api("POST", "/setup", setup)["id"]
    else:
        session = api("POST", "/session", {"username": ADMIN["email"], "password": ADMIN["password"]})["id"]

    db = next((d["id"] for d in api("GET", "/database", session=session)["data"] if d["name"] == "Serving"), None)
    if db is None:
        db = api("POST", "/database", {"engine": "postgres", "name": "Serving", "details": {
            "host": "postgres", "port": 5432, "dbname": "serving", "user": "chess", "password": ENV["POSTGRES_PASSWORD"]}},
                 session)["id"]

    api("PUT", "/setting/allowed-iframe-hosts", {"value": BOARD_HOST}, session)
    existing = {d["name"]: d["id"] for d in api("GET", "/dashboard", session=session) if not d["archived"]}
    top = api("POST", "/dataset", {"type": "native", "database": db, "native": {"query": PLAYERS}}, session)["data"]["rows"]
    if not top:
        raise SystemExit("nema analize igrača, prvo pokrenuti DAG player_analysis")
    default = top[0][0]

    for title, questions in DASHBOARDS.items():
        # Postojeća tabla zadržava adresu; stara pitanja se uklanjaju tek kada nova rade.
        dash = existing.get(title) or api("POST", "/dashboard", {"name": title}, session)["id"]
        old = [c["card_id"] for c in api("GET", f"/dashboard/{dash}", session=session)["dashcards"] if c["card_id"]]
        filters = FILTERS[title]
        parameters = {f: {"id": f, "name": label, "slug": f, "type": "string/=", "sectionId": "string"}
                      for f, label in filters.items()}
        analysis = title == "Coach: player analysis"  # jedina tabla koja nema smisla bez izabranog igrača
        address, board_row = BOARDS[title]
        cards = [{"id": -100, "card_id": None, "col": 0, "row": board_row, "size_x": 24, "size_y": BOARD_HEIGHT,
                  "parameter_mappings": [{"parameter_id": f, "target": ["text-tag", f]}
                                         for f in filters if f"{{{{{f}}}}}" in address],
                  "visualization_settings": {
                      "virtual_card": {"name": None, "display": "iframe", "visualization_settings": {},
                                       "dataset_query": {}, "archived": False}, "iframe": address}}]
        for i, (name, display, sql, settings, (col, row, w, h)) in enumerate(questions):
            filtered = "{{player}}" in sql
            tags = {"player": {"id": "player", "name": "player", "display-name": "Player", "type": "text",
                               **({"required": True, "default": default} if analysis else {})}} if filtered else {}
            card = api("POST", "/card", {
                "name": name, "display": display, "visualization_settings": settings, "dashboard_id": dash,
                "dataset_query": {"type": "native", "database": db, "native": {"query": sql, "template-tags": tags}},
            }, session)["id"]
            result = api("POST", f"/card/{card}/query", {}, session)
            if result.get("status") != "completed":
                raise SystemExit(f"{name}: {result.get('error')}")
            print(f"  {name}: {result['row_count']} redova")
            click = {}
            for column, target in CLICKS.items():
                if target in filters and f'AS "{column}"' in sql and name[:2] != "9.":  # q09 uz naziv ima i boju
                    link = {"type": "crossfilter", "parameterMapping": {target: {
                        "id": target, "source": {"type": "column", "id": column, "name": column},
                        "target": {"type": "parameter", "id": target}}}}
                    click = {"column_settings": {f'["name","{column}"]': {"click_behavior": link}}} if display == "table" \
                        else {"click_behavior": link}
            if sql == PLAYERS:  # spisak za izbor igrača
                parameters["player"] |= {
                    "default": [default], "required": True, "values_query_type": "list", "values_source_type": "card",
                    "values_source_config": {"card_id": card, "value_field": ["field", "Player", {"base-type": "type/Text"}]}}
            cards.append({
                "id": -1 - i, "card_id": card, "col": col, "row": row + (BOARD_HEIGHT if row >= board_row else 0),
                "visualization_settings": click, "size_x": w, "size_y": h,
                "parameter_mappings": [{"parameter_id": "player", "card_id": card,
                                        "target": ["variable", ["template-tag", "player"]]}] if filtered else [],
            })
        api("PUT", f"/dashboard/{dash}",
            {"dashcards": cards, "parameters": list(parameters.values()), "width": "full"}, session)
        for card in old:
            api("PUT", f"/card/{card}", {"archived": True}, session)
        live = title.startswith("Streamer")
        print(f"{title}: http://localhost:3000/dashboard/{dash}" + ("#refresh=10" if live else ""))
    print(f"Prijava: {ADMIN['email']}, lozinka je METABASE_PASSWORD iz fajla .env")


if __name__ == "__main__":
    main()
