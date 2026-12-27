-- Jedan PostgreSQL server. Ova skripta se izvršava u bazi serving; druge dve baze pune sami alati.
CREATE DATABASE airflow;
CREATE DATABASE metabase;

-- Uslužni sloj, tok (piše spark/jobs/stream.py). Tabele paketnih pitanja q01–q10 pravi spark/jobs/questions.py.
-- Primarni ključevi omogućavaju upsert, pa ponovljen mikro-paket ne menja rezultat.
CREATE TABLE live_events (
    event        text        NOT NULL,  -- start | move | end
    tournament   text        NOT NULL,  -- oznaka turnira i vreme pokretanja simulacije
    game_id      text        NOT NULL,
    time_control text        NOT NULL,  -- npr. 600+0
    white        text        NOT NULL,
    black        text        NOT NULL,
    white_elo    int,
    black_elo    int,
    ply          int         NOT NULL,
    san          text,
    uci          text,
    fen          text        NOT NULL,
    white_clock  int,                   -- sekunde
    black_clock  int,
    result       text        NOT NULL,  -- '*' dok partija traje
    event_time   timestamptz NOT NULL,
    PRIMARY KEY (tournament, game_id, event, ply)
);
CREATE INDEX ON live_events (event_time DESC);

-- Pitanje 1: vremenska nužda, klizni prozor
CREATE TABLE live_time_pressure (
    window_start timestamptz, window_end timestamptz, tournament text, player text, game_id text, low_time boolean,
    moves bigint, captures bigint, checks bigint, clock_from int, clock_to int, increment int,
    PRIMARY KEY (tournament, window_start, player, game_id, low_time)
);
-- Pitanje 2: lovci ili skakači
CREATE TABLE live_minor_pieces (
    tournament text, player text, moves bigint, bishop_moves bigint, knight_moves bigint, bishop_pair_moves bigint,
    PRIMARY KEY (tournament, player)
);
-- Pitanje 3: figure po boji, uzastopni prozori
CREATE TABLE live_pieces (
    window_start timestamptz, window_end timestamptz, tournament text, player text, color text, piece text, moves bigint,
    PRIMARY KEY (tournament, window_start, player, color, piece)
);
-- Pitanje 4: praktične šanse, spajanje toka sa win_odds
CREATE TABLE live_chances (
    tournament text, game_id text, color text, player text, ply int, clock_seconds int, material_diff int,
    history_games bigint, win_pct float, draw_pct float, loss_pct float, event_time timestamptz,
    PRIMARY KEY (tournament, game_id, color)
);
-- Pitanje 5: repertoar, spajanje poteza sa opening_book i sa krajem partije
CREATE TABLE live_repertoire (
    tournament text, game_id text, white text, black text, result text,
    eco text, opening text, family text, book_ply int, ended timestamptz,
    PRIMARY KEY (tournament, game_id)
);

-- Kontrolne table prikazuju samo poslednje pokretanje simulacije.
CREATE VIEW latest_run AS SELECT tournament FROM live_events ORDER BY event_time DESC LIMIT 1;

CREATE VIEW live_board AS
SELECT DISTINCT ON (game_id) *
FROM live_events
WHERE tournament = (SELECT tournament FROM latest_run)
ORDER BY game_id, (event = 'end') DESC, ply DESC;

CREATE VIEW player_time_pressure AS
SELECT window_start, window_end, player, low_time, sum(moves) AS moves,
       -- vreme razmišljanja = potrošeno na satu + dobijeni dodaci, za poteze posle prvog u prozoru
       round(sum(clock_from - clock_to + increment * (moves - 1)) / nullif(sum(moves - 1), 0), 1) AS seconds_per_move,
       round(100.0 * sum(captures) / sum(moves), 1) AS capture_pct,
       round(100.0 * sum(checks) / sum(moves), 1) AS check_pct
FROM live_time_pressure
WHERE tournament = (SELECT tournament FROM latest_run)
GROUP BY window_start, window_end, player, low_time;

