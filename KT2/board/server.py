"""Display of the tournament games and the openings: a board and the probability of the next move from history. Only reads the serving database.

openings/ holds the opening names published by Lichess (github.com/lichess-org/chess-openings, CC0).
"""
import csv
import json
import os
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

import chess
import psycopg2
from psycopg2.extras import RealDictCursor

import predict


def query(sql, *args):
    connection = psycopg2.connect(host="postgres", dbname="serving", user="chess",
                                  password=os.environ["POSTGRES_PASSWORD"], cursor_factory=RealDictCursor)
    try:
        with connection, connection.cursor() as cursor:
            cursor.execute(sql, args)
            return cursor.fetchall()
    except psycopg2.errors.UndefinedTable:  # next_moves is created only by batch processing
        return []
    finally:
        connection.close()


def key(fen):
    """Same as position_key in the lakehouse: the first four fields of the FEN record."""
    return " ".join(fen.split()[:4])


def after(board, move):
    """The move, the squares for the arrow, the position after it, and the opening name if that position has one."""
    san = board.san(move)
    board.push(move)
    fen = board.fen()
    board.pop()
    return {"san": san, "uci": move.uci(), "fen": fen, "opening": NAMES.get(key(fen))}


def play(pgn):
    """'1. e4 c5' -> moves from the starting position."""
    board, moves = chess.Board(), []
    for san in (word for word in pgn.split() if not word.endswith(".")):
        moves.append(after(board, board.parse_san(san)))
        board.push_san(san)
    return moves


ALL = "All ratings"
NAMES, LINES = {}, {}  # position -> name, name -> shortest move order


def load_names():
    for path in sorted((Path(__file__).parent / "openings").glob("*.tsv")):
        with path.open(encoding="utf-8") as file:
            for row in csv.DictReader(file, delimiter="\t"):
                NAMES[key(play(row["pgn"])[-1]["fen"])] = row["name"]
                if len(row["pgn"]) < len(LINES.get(row["name"], row["pgn"] + " ")):
                    LINES[row["name"]] = row["pgn"]


def games():
    return query("""SELECT game_id, b.white, b.black, b.white_elo, b.black_elo, b.ply, b.result, w.why
                    FROM live_board b LEFT JOIN games_to_watch w USING (game_id)
                    ORDER BY b.result <> '*', w.excitement DESC NULLS LAST, b.white_elo + b.black_elo DESC NULLS LAST, game_id""")


def game(id):
    moves = query("""SELECT ply, san, uci, fen, white_clock, black_clock FROM live_events WHERE event = 'move'
                          AND tournament = (SELECT tournament FROM latest_run) AND game_id = %s ORDER BY ply""", id)
    return {
        "moves": [{**move, "opening": NAMES.get(key(move["fen"]))} for move in moves],
        "chances": query("""SELECT color, ply, material_diff, history_games, win_pct, draw_pct, loss_pct FROM live_chances
                            WHERE tournament = (SELECT tournament FROM latest_run) AND game_id = %s""", id),
    }


