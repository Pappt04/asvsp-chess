"""Transfer of the monthly Lichess archive to the raw zone, with no intermediate copy on the local disk."""
import io
import re
from pathlib import Path

import requests
import zstandard
from airflow.sdk import Asset

# One month per year, for the questions about changes from year to year. The archive has clocks since April 2017.
MONTHS = [f"{year}-01" for year in range(2018, 2027)]
ARCHIVE = Asset("lichess_archive")
CURATED = Asset("curated")  # batch processing finished

SOURCE = "https://database.lichess.org/standard/lichess_db_standard_rated_{month}.pgn.zst"
WEBHDFS = "http://namenode:9870/webhdfs/v1"


def first_games(lines, limit):
    """Lines of the first `limit` complete games; an error if the source does not have that many (e.g. an interrupted transfer)."""
    games = 0
    for line in lines:
        if line.startswith(b"[Event "):
            if games == limit:
                return
            games += 1
        yield line
    raise ValueError(f"the source has only {games} games, requested {limit}")


def blocks(lines, size=1 << 20):
    buffer = bytearray()
    for line in lines:
        buffer += line
        if len(buffer) >= size:
            yield bytes(buffer)
            buffer.clear()
    yield bytes(buffer)


def hdfs(method, path, op, **params):
    return requests.request(
        method, WEBHDFS + path, params={"op": op, "user.name": "airflow", **params}, timeout=60
    )


def load_month(month, limit):
    folder = f"/lake/raw/lichess_archive/month={month}"
    if hdfs("GET", f"{folder}/games.pgn", "GETFILESTATUS").ok:
        print(f"{month} is already loaded")
        return
    hdfs("PUT", folder, "MKDIRS").raise_for_status()
    # Spark skips files that start with "_"; renaming only at the end hides an interrupted transfer.
    part = f"{folder}/_games.pgn"
    upload = hdfs("PUT", part, "CREATE", overwrite="true", noredirect="true")
    upload.raise_for_status()
    with requests.get(SOURCE.format(month=month), stream=True, timeout=60) as archive:
        archive.raise_for_status()
        pgn = zstandard.ZstdDecompressor(max_window_size=2**31).stream_reader(
            archive.raw, read_across_frames=True
        )
        lines = first_games(io.BufferedReader(pgn), limit)
        requests.put(upload.json()["Location"], data=blocks(lines), timeout=600).raise_for_status()
    renamed = hdfs("PUT", part, "RENAME", destination=f"{folder}/games.pgn")
    renamed.raise_for_status()
    if not renamed.json()["boolean"]:
        raise RuntimeError(f"renaming failed: {part}")


def load_players(folder="/players"):
    """Exports from Lichess (Export games) -> raw zone; lichess_Papp04_2026-12-24.pgn becomes Papp04.pgn."""
    names = []
    # iterdir, not glob: glob says nothing about a folder it may not read. A newer date sorts later, so it replaces the older export.
    for path in sorted(p for p in Path(folder).iterdir() if p.suffix == ".pgn"):
        name = re.sub(r"^lichess_(.+)_\d{4}-\d\d-\d\d$", r"\1", path.stem)
        if not re.fullmatch(r"[\w-]+", name):
            raise ValueError(f"the file name is not a player name: {path.name}")
        upload = hdfs("PUT", f"/lake/raw/lichess_players/{name}.pgn", "CREATE", overwrite="true", noredirect="true")
        upload.raise_for_status()
        with path.open("rb") as file:
            requests.put(upload.json()["Location"], data=file, timeout=600).raise_for_status()
        if name not in names:
            names.append(name)
    return names


def archive_bytes():
    summary = hdfs("GET", "/lake/raw/lichess_archive", "GETCONTENTSUMMARY")
    summary.raise_for_status()
    return summary.json()["ContentSummary"]["length"]
