"""Zajednička podešavanja grafikona. Kontrolne table su u coach.py i streamer.py, a pravi ih setup.py.

tabla -> filters: {filter: naziv}, board: (parametri stranice sa šahovskom tablom, red, visina),
         cards: [(naziv, prikaz, SQL, podešavanja, (kolona, red, širina, visina))]
Prikaz "text" je tekst na tabli, a umesto SQL-a stoji Markdown. Redovi se broje kao da šahovske table nema.
"""

# Čitljive i na svetloj i na tamnoj podlozi.
GREEN, BROWN, GREY, DARK, LIGHT, RED = "#4a8a68", "#b5835a", "#a5a5a5", "#6b7684", "#d9c7a3", "#c0604f"


def chart(x, *y, series=None):
    return {"graph.dimensions": [x] + ([series] if series else []), "graph.metrics": list(y)}


def stacked(x, *y):
    return {**chart(x, *y), "stackable.stack_type": "normalized"}