def band(elo):
    """Rating group, the same split as rating_band in spark/jobs/common.py."""
    low = int(elo // 200 * 200)
    return "Under 1200" if low < 1200 else "2200 and over" if low >= 2200 else f"{low}-{low + 199}"


def openings(rating=ALL):
    rows = query("""SELECT family, opening, games, family_games, share_pct, white_wins, draws, black_wins
                    FROM opening_variations WHERE rating_band = %s ORDER BY family_games DESC, family, games DESC""", rating)
    return [{**row, "known": row["opening"] in LINES} for row in rows]


def line(opening):
    if opening not in LINES:
        raise ValueError(f"unknown opening {opening}")
    return play(LINES[opening])


def players():
    return query("""SELECT player, sum(games) AS games, round((sum(avg_elo * games) / sum(games))::numeric) AS rating
                    FROM player_summary GROUP BY player ORDER BY games DESC, player""")


def repertoire(player, color):
    """Like openings(), but only the games of one player."""
    rows = query("""SELECT family, opening, games, sum(games) OVER (PARTITION BY family) AS family_games, share_pct,
                           score_pct, expected_pct
                    FROM player_openings WHERE player = %s AND color = %s
                    ORDER BY family_games DESC, family, games DESC""", player, color)
    return [{**row, "known": row["opening"] in LINES} for row in rows]


def fixes(player):
    """Moves the player repeats that bring fewer points than expected. Those with a known better move come first."""
    return query("""SELECT family, color, line, move, san, games, score_pct, expected_pct, everyone_pct, better_move, better_pct, rating_band
                    FROM (SELECT *, better_move <> san AND better_pct >= coalesce(everyone_pct, 0) + 3 AS better FROM player_weak_spots) w
                    WHERE player = %s AND games >= 10 AND better ORDER BY points_lost DESC LIMIT 12""", player)


def played(player):
    return query("""SELECT game_id, played_at::date::text AS day, color, CASE color WHEN 'white' THEN black ELSE white END AS opponent,
                           CASE color WHEN 'white' THEN black_elo ELSE white_elo END AS opponent_elo, score, opening, time_class
                    FROM player_games WHERE player = %s ORDER BY played_at DESC LIMIT 300""", player)


def show(what, player):
    """A game (id) or a move sequence ('1. e4 c5 2. Nf3') selected on the dashboard."""
    found = query("""SELECT white, black, white_elo, black_elo, result, color, moves FROM player_games
                     WHERE game_id = %s AND player = %s""", what, player)
    if found:
        return {**found[0], "moves": play(found[0]["moves"])}
    moves = play(what)
    return {"moves": moves, "color": "white" if len(moves) % 2 == 0 else "black"}  # it is the player's turn


def position(fen, elo, opponent_elo, scout="", color="", rating=""):
    """History comes from the chosen rating group or from the group of these two players; if the position is rare there, from all games."""
    board = chess.Board(fen)
    elo, opponent_elo = float(elo), float(opponent_elo)
    for level in (rating or band((elo + opponent_elo) / 2), ALL):
        moves = query("""SELECT san, games, share_pct, position_games, white_wins, draws, black_wins FROM next_moves
                         WHERE position_key = %s AND rating_band = %s ORDER BY games DESC, san""", key(fen), level)
        if moves:
            break
    if scout:  # moves from one player's games, with how common they are in the whole archive
        everyone = {move["san"]: move["share_pct"] for move in moves}
        moves = [{**move, "everyone_pct": everyone.get(move["san"], 0) if everyone else None} for move in query(
            """SELECT san, games, share_pct, position_games, white_wins, draws, black_wins FROM player_next_moves
               WHERE player = %s AND color = %s AND position_key = %s ORDER BY games DESC, san""", scout, color, key(fen))]
    return {"moves": [{**move, **after(board, board.parse_san(move["san"]))} for move in moves],
            "level": level, "predicted": [{**after(board, move), "chance_pct": chance}
                          for move, chance in predict.predict(board, elo, opponent_elo)]}


ROUTES = {"/api/games": games, "/api/game": game, "/api/position": position,
          "/api/openings": openings, "/api/line": line,
          "/api/players": players, "/api/repertoire": repertoire, "/api/show": show,
          "/api/fixes": fixes, "/api/played": played}


class Handler(SimpleHTTPRequestHandler):
    def do_GET(self):
        url = urlsplit(self.path)
        if url.path not in ROUTES:
            return super().do_GET()
        try:
            status, body = 200, ROUTES[url.path](**dict(parse_qsl(url.query)))
        except (TypeError, ValueError) as error:  # wrong parameters or an invalid FEN
            status, body = 400, {"error": str(error)}
        except psycopg2.OperationalError:
            status, body = 503, {"error": "database is not available"}
        data = json.dumps(body, default=float).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def end_headers(self):
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    load_names()
    predict.load()
    ThreadingHTTPServer(("", 8090), partial(Handler, directory="static")).serve_forever()
