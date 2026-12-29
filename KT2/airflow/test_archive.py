# docker run --rm --entrypoint python3 -v ./airflow:/t:ro -w /t -e PYTHONPATH=/t/dags chess-airflow:3.3.2 test_archive.py
from archive import blocks, first_games

game = [b'[Event "x"]\n', b"\n", b"1. e4 1-0\n", b"\n"]
assert list(first_games(iter(game * 3), 2)) == game * 2
assert b"".join(blocks(iter(game), size=5)) == b"".join(game)
try:
    list(first_games(iter(game * 2), 2))
except ValueError:
    pass
else:
    raise AssertionError("an interrupted source must raise an error")
print("OK")
