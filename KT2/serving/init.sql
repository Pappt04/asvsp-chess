-- Uslužni sloj. Rezultate paketnih i tokovskih obrada (KT3) Spark ovde upisuje preko JDBC-a.
CREATE TABLE live_events (
    event       text        NOT NULL,  -- start | move | end
    tournament  text        NOT NULL,
    game_id     text        NOT NULL,
    time_control text       NOT NULL,  -- npr. 180+0
    white       text        NOT NULL,
    black       text        NOT NULL,
    white_elo   int,
    black_elo   int,
    ply         int         NOT NULL,
    san         text,
    uci         text,
    fen         text        NOT NULL,
    white_clock int,                   -- sekunde
    black_clock int,
    result      text        NOT NULL,  -- '*' dok partija traje
    event_time  timestamptz NOT NULL
);
CREATE INDEX ON live_events (game_id, event_time DESC);

-- Trenutno stanje svake table na turniru. Dupli redovi (ponovljen mikro-paket) ne menjaju rezultat.
CREATE VIEW live_board AS
SELECT DISTINCT ON (game_id) *
FROM live_events
ORDER BY game_id, event_time DESC, ply DESC;
