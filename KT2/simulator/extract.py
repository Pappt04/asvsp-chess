"""Izdvaja jedan Lichess arena turnir iz mesečne arhive u tournament.pgn.

    python extract.py 2017-05 --peak 128            # čita mesec direktno sa database.lichess.org
    python extract.py lichess_db_standard_rated_2017-05.pgn.zst --peak 128   # ili preuzet fajl

Čita samo prvih --games partija meseca, ne ceo mesec. Arhiva je poređana po vremenu, a turnir traje oko sat
vremena, pa u prvih 300.000 partija (otprilike prvi dan) ima dovoljno celih turnira.
Bez --tournament bira turnir čiji je najveći broj istovremenih partija najbliži --peak, a nije veći od njega.
"""
import argparse
import re
import subprocess
from collections import defaultdict
from datetime import datetime, timezone

TOURNAMENT = re.compile(r'\[Event ".*tournament https://lichess\.org/tournament/(\w+)"\]')
MONTH = re.compile(r"\d{4}-\d{2}")
URL = "https://database.lichess.org/standard/lichess_db_standard_rated_{}.pgn.zst"
MARGIN = 3600  # turnir koji je počeo pre prozora ili se završava posle njega nije ceo
CLOCK = re.compile(r"%clk (\d+):(\d+):(\d+)")


def games(source, limit):
    """Prvih limit partija meseca (YYYY-MM, sa interneta) ili .pgn.zst fajla, bez raspakivanja na disk."""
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
    """(početak, kraj) partije u sekundama, iz zaglavlja i satova; None ako partija nema satove."""
    moves = next((line for line in reversed(game) if line.strip()), "")
    clocks = [int(h) * 3600 + int(m) * 60 + int(s) for h, m, s in CLOCK.findall(moves)]
    control = header(game, "TimeControl") or "-"
    if len(clocks) < 2 or "+" not in control:
        return None
    initial, increment = map(int, control.split("+"))
    start = datetime.strptime(f'{header(game, "UTCDate")} {header(game, "UTCTime")}', "%Y.%m.%d %H:%M:%S")
    start = start.replace(tzinfo=timezone.utc).timestamp()
    # Svaka strana je potrošila početno vreme minus poslednji sat, plus dodatke koje je dobila.
    used = 2 * initial - clocks[-1] - clocks[-2] + increment * len(clocks)
    return start, start + used


def peak(spans):
    """Najveći broj partija koje su se igrale u istom trenutku."""
    edges = sorted([(s, 1) for s, _ in spans] + [(e, -1) for _, e in spans])
    best = running = 0
    for _, step in edges:
        running += step
        best = max(best, running)
    return best


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("source", help="mesec YYYY-MM ili putanja do .pgn.zst")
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
        # shortcut: turnir je ceo ako mu nijedna partija ne počinje sat vremena od ivice prozora; za duže turnire povećati MARGIN
        whole = {t: s for t, s in spans.items() if min(s)[0] > first + MARGIN and max(s)[0] < last - MARGIN}
        peaks = {t: peak(s) for t, s in whole.items() if peak(s) <= args.peak}
        if not peaks:
            raise SystemExit("Nema celog turnira u prozoru; povećati --games")
        chosen = max(peaks, key=peaks.get)
        print(f"{len(spans)} turnira; izabran {chosen}: {len(spans[chosen])} partija, najviše {peaks[chosen]} istovremeno")

    kept = 0
    with open(args.out, "w", encoding="utf-8") as out:
        for game in games(args.source, args.games):
            found = TOURNAMENT.match(game[0])
            if found and found.group(1) == chosen and span(game):
                out.writelines(game)
                kept += 1
    print(f"{kept} partija upisano u {args.out}")


if __name__ == "__main__":
    main()
