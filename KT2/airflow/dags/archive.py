"""Prenos mesečne Lichess arhive u sirovu zonu, bez međukoraka na lokalnom disku."""
import io

import requests
import zstandard
from airflow.sdk import Asset

# Po jedan mesec godišnje, zbog pitanja o promenama iz godine u godinu. Satovi postoje u arhivi od aprila 2017.
MONTHS = [f"{year}-01" for year in range(2018, 2027)]
ARCHIVE = Asset("lichess_archive")

SOURCE = "https://database.lichess.org/standard/lichess_db_standard_rated_{month}.pgn.zst"
WEBHDFS = "http://namenode:9870/webhdfs/v1"


def first_games(lines, limit):
    """Linije prvih `limit` celih partija; greška ako ih izvor nema toliko (npr. prekinut prenos)."""
    games = 0
    for line in lines:
        if line.startswith(b"[Event "):
            if games == limit:
                return
            games += 1
        yield line
    raise ValueError(f"izvor ima samo {games} partija, traženo {limit}")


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
        print(f"{month} je već učitan")
        return
    hdfs("PUT", folder, "MKDIRS").raise_for_status()
    # Spark preskače fajlove koji počinju sa "_"; preimenovanje tek na kraju krije prekinut prenos.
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
        raise RuntimeError(f"preimenovanje nije uspelo: {part}")


def archive_bytes():
    summary = hdfs("GET", "/lake/raw/lichess_archive", "GETCONTENTSUMMARY")
    summary.raise_for_status()
    return summary.json()["ContentSummary"]["length"]