CREATE VIEW player_repertoire AS
SELECT player, color, eco, family, count(*) AS games, round(100 * avg(score), 1) AS score_pct
FROM (
    SELECT white AS player, 'white' AS color, eco, family,
           CASE result WHEN '1-0' THEN 1 WHEN '0-1' THEN 0 ELSE 0.5 END AS score
    FROM live_repertoire WHERE tournament = (SELECT tournament FROM latest_run)
    UNION ALL
    SELECT black, 'black', eco, family,
           CASE result WHEN '0-1' THEN 1 WHEN '1-0' THEN 0 ELSE 0.5 END
    FROM live_repertoire WHERE tournament = (SELECT tournament FROM latest_run)
) sides
GROUP BY player, color, eco, family;

-- Partije u toku, najzanimljivije prve: kratak sat, velika razlika u materijalu, visok rejting. Koriste je tabla i Metabase.
CREATE VIEW games_to_watch AS
WITH g AS (
    SELECT tournament, game_id, white, black, coalesce(white_elo, 0) AS white_elo, coalesce(black_elo, 0) AS black_elo, ply,
           white_clock, black_clock, split_part(time_control, '+', 1)::int AS base, split_part(fen, ' ', 1) AS b
    FROM live_board WHERE result = '*' AND ply > 1 AND white_clock IS NOT NULL AND black_clock IS NOT NULL
), m AS (  -- materijal u pešacima, beli minus crni: razlika broja figura, pa vrednost 1, 3, 5, 9
    SELECT *, length(replace(b, 'p', '')) - length(replace(b, 'P', ''))
        + 3 * (length(replace(b, 'n', '')) - length(replace(b, 'N', '')) + length(replace(b, 'b', '')) - length(replace(b, 'B', '')))
        + 5 * (length(replace(b, 'r', '')) - length(replace(b, 'R', '')))
        + 9 * (length(replace(b, 'q', '')) - length(replace(b, 'Q', ''))) AS material
    FROM g
), s AS (
    SELECT *, least(white_clock, black_clock) AS low, white_clock <= black_clock AS white_is_low,
           CASE WHEN abs(material) >= 9 THEN 'a queen' WHEN abs(material) >= 5 THEN 'a rook' WHEN abs(material) >= 3 THEN 'a piece' END AS lead,
           CASE WHEN material > 0 THEN white ELSE black END AS leader, abs(white_clock - black_clock) AS gap,
           white_elo + black_elo = max(white_elo + black_elo) OVER () AS top
    FROM m
)
SELECT s.tournament, s.game_id, white, black, white_elo, black_elo, (s.ply + 1) / 2 AS move, white_clock, black_clock, material, low,
       CASE WHEN white_is_low THEN white ELSE black END AS low_player, lead, leader, c.history_games, c.win_pct, c.loss_pct,
       CASE WHEN low < 0.1 * base THEN CASE WHEN white_is_low THEN white ELSE black END || ' has ' || low / 60 || ':' || lpad((low % 60)::text, 2, '0') || ' left'
            WHEN lead IS NOT NULL AND (material > 0) = white_is_low AND gap > 0
                 THEN leader || ' is ' || lead || ' up but has ' || gap / 60 || ':' || lpad((gap % 60)::text, 2, '0') || ' less'
            WHEN lead IS NOT NULL THEN leader || ' is ' || lead || ' up'
            WHEN top THEN 'Highest rated game'
            WHEN material = 0 THEN 'Even material'
            ELSE leader || ' is ' || abs(material) || CASE WHEN abs(material) = 1 THEN ' pawn' ELSE ' pawns' END || ' up' END AS why,
       CASE WHEN low < 0.1 * base THEN 50 ELSE 0 END + CASE WHEN lead IS NULL THEN 10 WHEN (material > 0) = white_is_low THEN 30 ELSE 0 END  -- trka sata i materijala
           + (white_elo + black_elo - 3000) / 20.0 AS excitement
FROM s LEFT JOIN live_chances c ON c.tournament = s.tournament AND c.game_id = s.game_id
     AND c.color = CASE WHEN white_is_low THEN 'white' ELSE 'black' END;  -- šanse igrača sa manje vremena
