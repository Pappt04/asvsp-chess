# docker compose run --rm --no-deps board python test_server.py
import chess

import predict
import server

server.load_names()
najdorf = server.line("Sicilian Defense: Najdorf Variation")
assert [m["san"] for m in najdorf] == "e4 c5 Nf3 d6 d4 cxd4 Nxd4 Nf6 Nc3 a6".split(), najdorf
assert najdorf[1]["opening"] == "Sicilian Defense" and najdorf[-1]["opening"] == "Sicilian Defense: Najdorf Variation"
assert najdorf[0]["uci"] == "e2e4" and server.key(najdorf[0]["fen"]).endswith("b KQkq -"), najdorf[0]
castle = server.after(chess.Board("r3k2r/8/8/8/8/8/8/R3K2R b KQkq - 0 1"), chess.Move.from_uci("e8c8"))
assert castle["uci"] == "e8c8" and castle["san"] == "O-O-O", castle
assert [m["san"] for m in server.play("1. e4 c5 2. Nf3")] == ["e4", "c5", "Nf3"]  # as in player_weak_spots
assert [server.band(e) for e in (900, 1200, 1399.5, 1800, 2199, 2200, 2700)] == [
    "Under 1200", "1200-1399", "1200-1399", "1800-1999", "2000-2199", "2200 and over", "2200 and over"]

predict.load()
best = lambda fen: predict.predict(chess.Board(fen), 1600, 1600)[0]
start = predict.predict(chess.Board(), 1600, 1600)
assert len(start) == 20 and abs(sum(chance for _, chance in start) - 100) < 0.01, start
# the same position from White's and Black's side must give the same move, mirrored
white = chess.Board("r1bqkbnr/pppp1ppp/2n5/4p3/2B1P3/5Q2/PPPP1PPP/RNB1K1NR w KQkq - 0 1")  # mate on f7
(first, chance), (second, mirrored) = best(white.fen()), best(white.mirror().fen())
assert first.uci() == "f3f7" and second.uci() == "f6f2" and abs(chance - mirrored) < 0.01, (first, second, chance, mirrored)
assert best("7k/1P6/8/8/8/8/8/K7 w - - 0 1")[0].uci() == "b7b8q" and best("k7/8/8/8/8/8/1p6/7K b - - 0 1")[0].uci() == "b2b1q"
assert predict.predict(chess.Board("7k/6Q1/6K1/8/8/8/8/8 b - - 0 1"), 1600, 1600) == []  # mate, no moves
print("OK", len(server.LINES), "openings")
