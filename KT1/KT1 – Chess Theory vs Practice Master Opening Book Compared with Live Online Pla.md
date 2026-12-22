# KT1 – Chess Theory vs Practice: Master Opening Book Compared with Live Online Play

Nov 20, 2026 · @Papp Tamas

## Domain and motivation

**Domain.** Chess opening theory and online play. Opening theory is the body of move sequences that strong players have refined over decades. It is recorded in large databases of over-the-board (OTB) master games, while millions of games are now played online every day, mostly at fast time controls.

**Core idea.** The project asks one question: *do strong online players follow master theory, and where do they leave it?* A curated "opening book" is computed in batch from historical master games, and it becomes the baseline against which live online games are compared in real time.

**Motivation.**

- Opening preparation is data-driven, but coaches and content creators mostly compare databases by hand and have no live view of what is being played right now.
- The two worlds differ in origin and structure: master games are slow, curated and historical, while online games are fast, numerous and continuous.
- The case fits a big-data architecture. Batch processing parses and replays millions of master games, and stream processing joins a live event flow with the batch-computed baseline.

## Personas

### Persona 1: Luka, club chess coach

**Background.** Luka is 41 and a FIDE-rated club coach. He trains about 25 juniors and adult amateurs (rated roughly 1400–2000) and prepares a new opening lesson every week.

**Interests.** Sound opening repertoires, what strong players actually choose, and keeping lessons current.

**Daily needs.** He builds repertoires from opening books and databases, but compares them by hand. He wants to know which openings are reliable at master level, which are fashionable or declining, and whether what is popular online matches real theory.

**Data of interest.** Master game results by opening, popularity of openings over time, how deep theory goes, and what strong players are playing online right now.

**Main questions.** Which openings do masters score well with? Which are gaining or losing popularity? How long do games stay in known theory? Are strong online players following theory today?

### Persona 2: Sara, chess streamer and commentator

**Background.** Sara is 29 and streams chess to an audience of a few thousand viewers. She commentates live games and produces short videos about openings and notable games.

**Interests.** Storytelling, surprising moments, and finding games worth showing while they are still being played.

**Daily needs.** She needs to pick a game to feature within minutes, and to back her commentary with facts such as "this line has been played in only a few master games" or "this player is on a hot streak".

**Data of interest.** Live games and clocks, players on notable streaks, master-game statistics for context, and rare or novel positions.

**Main questions.** Which live games just left theory or are deep in rare theory? Which games are in time trouble right now? Which players are on unusual streaks? Which players are specialists in a particular opening?

## Datasets

The two datasets come from different sources, have different structures, and are linked by the same domain: opening theory versus live online play.

|  | Primary dataset (batch) | Second dataset (stream) |
| --- | --- | --- |
| Source | Public over-the-board master-game database (candidate: KingBase; alternatives: Caissabase, TWIC archives) | Lichess live API |
| Content | Historical master games: players, Elo, event, date, result, ECO code, full move list | Live move and game events: FEN position, last move, clocks, players, ratings, game status |
| Format | PGN text files (multi-line, semi-structured) | JSON / NDJSON event stream |
| Ingestion | Downloaded once and loaded into the raw zone by an automated job | Continuous consumers: TV feeds per time control, plus a watchlist of top players |
| Size | Must exceed 300 MB (to be confirmed on the unzipped files) | Continuous, low-to-moderate rate |
| Role | Baseline "opening book" and historical statistics | Live behavior compared with the baseline |

**Link between the datasets.** Positions are normalized to a FEN key without move counters. The batch job replays the first plies of each master game and builds an opening-book table (position, number of master games, result statistics, ECO label). Each live move is joined to this table on the same key.

**Checks before KT1 submission.**

- Confirm the unzipped master PGN is larger than 300 MB, or combine several master collections.
- Confirm the licence allows coursework use.
- Confirm the live payload carries FEN and clock values, and check the API's rate limits.

## Project goals

1. Build a data lakehouse with a three-zone medallion architecture (raw, transformation, curated) that holds the master-game PGN files, parsed game tables and the opening book.
2. Parse and replay millions of master games in parallel to produce curated statistics: results by opening and Elo band, popularity trends, and theory depth.
3. Consume live Lichess game events, compare each move with the opening book, and compute live indicators: opening shares, theory depth, time scrambles and streaks.
4. Store the real-time results in an analytical database and present both batch and live results on dashboards for the two personas.
5. Automate ingestion, batch jobs and curated-table builds with an orchestration tool, with every component containerized.

## Batch processing questions (10)

All are answered from the master-game dataset in the lakehouse. Window functions are marked where they apply.

| # | Question | Persona | Technique |
| --- | --- | --- | --- |
| 1 | What are the White win, draw and Black win percentages for each ECO family, split by Elo band (2200–2399, 2400–2599, 2600+)? | Luka | Grouped aggregation |
| 2 | Which opening families gained or lost popularity year over year, measured as share of all games that year? | Luka | Window function (`LAG`) |
| 3 | Which are the 10 most played opening families in each decade, and how stable is that ranking from decade to decade? | Luka | Window function (`RANK`) |
| 4 | How does average game length (in moves) vary by ECO family, result and Elo band? | Both | Aggregation with move-list parsing |
| 5 | How has the draw rate changed over the years (5-year rolling average), and how does it depend on the Elo gap between the players? | Luka | Window function (rolling average) |
| 6 | Which players score best with White and with Black in each opening family (minimum number of games), ranked within the family? | Sara | Window function (`ROW_NUMBER` over partition) |
| 7 | What are the longest consecutive-win streaks of players, ordered by game date? | Sara | Window function (gaps-and-islands) |
| 8 | At which ply do master games typically leave well-known theory, i.e. the last position seen in at least N games, per ECO family? | Luka | Position replay, self-join on the opening book |
| 9 | In which openings do lower-rated players (by 100+ Elo) most often beat higher-rated ones? | Sara | Conditional aggregation |
| 10 | Which events have the highest share of decisive games and the highest average Elo, and how do they rank within each year? | Sara | Window function (`RANK` over year) |

Three of these results will be shown on dashboards: the opening-popularity trend (2), the draw-rate trend (5) and the theory-depth distribution (8).

## Real-time processing questions (5)

Each question is one stream processor over live Lichess events. Most compare live play with the batch-computed opening book.

| # | Question | Persona | Processing |
| --- | --- | --- | --- |
| 1 | Which opening families are being played right now, and how does their share compare with their share among masters? | Luka | Stream–batch join on position; 10-minute tumbling window |
| 2 | How many plies do live games stay inside master theory, by time control? | Luka | Stream–batch join on position; 30-minute tumbling average |
| 3 | Which live games have just left theory at an unusually late ply, and which have the longest runs in theory right now? | Sara | Sliding window with top-N ranking |
| 4 | Which ongoing games are in a time scramble (low clocks) right now? | Sara | Sliding window over clock values per game |
| 5 | Do games that leave theory early end more decisively than games that stay in theory longer? | Both | Stream–stream join of move events and finished-game events with a watermark, then aggregation by theory-depth bucket |

Results are written to an analytical database and shown on a live dashboard. The stream has a low-to-moderate event rate, so window sizes will be tuned after measuring real throughput.
