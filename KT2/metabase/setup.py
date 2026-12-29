"""Sets up Metabase: the admin account, the connection to the serving database, dashboards for both personas and the start page.

python3 metabase/setup.py [coach|streamer]   (the cluster must be running; running it again replaces the dashboards)
"""
import json
import re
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
BOARD_HOST = "localhost:8090"  # the page with the chess board (the board service), embedded in the dashboards
# A click on a column sets a filter: column -> filter
CLICKS = {"Opening": "opening", "Player": "player"}
HOME = "Chess: start here"  # start page: one entry for each persona


def api(method, path, body=None, session=None):
    req = urllib.request.Request(URL + path, method=method, data=json.dumps(body).encode() if body else None,
                                 headers={"Content-Type": "application/json",
                                          **({"X-Metabase-Session": session} if session else {})})
    try:
        with urllib.request.urlopen(req) as r:
            return json.loads(r.read() or "null")
    except urllib.error.HTTPError as error:
        raise SystemExit(f"{method} {path}: {error.code} {error.read().decode()[:500]}")


def virtual(display, **settings):
    """A card without a question: text or an embedded page."""
    return {"card_id": None, "visualization_settings": {**settings, "virtual_card": {
        "name": None, "display": display, "visualization_settings": {}, "dataset_query": {}, "archived": False}}}


NARROW = {"table.column_widths": [95, 200]}  # three tables in a row must fit on a laptop screen too


def start_page(player, ids):
    """One entry for each job, with a preview below. The cards have no filters: the player is written in, and optional conditions are left out."""
    entries = [
        ("Prepare a lesson", "Coach: player analysis", f"{player}: moves to fix, openings, clock",
         "What to work on", "table", coach.FINDINGS.replace("{{player}}", f"'{player}'"), {**coach.FINDINGS_LOOK, **NARROW}),
        ("Study openings", "Coach: opening history", "What players of each rating play and win",
         f"Most played this year, rating {coach.LEVEL}", "table", coach.MOST_PLAYED.replace("Since last year", "Change").replace("{{rating}}", f"'{coach.LEVEL}'"), {"table.column_widths": [45, 165, 72, 73]}),
        ("Follow the tournament", "Streamer: live tournament", "Live board and lines to say on stream",
         "Say this now", "table", re.sub(r"\[\[.*?\]\]", "", streamer.LINES), {**streamer.LINES_LOOK, **NARROW}),
    ]
    cards = []
    for i, (title, name, text, *preview, look) in enumerate(entries):
        cards.append((title, "text", f"## [{title}](/dashboard/{ids[name]})\n\n{text}", {}, (8 * i, 0, 8, 2)))
        cards.append((*preview, look, (8 * i, 2, 8, 10)))
    return {"filters": {}, "tabs": {"Start": cards}}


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
        raise SystemExit("no player analysis, run the player_analysis DAG first")
    default = top[0][0]

    everything = coach.DASHBOARDS | streamer.DASHBOARDS
    ids = {title: existing.get(title) or api("POST", "/dashboard", {"name": title}, session)["id"] for title in (*everything, HOME)}
    chosen = {"coach": coach.DASHBOARDS, "streamer": streamer.DASHBOARDS}
    for title, dashboard in ((chosen[sys.argv[1]] if sys.argv[1:] else everything) | {HOME: start_page(default, ids)}).items():
        # An existing dashboard keeps its address; the old questions are removed only once the new ones work.
        dash = ids[title]
        old = [c["card_id"] for c in api("GET", f"/dashboard/{dash}", session=session)["dashcards"] if c["card_id"]]
        filters = dashboard["filters"]
        parameters = {f: {"id": f, "name": label, "slug": f, "type": "string/=", "sectionId": "string"}
                      for f, label in filters.items()}
        # Filters that always have a value: the analysis makes no sense without a player, nor the openings without a rating group.
        defaults = {"player": default} if title == "Coach: player analysis" else {"rating": coach.LEVEL} if "rating" in filters else {}
        if "rating" in filters:
            parameters["rating"] |= {"default": [coach.LEVEL], "required": True, "values_query_type": "list",
                                     "values_source_type": "static-list", "values_source_config": {"values": coach.LEVELS}}
        cards, tabs = [], [{"id": -1 - t, "name": tab} for t, tab in enumerate(dashboard["tabs"])]
        content = [(-1 - t, *card) for t, tab in enumerate(dashboard["tabs"].values()) for card in tab]
        if len(tabs) == 1:  # a single tab needs no tab bar
            tabs = []
        for i, (tab, name, display, sql, settings, (col, row, w, h)) in enumerate(content):
            place = {"id": -1 - i, "dashboard_tab_id": tab if tabs else None, "col": col, "row": row, "size_x": w, "size_y": h}
            if display == "page":
                cards.append({**place, **virtual("iframe", iframe=f"http://{BOARD_HOST}/{sql}"), "parameter_mappings": [
                    {"parameter_id": f, "target": ["text-tag", f]} for f in filters if f"{{{{{f}}}}}" in sql]})
                continue
            if display == "text":
                cards.append({**place, **virtual("text", text=sql), "parameter_mappings": []})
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
            print(f"  {name}: {result['row_count']} rows")
            click = {}
            for column, target in CLICKS.items():
                if target in filters and f'AS "{column}"' in sql:
                    link = {"type": "crossfilter", "parameterMapping": {target: {
                        "id": target, "source": {"type": "column", "id": column, "name": column},
                        "target": {"type": "parameter", "id": target}}}}
                    click = {"column_settings": {f'["name","{column}"]': {"click_behavior": link}}} if display == "table" \
                        else {"click_behavior": link}
            if sql == coach.PLAYERS:  # the list for choosing a player
                parameters["player"] |= {
                    "default": [default], "required": True, "values_query_type": "list", "values_source_type": "card",
                    "values_source_config": {"card_id": card, "value_field": ["field", "Player", {"base-type": "type/Text"}]}}
            cards.append({
                **place, "card_id": card, "visualization_settings": click,
                "parameter_mappings": [{"parameter_id": f, "card_id": card, "target": ["variable", ["template-tag", f]]} for f in used],
            })
        api("PUT", f"/dashboard/{dash}",
            {"tabs": tabs, "dashcards": cards, "parameters": list(parameters.values()), "width": "full"}, session)
        for card in old:
            api("PUT", f"/card/{card}", {"archived": True}, session)
        live = title.startswith("Streamer")
        print(f"{title}: http://localhost:3000/dashboard/{dash}" + ("#refresh=10" if live else ""))
    for setting, value in (("custom-homepage", True), ("custom-homepage-dashboard", ids[HOME]), ("dismissed-custom-dashboard-toast", True)):
        api("PUT", f"/setting/{setting}", {"value": value}, session)
    # Bookmarks are at the top of the sidebar, and the start page is already there as Home
    marked = {b["item_id"] for b in api("GET", "/bookmark", session=session) if b["type"] == "dashboard"}
    for title in everything:
        if ids[title] not in marked:
            api("POST", f"/bookmark/dashboard/{ids[title]}", {}, session)
    api("PUT", "/bookmark/ordering", {"orderings": [{"type": "dashboard", "item_id": ids[title]} for title in everything]}, session)
    print(f"Login: {ADMIN['email']}, the password is METABASE_PASSWORD from the .env file")


if __name__ == "__main__":
    main()
