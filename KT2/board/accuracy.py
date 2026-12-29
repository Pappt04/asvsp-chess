"""How often the model guesses the move that was played, compared with the most common move in the archive. Takes about a minute.

docker compose run --rm -T board python accuracy.py Papp04
"""
import random
import sys

import chess

import predict
from server import key, query

GAMES = 50


def main(player):
    predict.load()
    random.seed(1)
    rows = query("SELECT game_id, color, moves, white_elo, black_elo FROM player_games WHERE player = %s ORDER BY game_id", player)
    popular = {row["position_key"]: row["san"] for row in query(
        "SELECT DISTINCT ON (position_key) position_key, san FROM next_moves WHERE rating_band = 'All ratings' ORDER BY position_key, games DESC, san")}
    stages = {"moves 1-10": [], "moves 11-25": [], "moves 26+": []}
    history = []  # only positions the archive knows: (archive was right, model was right)
    for game in random.sample(rows, min(GAMES, len(rows))):
        board, elo = chess.Board(), {chess.WHITE: game["white_elo"], chess.BLACK: game["black_elo"]}
        for ply, san in enumerate(game["moves"].split(), 1):
            move = board.parse_san(san)
            if board.turn == (game["color"] == "white"):
                order = [m for m, _ in predict.predict(board, elo[board.turn], elo[not board.turn])]
                stages["moves 1-10" if ply <= 20 else "moves 11-25" if ply <= 50 else "moves 26+"].append(order.index(move))
                known = popular.get(key(board.fen()))
                if known:
                    history.append((known == san, order[0] == move))
            board.push(move)
    share = lambda hits: f"{100 * sum(hits) / max(len(hits), 1):.1f}%"
    for name, places in {**stages, "total": sum(stages.values(), [])}.items():
        print(f"{name}: {len(places)} moves, first suggestion {share([p == 0 for p in places])}, in the first three {share([p < 3 for p in places])}")
    print(f"positions from the archive: {len(history)}, most common move {share([a for a, _ in history])}, model {share([b for _, b in history])}")


if __name__ == "__main__":
    main(sys.argv[1])
