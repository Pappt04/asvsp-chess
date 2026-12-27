# docker compose run --rm --no-deps simulator python test_simulate.py
import chess
from extract import peak
from simulate import BUNDLED, read_games, tournament_events

games = read_games(BUNDLED)
timeline = tournament_events(games)
events = [event for _, event in timeline]
assert [offset for offset, _ in timeline] == sorted(offset for offset, _ in timeline)
assert len({e["tournament"] for e in events}) == 1

spans = {}
for offset, event in timeline:
    spans.setdefault(event["game_id"], [offset, offset])[1] = offset
assert len(spans) == len(games)
# arena turnir: više desetina partija se igra u istom trenutku
parallel = peak(list(spans.values()))
assert parallel >= 64, parallel

# niko ne igra dve partije istovremeno, ni kada je prepolovio svoje vreme (berserk)
busy = {}
for start in (e for e in events if e["event"] == "start"):
    for player in (start["white"], start["black"]):
        busy.setdefault(player, []).append(spans[start["game_id"]])
assert all(a[1] <= b[0] for own in busy.values() for a, b in zip(sorted(own), sorted(own)[1:]))

for game_id in spans:
    own = [e for e in events if e["game_id"] == game_id]
    assert own[0]["event"] == "start" and own[-1]["event"] == "end" and own[-1]["result"] != "*"
    assert [e["ply"] for e in own[:-1]] == list(range(len(own) - 1))
    assert all(e["white_clock"] is not None and e["black_clock"] is not None for e in own)
    assert chess.Board(own[-1]["fen"]).is_valid()
print(f"OK, {len(games)} partija, {len(events)} događaja, najviše {parallel} istovremeno")
