# docker run --rm -v ./spark:/t:ro -v ./board:/b:ro -e PYTHONPATH=/t/jobs:/b chess-spark:4.2.0 python3 /t/test_time_trouble.py
from types import SimpleNamespace as Row

from time_trouble import judge_games

def judge(moves, *plies):
    picks = [Row(ply=ply, time_left="10 seconds or less", seconds=1) for ply in plies]
    return list(judge_games([Row(player="x", time_class="blitz", elo=1500, opponent_elo=1500, moves=moves, picks=picks)]))


# 1. f3 e5 2. g4 dozvoljava mat; pred 2... Qh4# partija je već odlučena, pa se taj potez ne ocenjuje
blunder, = judge("f3 e5 g4 Qh4#", 3, 4)
assert not blunder[4] and blunder[5] >= 500, blunder
# Uzimanje nazad je i najbolji i najčešći potez
recapture, = judge("e4 e5 Nf3 Nc6 Bb5 a6 Bxc6 dxc6", 8)
assert recapture[4:] == (True, 0, True), recapture
print("OK", blunder, recapture)
