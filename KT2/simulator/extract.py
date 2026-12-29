"""Extracts one Lichess arena tournament from the monthly archive into tournament.pgn.

    python extract.py 2017-05 --peak 128            # reads the month directly from database.lichess.org
    python extract.py lichess_db_standard_rated_2017-05.pgn.zst --peak 128   # or a downloaded file

Reads only the first --games games of the month, not the whole month. The archive is ordered by time and a tournament
lasts about an hour, so the first 300,000 games (roughly the first day) contain enough complete tournaments.
Without --tournament it picks the tournament whose peak number of simultaneous games is closest to --peak, but not above it.
"""
import argparse
import re
import subprocess
from collections import defaultdict
from datetime import datetime, timezone

TOURNAMENT = re.compile(r'\[Event ".*tournament https://lichess\.org/tournament/(\w+)"\]')
MONTH = re.compile(r"\d{4}-\d{2}")
URL = "https://database.lichess.org/standard/lichess_db_standard_rated_{}.pgn.zst"
MARGIN = 3600  # a tournament that began before the window or ends after it is not complete
CLOCK = re.compile(r"%clk (\d+):(\d+):(\d+)")


def games(source, limit):
    """The first `limit` games of a month (YYYY-MM, from the internet) or of a .pgn.zst file, without unpacking to disk."""
    curl = None
    if MONTH.fullmatch(source):
        curl = subprocess.Popen(["curl", "-sfL", URL.format(source)], stdout=subprocess.PIPE)
        zstd = subprocess.Popen(["zstd", "-dc"], stdin=curl.stdout, stdout=subprocess.PIPE, text=True)
    else:
        zstd = subprocess.Popen(["zstd", "-dc", source], stdout=subprocess.PIPE, text=True)
    try:
        game, count = [], 0
        for line in zstd.stdout:
            if line.startswith("[Event ") and game:
                yield game
                game, count = [], count + 1
                if count == limit:
                    return
            game.append(line)
        if game:
            yield game
    finally:
        for process in (zstd, curl):
            if process:
                process.kill()


def header(game, name):
    for line in game:
        if line.startswith(f"[{name} "):
            return line.split('"')[1]
    return None


def span(game):
    """(start, end) of a game in seconds, from the header and the clocks; None if the game has no clocks."""
    moves = next((line for line in reversed(game) if line.strip()), "")
    clocks = [int(h) * 3600 + int(m) * 60 + int(s) for h, m, s in CLOCK.findall(moves)]
    control = header(game, "TimeControl") or "-"
    if len(clocks) < 2 or "+" not in control:
        return None
    initial, increment = map(int, control.split("+"))
    start = datetime.strptime(f'{header(game, "UTCDate")} {header(game, "UTCTime")}', "%Y.%m.%d %H:%M:%S")
    start = start.replace(tzinfo=timezone.utc).timestamp()
    # Each side spent its starting time minus its last clock, plus the increments it received.
    used = 2 * initial - clocks[-1] - clocks[-2] + increment * len(clocks)
    return start, start + used


def peak(spans):
    """The largest number of games played at the same moment."""
    edges = sorted([(s, 1) for s, _ in spans] + [(e, -1) for _, e in spans])
    best = running = 0
    for _, step in edges:
        running += step
        best = max(best, running)
    return best


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("source", help="month YYYY-MM or a path to a .pgn.zst file")
    parser.add_argument("--games", type=int, default=300_000)
    parser.add_argument("--peak", type=int, default=128)
    parser.add_argument("--tournament")
    parser.add_argument("--out", default="tournament.pgn")
    args = parser.parse_args()

    chosen = args.tournament
    if not chosen:
        spans = defaultdict(list)
        first = last = None
        for game in games(args.source, args.games):
            found = TOURNAMENT.match(game[0])
            times = found and span(game)
            if times:
                spans[found.group(1)].append(times)
                first, last = first or times[0], max(last or 0, times[0])
        # shortcut: a tournament is complete if none of its games start within an hour of the window edge; raise MARGIN for longer tournaments
        whole = {t: s for t, s in spans.items() if min(s)[0] > first + MARGIN and max(s)[0] < last - MARGIN}
        peaks = {t: peak(s) for t, s in whole.items() if peak(s) <= args.peak}
        if not peaks:
            raise SystemExit("No complete tournament in the window; raise --games")
        chosen = max(peaks, key=peaks.get)
        print(f"{len(spans)} tournaments; chosen {chosen}: {len(spans[chosen])} games, at most {peaks[chosen]} at the same time")

    kept = 0
    with open(args.out, "w", encoding="utf-8") as out:
        for game in games(args.source, args.games):
            found = TOURNAMENT.match(game[0])
            if found and found.group(1) == chosen and span(game):
                out.writelines(game)
                kept += 1
    print(f"{kept} games written to {args.out}")


if __name__ == "__main__":
    main()
