"""Podešava Metabase jednom: admin nalog, veza ka uslužnoj bazi i tabla "Turnir uživo".

python3 metabase/setup.py   (klaster mora da radi; ponovo pokrenuti posle `docker compose down -v`)
"""
import json
import urllib.request

URL = "http://localhost:3000/api"
ADMIN = {"first_name": "Admin", "last_name": "Chess", "email": "admin@chess.local", "password": "<lozinka>"}

QUESTIONS = [  # naziv, prikaz, SQL, (kolona, red, širina, visina)
    ("Partije u toku", "scalar",
     "SELECT count(*) FROM live_board WHERE result = '*'", (0, 0, 6, 3)),
    ("Završene partije", "scalar",
     "SELECT count(*) FROM live_board WHERE result <> '*'", (6, 0, 6, 3)),
    ("Odigrani potezi", "scalar",
     "SELECT count(*) FROM live_events WHERE event = 'move'", (12, 0, 6, 3)),
    ("Ishodi završenih partija", "pie",
     "SELECT result, count(*) FROM live_board WHERE result <> '*' GROUP BY result", (18, 0, 6, 6)),
    ("Potezi po minutu", "line",
     "SELECT date_trunc('minute', event_time) AS minut, count(*) AS potezi "
     "FROM live_events WHERE event = 'move' GROUP BY 1 ORDER BY 1", (0, 3, 18, 6)),
    ("Najčešći prvi potez belog", "bar",
     "SELECT san AS potez, count(*) AS partije FROM live_events "
     "WHERE event = 'move' AND ply = 1 GROUP BY san ORDER BY 2 DESC LIMIT 8", (0, 9, 8, 6)),
    ("Table uživo", "table",
     "SELECT white AS beli, white_elo AS elo_b, black AS crni, black_elo AS elo_c, ply AS potez, san, "
     "white_clock AS sat_b, black_clock AS sat_c, result AS rezultat, event_time AS vreme "
     "FROM live_board WHERE result = '*' ORDER BY event_time DESC LIMIT 50", (8, 9, 16, 8)),
]


def api(method, path, body=None, session=None):
    req = urllib.request.Request(URL + path, method=method, data=json.dumps(body).encode() if body else None,
                                 headers={"Content-Type": "application/json",
                                          **({"X-Metabase-Session": session} if session else {})})
    with urllib.request.urlopen(req) as r:
        return json.loads(r.read() or "null")


token = api("GET", "/session/properties")["setup-token"]
if token:
    session = api("POST", "/setup", {"token": token, "user": ADMIN, "prefs": {"site_name": "Chess"}})["id"]
else:  # već podešen
    session = api("POST", "/session", {"username": ADMIN["email"], "password": ADMIN["password"]})["id"]

db = next((d["id"] for d in api("GET", "/database", session=session)["data"] if d["name"] == "Serving"), None)
if db is None:
    db = api("POST", "/database", {"engine": "postgres", "name": "Serving", "details": {
        "host": "serving", "port": 5432, "dbname": "serving", "user": "chess", "password": "chess"}}, session)["id"]

dash = api("POST", "/dashboard", {"name": "Turnir uživo"}, session)["id"]
cards = []
for i, (name, display, sql, (col, row, w, h)) in enumerate(QUESTIONS):
    card = api("POST", "/card", {"name": name, "display": display, "visualization_settings": {},
                                 "dataset_query": {"type": "native", "database": db, "native": {"query": sql}}},
               session)["id"]
    cards.append({"id": -1 - i, "card_id": card, "col": col, "row": row, "size_x": w, "size_y": h})
api("PUT", f"/dashboard/{dash}", {"dashcards": cards}, session)
print(f"Tabla: http://localhost:3000/dashboard/{dash}#refresh=10  (prijava {ADMIN['email']} / {ADMIN['password']})")
