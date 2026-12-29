"""Simulates a Lichess arena tournament: every game starts at its real moment, and moves arrive at the pace of the clocks."""
import json
import os
import time
from datetime import datetime, timezone

import chess.pgn

BUNDLED = "tournament.pgn"  # made with extract.py


def read_games(path):
    with open(path, encoding="utf-8") as file:
        return list(iter(lambda: chess.pgn.read_game(file), None))


def started(game):
    h = game.headers
    moment = datetime.strptime(f"{h['UTCDate']} {h['UTCTime']}", "%Y.%m.%d %H:%M:%S")
    return moment.replace(tzinfo=timezone.utc).timestamp()


def game_events(game, t0):
    """(seconds since the tournament started, event) for one game."""
    h = game.headers
    board = game.board()
    base, increment = map(int, h["TimeControl"].split("+"))
    # The first move costs no time. If the clock shows less at that point, the player halved their time before the game (berserk).
    first = [int(node.clock()) for node in list(game.mainline())[:2]] + [base, base]
    state = {
        "event": "start",
        "tournament": h["Event"].rsplit("/", 1)[-1],
        "game_id": h["Site"].rsplit("/", 1)[-1],
        "time_control": h["TimeControl"],
        "white": h["White"],
        "black": h["Black"],
        "white_elo": int(h["WhiteElo"]) if h.get("WhiteElo", "").isdigit() else None,
        "black_elo": int(h["BlackElo"]) if h.get("BlackElo", "").isdigit() else None,
        "ply": 0,
        "san": None,
        "uci": None,
        "fen": board.fen(),
        "white_clock": min(first[0], base),
        "black_clock": min(first[1], base),
        "result": "*",
    }
    elapsed = started(game) - t0
    yield elapsed, dict(state)

    for node in game.mainline():
        side = "white_clock" if board.turn else "black_clock"
        clock = int(node.clock())
        # The clock after a move already includes the increment, so thinking time = previous clock + increment - new clock.
        elapsed += max(state[side] + increment - clock, 0)
        state |= {"event": "move", "san": node.san(), "uci": node.move.uci(), "ply": node.ply(), side: clock}
        board.push(node.move)
        state["fen"] = board.fen()
        yield elapsed, dict(state)

    yield elapsed + 1, state | {"event": "end", "result": h["Result"]}


def tournament_events(games):
    t0 = min(started(game) for game in games)
    return sorted((e for game in games for e in game_events(game, t0)), key=lambda e: e[0])


def main():
    from confluent_kafka import Producer

    speed = float(os.environ.get("SPEED", "1"))
    games = read_games(os.environ.get("TOURNAMENT_FILE", BUNDLED))
    events = tournament_events(games)
    print(f"Tournament {events[0][1]['tournament']}: {len(games)} games, {len(events)} events, speed {speed}x")

    producer = Producer({"bootstrap.servers": "kafka:9092", "enable.idempotence": True})
    failed = []

    def on_delivery(error, _):
        if error:
            failed.append(error)

    # Run label: a repeated tournament must not be added to the previous one.
    run = f"{events[0][1]['tournament']} {datetime.now(timezone.utc):%Y-%m-%d %H:%M:%S}"
    begin = time.monotonic()
    for offset, event in events:
        time.sleep(max(0, begin + offset / speed - time.monotonic()))
        event["tournament"] = run
        event["event_time"] = datetime.now(timezone.utc).isoformat()
        producer.produce(
            "tournament.moves" if event["event"] == "move" else "tournament.games",
            key=event["game_id"],
            value=json.dumps(event, ensure_ascii=False),
            on_delivery=on_delivery,
        )
        producer.poll(0)
    if producer.flush(30) or failed:
        raise SystemExit(f"Kafka did not receive all events: {failed[:3]}")


if __name__ == "__main__":
    main()
