"""Expressions shared by batch and stream processing: the join only makes sense if both compute them the same way."""

BOOK_PLIES = 40  # openings are followed up to move 20

BASE = "CAST(split(time_control, '\\\\+')[0] AS INT)"
INCREMENT = "CAST(split(time_control, '\\\\+')[1] AS INT)"

# The Lichess split: the estimated length of a game is the starting time + 40 increments.
TIME_CLASS = """CASE WHEN base_seconds + 40 * increment_seconds < 180 THEN 'bullet'
                     WHEN base_seconds + 40 * increment_seconds < 480 THEN 'blitz'
                     WHEN base_seconds + 40 * increment_seconds < 1500 THEN 'rapid'
                     WHEN base_seconds IS NOT NULL THEN 'classical' END"""

def rating_band(elo):
    """Groups of 200 points; board/server.py and metabase/coach.py use the same split."""
    middle = " ".join(f"WHEN {elo} < {low + 200} THEN '{low}-{low + 199}'" for low in range(1200, 2200, 200))
    return f"CASE WHEN {elo} < 1200 THEN 'Under 1200' {middle} WHEN {elo} >= 2200 THEN '2200 and over' END"


# Tenth of the remaining time, 0-9. With increments the clock can exceed the starting time, hence least.
CLOCK_BUCKET = "CAST(least(floor(10 * clock_seconds / base_seconds), 9) AS INT)"

# Material difference from the side of the player who made the move, limited to ±9 (a queen).
MATERIAL_DIFF = """greatest(-9, least(9, CASE WHEN ply % 2 = 1 THEN white_material - black_material
                                              ELSE black_material - white_material END))"""
