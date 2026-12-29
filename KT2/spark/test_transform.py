# docker run --rm -v ./spark:/t:ro -v ./simulator:/s:ro -e PYTHONPATH=/t/jobs chess-spark:4.2.0 python3 /t/test_transform.py
"""Compares the fast parser in transform.py with the official reader of the chess library, on the tournament games."""
import io
import sys
import time

import chess.pgn

from transform import replay

text = open("/s/tournament.pgn", encoding="utf-8").read()
records = ["[Event " + r for r in text.split("[Event ")[1:]][:200]
spent = 0
for record in records:
    game = chess.pgn.read_game(io.StringIO(record))
    begin = time.perf_counter()
    rows = replay(record.split("\n\n")[1])
    spent += time.perf_counter() - begin
    nodes = list(game.mainline())
    assert len(rows) == len(nodes)
    for (ply, san, key, clock, white, black), node in zip(rows, nodes):
        board = node.board()
        assert (ply, san, clock) == (node.ply(), node.san(), int(node.clock())), record
        assert key == " ".join(board.fen().split()[:4])  # the same key as in the stream (stream.py)
        fen = board.board_fen()
        value = lambda pieces: sum(v * fen.count(p) for p, v in zip(pieces, (1, 3, 3, 5, 9)))
        assert (white, black) == (value("PNBRQ"), value("pnbrq"))

assert replay("1. e4?! { [%eval 0.3] [%clk 1:00:05] } 1... e5 2. Nf3 1/2-1/2")[0][:2] == (1, "e4")
assert replay("1. e4 { [%eval 0.3] [%clk 1:00:05] } e5 0-1")[0][3] == 3605
print(f"OK, {len(records)} games, {1000 * spent / len(records):.1f} ms per game", file=sys.stderr)
