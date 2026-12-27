"""Zajednička podešavanja grafikona. Kontrolne table su u coach.py i streamer.py, a pravi ih setup.py.

tabla -> filters: {filter: naziv}, tabs: {naziv kartice: [(naziv, prikaz, SQL, podešavanja, (kolona, red, širina, visina))]}
Prikaz "page" ugrađuje stranicu sa šahovskom tablom, a umesto SQL-a stoje njeni parametri. Prikaz "text" je Markdown.
"""

# Čitljive i na svetloj i na tamnoj podlozi.
GREEN, BROWN, GREY, DARK, LIGHT, RED = "#4a8a68", "#b5835a", "#a5a5a5", "#6b7684", "#d9c7a3", "#c0604f"


def chart(x, *y, series=None):
    return {"graph.dimensions": [x] + ([series] if series else []), "graph.metrics": list(y)}


def paint(colors):
    return {"series_settings": {name: {"color": color} for name, color in colors.items()}}


def columns(**settings):
    """Podešavanja kolona: columns(**{"Score": PERCENT, "Finding": WRAP})."""
    return {"column_settings": {f'["name","{name}"]': value for name, value in settings.items()}}


def about(text, question=None):
    """Objašnjenje iza ikone na kartici, uz broj pitanja iz specifikacije."""
    return {"card.description": text + (f" (Assignment question {question}.)" if question else "")}


WRAP = {"text_wrapping": True}
PERCENT = {"suffix": "%", "decimals": 0}
PERCENT_BAR = {**PERCENT, "show_mini_bar": True}
NO_TITLES = {"graph.x_axis.title_text": " ", "graph.y_axis.title_text": " "}  # osa čiji naziv već stoji u naslovu
PAGE = (0, 0, 16, 10)  # radna površina sa tablom je levo na prvoj kartici, a desno su brojevi i zaključci
