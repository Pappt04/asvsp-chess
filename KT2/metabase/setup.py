"""Podešava Metabase: admin nalog, veza ka uslužnoj bazi i kontrolne table za obe persone.

python3 metabase/setup.py [coach|streamer]   (klaster mora da radi; ponovno pokretanje zamenjuje table)
"""
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

import coach
import streamer

URL = "http://localhost:3000/api"
ENV = dict(line.split("=", 1) for line in (Path(__file__).parent.parent / ".env").read_text().split() if "=" in line)
ADMIN = {"first_name": "Admin", "last_name": "Chess", "email": "admin@chess.local",
         "password": ENV["METABASE_PASSWORD"]}
BOARD_HOST = "localhost:8090"  # stranica sa šahovskom tablom (servis board), ugrađena u kontrolne table
# Klik na kolonu postavlja filter, pa tabla pokaže izabrano: kolona -> filter
CLICKS = {"Opening": "opening", "Position": "show", "Game": "show", "Player": "player"}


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
    top = api("POST", "/dataset", {"type": "native", "database": db, "native": {"query": coach.PLAYERS}}, session)["data"]["rows"]
    if not top:
        raise SystemExit("nema analize igrača, prvo pokrenuti DAG player_analysis")
    default = top[0][0]

    chosen = {"coach": coach.DASHBOARDS, "streamer": streamer.DASHBOARDS}
    for title, dashboard in (chosen[sys.argv[1]] if sys.argv[1:] else coach.DASHBOARDS | streamer.DASHBOARDS).items():
        # Postojeća tabla zadržava adresu; stara pitanja se uklanjaju tek kada nova rade.
        dash = existing.get(title) or api("POST", "/dashboard", {"name": title}, session)["id"]
        old = [c["card_id"] for c in api("GET", f"/dashboard/{dash}", session=session)["dashcards"] if c["card_id"]]
        filters = dashboard["filters"]
        parameters = {f: {"id": f, "name": label, "slug": f, "type": "string/=", "sectionId": "string"}
                      for f, label in filters.items()}
        # Filteri koji uvek imaju vrednost: analiza nema smisla bez igrača, a otvaranja bez rejting grupe.
        defaults = {"player": default} if title == "Coach: player analysis" else {"rating": coach.LEVEL} if "rating" in filters else {}
        if "rating" in filters:
            parameters["rating"] |= {"default": [coach.LEVEL], "required": True, "values_query_type": "list",
                                     "values_source_type": "static-list", "values_source_config": {"values": coach.LEVELS}}
        page, board_row, board_height = dashboard["board"]
        address = f"http://{BOARD_HOST}/{page}"
        cards = [{"id": -100, "card_id": None, "col": 0, "row": board_row, "size_x": 24, "size_y": board_height,
                  "parameter_mappings": [{"parameter_id": f, "target": ["text-tag", f]}
                                         for f in filters if f"{{{{{f}}}}}" in address],
                  "visualization_settings": {
                      "virtual_card": {"name": None, "display": "iframe", "visualization_settings": {},
                                       "dataset_query": {}, "archived": False}, "iframe": address}}]
        for i, (name, display, sql, settings, (col, row, w, h)) in enumerate(dashboard["cards"]):
            place = {"id": -1 - i, "col": col, "row": row + (board_height if row >= board_row else 0), "size_x": w, "size_y": h}
            if display == "text":
                cards.append({**place, "card_id": None, "parameter_mappings": [], "visualization_settings": {
                    "virtual_card": {"name": None, "display": "text", "visualization_settings": {}, "dataset_query": {},
                                     "archived": False}, "text": sql, **settings}})
                continue
            used = [f for f in filters if f"{{{{{f}}}}}" in sql]
            tags = {f: {"id": f, "name": f, "display-name": filters[f], "type": "text",
                        **({"required": True, "default": defaults[f]} if f in defaults else {})} for f in used}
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
                if target in filters and f'AS "{column}"' in sql:
                    link = {"type": "crossfilter", "parameterMapping": {target: {
                        "id": target, "source": {"type": "column", "id": column, "name": column},
                        "target": {"type": "parameter", "id": target}}}}
                    click = {"column_settings": {f'["name","{column}"]': {"click_behavior": link}}} if display == "table" \
                        else {"click_behavior": link}
            if sql == coach.PLAYERS:  # spisak za izbor igrača
                parameters["player"] |= {
                    "default": [default], "required": True, "values_query_type": "list", "values_source_type": "card",
                    "values_source_config": {"card_id": card, "value_field": ["field", "Player", {"base-type": "type/Text"}]}}
            cards.append({
                **place, "card_id": card, "visualization_settings": click,
                "parameter_mappings": [{"parameter_id": f, "card_id": card, "target": ["variable", ["template-tag", f]]} for f in used],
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
