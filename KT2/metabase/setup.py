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


def chart(x, *y, series=None):
    return {"graph.dimensions": [x] + ([series] if series else []), "graph.metrics": list(y)}


def stacked(x, *y):
    return {**chart(x, *y), "stackable.stack_type": "normalized"}


# tabla -> [(naziv, prikaz, SQL, podešavanja, (kolona, red, širina, visina))]
DASHBOARDS = {
    "Trener: istorija otvaranja": [
        ("1. Rezultat belog po otvaranju, rejting 1800-2199", "row",
         "SELECT family AS otvaranje, white_pct AS beli, draw_pct AS remi, black_pct AS crni FROM q01_results_by_opening "
         "WHERE rating_band = '1800-2199' ORDER BY white_rank LIMIT 15",
         stacked("otvaranje", "beli", "remi", "crni"), (0, 0, 12, 8)),
        ("2. Otvaranja sa najvećom promenom udela kroz godine", "line",
         "SELECT year::text AS godina, family AS otvaranje, share_pct AS udeo FROM q02_popularity_trend WHERE family IN ("
         "SELECT family FROM q02_popularity_trend GROUP BY family ORDER BY max(share_pct) - min(share_pct) DESC LIMIT 6) "
         "ORDER BY year", chart("godina", "udeo", series="otvaranje"), (12, 0, 12, 8)),
        ("3. Deset najigranijih otvaranja u poslednjoj godini", "table",
         "SELECT position AS mesto, family AS otvaranje, games AS partije, previous_position AS prosle_godine, "
         "places_gained AS pomeraj FROM q03_top_openings WHERE year = (SELECT max(year) FROM q03_top_openings) "
         "ORDER BY position", {}, (0, 8, 10, 7)),
        ("5. Udeo remija po razlici u rejtingu, klizni prosek 3 godine", "line",
         "SELECT year::text AS godina, elo_gap AS razlika, draw_pct_3y AS remi FROM q05_draws ORDER BY year, elo_gap",
         chart("godina", "remi", series="razlika"), (10, 8, 14, 7)),
        ("4. Prosečan broj poteza po otvaranju, rejting 1800-2199", "row",
         "SELECT family AS otvaranje, round((sum(avg_moves * games) / sum(games))::numeric, 1) AS potezi FROM q04_game_length "
         "WHERE rating_band = '1800-2199' GROUP BY family ORDER BY sum(games) DESC LIMIT 12",
         chart("otvaranje", "potezi"), (0, 15, 12, 8)),
        ("8. Koliko duboko ide teorija (polupotezi)", "row",
         "SELECT family AS otvaranje, avg_theory_ply AS prosek FROM q08_theory_exit ORDER BY avg_theory_ply DESC LIMIT 12",
         chart("otvaranje", "prosek"), (12, 15, 12, 8)),
        ("9. Gde slabiji igrač najčešće pobeđuje", "row",
         "SELECT family || ' (' || CASE underdog_color WHEN 'white' THEN 'beli' ELSE 'crni' END || ')' AS otvaranje, "
         "upset_pct AS pobede FROM q09_upsets ORDER BY upset_pct DESC LIMIT 12", chart("otvaranje", "pobede"), (0, 23, 12, 8)),
        ("10. Procenat pobeda prema preostalom vremenu i materijalu, blitz", "line",
         "SELECT clock_decile AS decil_vremena, material AS materijal, win_pct AS pobede FROM q10_clock_and_material "
         "WHERE time_class = 'blitz' ORDER BY clock_decile", chart("decil_vremena", "pobede", series="materijal"),
         (12, 23, 12, 8)),
        ("6. Najbolji igrači po otvaranju i boji", "table",
         "SELECT family AS otvaranje, color AS boja, place AS mesto, player AS igrac, games AS partije, "
         "score_pct AS ucinak, avg_elo AS rejting FROM q06_best_players ORDER BY family, color, place", {}, (0, 31, 12, 8)),
        ("7. Najduži nizovi pobeda", "table",
         "SELECT player AS igrac, wins AS pobede, avg_elo AS rejting, avg_opponent_elo AS rejting_protivnika, "
         "first_win AS od, last_win AS do FROM q07_win_streaks ORDER BY wins DESC LIMIT 50", {}, (12, 31, 12, 8)),
    ],
    "Strimer: turnir uživo": [
        ("Partije u toku", "scalar", "SELECT count(*) FROM live_board WHERE result = '*'", {}, (0, 0, 6, 3)),
        ("Završene partije", "scalar", "SELECT count(*) FROM live_board WHERE result <> '*'", {}, (6, 0, 6, 3)),
        ("Odigrani potezi", "scalar",
         "SELECT count(*) FROM live_events WHERE event = 'move' AND tournament = (SELECT tournament FROM latest_run)",
         {}, (12, 0, 6, 3)),
        ("Table u vremenskoj nuždi", "scalar",
         "SELECT count(*) FROM live_board WHERE result = '*' "
         "AND least(white_clock, black_clock) < 0.1 * split_part(time_control, '+', 1)::int", {}, (18, 0, 6, 3)),
        ("4. Praktične šanse u partijama koje traju", "table",
         "SELECT player AS igrac, color AS boja, c.ply AS potez, clock_seconds AS sat, material_diff AS materijal, "
         "round(win_pct::numeric, 1) AS pobeda, round(draw_pct::numeric, 1) AS remi, round(loss_pct::numeric, 1) AS poraz, "
         "history_games AS istorijskih_partija FROM live_chances c JOIN live_board b USING (tournament, game_id) "
         f"WHERE b.result = '*' {PLAYER} ORDER BY c.event_time DESC LIMIT 200", {}, (0, 3, 14, 8)),
        ("1. Vreme po potezu: normalno i u vremenskoj nuždi", "line",
         "SELECT window_start AS prozor, CASE WHEN low_time THEN 'vremenska nužda' ELSE 'normalno' END AS stanje, "
         "round(avg(seconds_per_move), 1) AS sekundi FROM player_time_pressure WHERE seconds_per_move IS NOT NULL "
         f"{PLAYER} GROUP BY 1, 2 ORDER BY 1", chart("prozor", "sekundi", series="stanje"), (14, 3, 10, 8)),
        ("1. Igra u vremenskoj nuždi po igraču", "table",
         "SELECT player AS igrac, sum(moves) AS potezi, round(sum(capture_pct * moves) / sum(moves), 1) AS uzimanja, "
         "round(sum(check_pct * moves) / sum(moves), 1) AS sahovi, round(avg(seconds_per_move), 1) AS sekundi_po_potezu "
         "FROM player_time_pressure WHERE low_time "
         # klizni prozori se preklapaju; svaki peti daje podelu bez ponavljanja poteza
         f"AND extract(minute FROM window_start)::int % 5 = 0 {PLAYER} GROUP BY player ORDER BY 2 DESC LIMIT 200",
         {}, (0, 11, 12, 7)),
        ("2. Lovci ili skakači", "table",
         "SELECT player AS igrac, moves AS potezi, round(100.0 * bishop_moves / moves, 1) AS lovci, "
         "round(100.0 * knight_moves / moves, 1) AS skakaci, round(100.0 * bishop_pair_moves / moves, 1) AS sa_parom_lovaca "
         f"FROM live_minor_pieces WHERE tournament = (SELECT tournament FROM latest_run) {PLAYER} "
         "ORDER BY moves DESC LIMIT 200", {}, (12, 11, 12, 7)),
        ("3. Potezi po figuri i boji", "bar",
         "SELECT CASE piece WHEN 'P' THEN 'pešak' WHEN 'N' THEN 'skakač' WHEN 'B' THEN 'lovac' WHEN 'R' THEN 'top' "
         "WHEN 'Q' THEN 'dama' ELSE 'kralj' END AS figura, CASE color WHEN 'white' THEN 'beli' ELSE 'crni' END AS boja, "
         f"sum(moves) AS potezi FROM live_pieces WHERE tournament = (SELECT tournament FROM latest_run) {PLAYER} "
         "GROUP BY 1, 2 ORDER BY 3 DESC", chart("figura", "potezi", series="boja"), (0, 18, 10, 7)),
        ("5. Repertoar otvaranja", "table",
         "SELECT player AS igrac, color AS boja, eco, family AS otvaranje, games AS partije, score_pct AS ucinak "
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

    for old in api("GET", "/dashboard", session=session):
        if old["name"] in DASHBOARDS and not old["archived"]:
            api("PUT", f"/dashboard/{old['id']}", {"archived": True}, session)

    for title, questions in DASHBOARDS.items():
        dash = api("POST", "/dashboard", {"name": title}, session)["id"]
        parameter = {"id": "player", "name": "Igrač", "slug": "player", "type": "string/=", "sectionId": "string"}
        cards = []
        for i, (name, display, sql, settings, (col, row, w, h)) in enumerate(questions):
            filtered = PLAYER in sql
            tags = {"player": {"id": "player", "name": "player", "display-name": "Igrač", "type": "text"}} if filtered else {}
            card = api("POST", "/card", {
                "name": name, "display": display, "visualization_settings": settings, "dashboard_id": dash,
                "dataset_query": {"type": "native", "database": db, "native": {"query": sql, "template-tags": tags}},
            }, session)["id"]
            result = api("POST", f"/card/{card}/query", {}, session)
            if result.get("status") != "completed":
                raise SystemExit(f"{name}: {result.get('error')}")
            print(f"  {name}: {result['row_count']} redova")
            cards.append({
                "id": -1 - i, "card_id": card, "col": col, "row": row, "size_x": w, "size_y": h,
                "parameter_mappings": [{"parameter_id": "player", "card_id": card,
                                        "target": ["variable", ["template-tag", "player"]]}] if filtered else [],
            })
        parameters = [parameter] if any(c["parameter_mappings"] for c in cards) else []
        api("PUT", f"/dashboard/{dash}", {"dashcards": cards, "parameters": parameters}, session)
        print(f"{title}: http://localhost:3000/dashboard/{dash}" + ("#refresh=10" if parameters else ""))
    print(f"Prijava: {ADMIN['email']}, lozinka je METABASE_PASSWORD iz fajla .env")


if __name__ == "__main__":
    main()
