"""Izrazi koje dele paketna obrada i obrada toka: spajanje ima smisla samo ako ih obe računaju isto."""

BOOK_PLIES = 40  # otvaranja se posmatraju do 20. poteza

BASE = "CAST(split(time_control, '\\\\+')[0] AS INT)"
INCREMENT = "CAST(split(time_control, '\\\\+')[1] AS INT)"

# Lichess podela: procenjeno trajanje partije je osnovno vreme + 40 dodataka.
TIME_CLASS = """CASE WHEN base_seconds + 40 * increment_seconds < 180 THEN 'bullet'
                     WHEN base_seconds + 40 * increment_seconds < 480 THEN 'blitz'
                     WHEN base_seconds + 40 * increment_seconds < 1500 THEN 'rapid'
                     WHEN base_seconds IS NOT NULL THEN 'classical' END"""

def rating_band(elo):
    """Grupa od po 200 poena; ista podela je u board/server.py i metabase/coach.py."""
    middle = " ".join(f"WHEN {elo} < {low + 200} THEN '{low}-{low + 199}'" for low in range(1200, 2200, 200))
    return f"CASE WHEN {elo} < 1200 THEN 'Under 1200' {middle} WHEN {elo} >= 2200 THEN '2200 and over' END"


# Desetina preostalog vremena, 0–9. Sa dodacima sat može da pređe početno vreme, zato least.
CLOCK_BUCKET = "CAST(least(floor(10 * clock_seconds / base_seconds), 9) AS INT)"

# Razlika materijala iz ugla igrača koji je odigrao potez, ograničena na ±9 (dama).
MATERIAL_DIFF = """greatest(-9, least(9, CASE WHEN ply % 2 = 1 THEN white_material - black_material
                                              ELSE black_material - white_material END))"""
