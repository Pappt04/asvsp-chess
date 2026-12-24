# docker compose run --rm --no-deps board python test_server.py
import chess

import server

server.load_names()
najdorf = server.line("Sicilian Defense: Najdorf Variation")
assert [m["san"] for m in najdorf] == "e4 c5 Nf3 d6 d4 cxd4 Nxd4 Nf6 Nc3 a6".split(), najdorf
assert najdorf[1]["opening"] == "Sicilian Defense" and najdorf[-1]["opening"] == "Sicilian Defense: Najdorf Variation"
assert najdorf[0]["uci"] == "e2e4" and server.key(najdorf[0]["fen"]).endswith("b KQkq -"), najdorf[0]
castle = server.after(chess.Board("r3k2r/8/8/8/8/8/8/R3K2R b KQkq - 0 1"), "O-O-O")
assert castle["uci"] == "e8c8", castle
assert [m["san"] for m in server.play("e4 c5 Nf3")] == ["e4", "c5", "Nf3"]  # bez rednih brojeva, kao u player_weak_spots
print("OK", len(server.LINES), "otvaranja")
