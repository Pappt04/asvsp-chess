# docker run --rm -v ./spark:/t:ro -v ./board:/b:ro -e PYTHONPATH=/t/jobs:/b chess-spark:4.2.0 python3 /t/test_time_trouble.py
from types import SimpleNamespace as Row

from time_trouble import judge_games

def judge(moves, *plies):
    picks = [Row(ply=ply, time_left="10 seconds or less", seconds=1) for ply in plies]
    return list(judge_games([Row(player="x", time_class="blitz", elo=1500, opponent_elo=1500, moves=moves, picks=picks)]))


# 1. f3 e5 2. g4 allows mate; before 2... Qh4# the game is already decided, so that move is not rated
blunder, = judge("f3 e5 g4 Qh4#", 3, 4)
assert not blunder[4] and blunder[5] >= 500, blunder
# Taking back is both the best and the most common move
recapture, = judge("e4 e5 Nf3 Nc6 Bb5 a6 Bxc6 dxc6", 8)
assert recapture[4:] == (True, 0, True), recapture
# The rating of a move does not depend on the positions the engine saw before
game = "e4 c5 Nf3 d6 d4 cxd4 Nxd4 Nf6 Nc3 a6 Be2 e5 Nb3 Be7 O-O O-O a4 Be6 f4 Qc7 Kh1 Nbd7 f5 Bc4 a5 b5"
assert judge(game, *range(9, 27))[-6:] == [row for ply in range(21, 27) for row in judge(game, ply)]
print("OK", blunder, recapture)
