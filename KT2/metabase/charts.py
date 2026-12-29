"""Shared chart settings. The dashboards are in coach.py and streamer.py, and setup.py creates them.

dashboard -> filters: {filter: name}, tabs: {tab name: [(name, display, SQL, settings, (column, row, width, height))]}
The "page" display embeds the page with the chess board, with its parameters in place of the SQL. The "text" display is Markdown.
"""

# Readable on both light and dark backgrounds.
GREEN, BROWN, GREY, DARK, LIGHT, RED = "#4a8a68", "#b5835a", "#a5a5a5", "#6b7684", "#d9c7a3", "#c0604f"


def chart(x, *y, series=None):
    return {"graph.dimensions": [x] + ([series] if series else []), "graph.metrics": list(y)}


def paint(colors):
    return {"series_settings": {name: {"color": color} for name, color in colors.items()}}


def columns(**settings):
    """Column settings: columns(**{"Score": PERCENT, "Finding": WRAP})."""
    return {"column_settings": {f'["name","{name}"]': value for name, value in settings.items()}}


def about(text, question=None):
    """The explanation behind the icon on a card, with the question number from the specification."""
    return {"card.description": text + (f" (Assignment question {question}.)" if question else "")}


WRAP = {"text_wrapping": True}
PERCENT = {"suffix": "%", "decimals": 0}
PERCENT_BAR = {**PERCENT, "show_mini_bar": True}
NO_TITLES = {"graph.x_axis.title_text": " ", "graph.y_axis.title_text": " "}  # an axis whose name is already in the title
PAGE = (0, 0, 16, 10)  # the workspace with the board is on the left of the first tab, numbers and findings are on the right
