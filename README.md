# Chess openings: history and live play

Project for the course Architecture of Big Data Systems (ASVSP) · Papp Tamas · E2 25-2026

The system compares two things: what an **archive of about 900,000 online games** says about openings and winning chances, and what is actually happening in a **tournament where all games are followed at the same time**.

KT1, KT2 and KT3 are the three checkpoints of the project: specification, architecture and final defense.

**Contents:** [Changes since KT1](#1-what-changed-since-kt1) · [Design session](#2-architecture-design-session-ads) · [Choice of architecture](#3-choice-of-architecture) · [Diagram](#4-system-diagram) · [Components](#5-components-and-their-roles) · [Storage](#6-data-lakehouse) · [Batch path](#7-batch-path) · [Tournament stream](#8-tournament-stream) · [Running it](#9-running-it) · [What is done](#10-what-is-done)

---

## 1. What changed since KT1

| | KT1 | KT2 |
|---|---|---|
| **Second dataset** | Lichess TV and the games of followed players | A whole **Lichess arena tournament** |
| **What is followed** | Individual games | All games of the tournament, many of them at once |
| **How it arrives** | Connecting to live games | Simulation: moves arrive at the pace of the real clocks, sped up |

With a simulation the same tournament can be repeated at the defense, without waiting for one to be played somewhere. The questions from KT1 stay the same, but are now asked for **every participant of the tournament**.

Both datasets come from the Lichess open database. The history consists of the January archives from 2018 to 2026, and the stream is one arena tournament from a month that is not loaded into the history.

---

## 2. Architecture design session (ADS)

The session follows the procedure from the lectures: first the questions and their consequences for the architecture, and only then the technologies. The personas act as the stakeholders.

> The full questionnaire from the lecture *01 ASVSP Uvod* (slides 108–116), with all questions Q1.1–Q4.5, the discovery phase, the whiteboard result and the links between decisions [D1]–[D12] and the diagram, is in [submission/design_sessions.pdf](KT2/submission/design_sessions.pdf). This is a shorter version.

### Who needs what

| Persona | Current problem | Main goal |
|---|---|---|
| 🎓 **Coach** | Compares databases and opening books by hand | Reliable historical statistics by opening and rating |
| 🎥 **Streamer** | Has no facts about a player while the game is running | Data on the screen a few seconds after a move |

### Questionnaire

**Project scope**

| Question | Answer | Consequence for the architecture |
|---|---|---|
| Cloud? | No, a single computer | Everything in Docker containers |
| New architecture or migration? | New | No transition from an old solution |
| Skills? | The tools from the lab exercises | HDFS, Spark, Kafka, Airflow and Metabase |
| Budget? | Zero, 16 GB of RAM | Open source and a small number of nodes |
| Deadline? | KT3, the January–February exam period | One tool for both kinds of processing |
| Open source and *preview* products? | Yes / no | Only stable, pinned versions |

**Data**

| Question | Answer | Consequence for the architecture |
|---|---|---|
| Non-relational data? | Yes, PGN text and JSON | **A data lake is needed** |
| How much data? | About 2 GB, with room to grow | Partitioning by month |
| Are there streams? | Yes, the moves of the tournament | **Kafka and stream processing are needed** |
| How much is imported daily? | The archive once, the tournament tens of thousands of events | One Kafka broker is enough |
| Where are the sources? | On the internet | Ingestion over HTTP |
| Is moving the data a problem? | Yes, the monthly files are tens of GB | The transfer stops after *N* games |

**Usage**

| Question | Answer | Consequence for the architecture |
|---|---|---|
| Dashboards or ad hoc queries? | Dashboards | **Finished results in a relational database** |
| Batch or interactive queries? | Heavy batch, light interactive | Spark computes, PostgreSQL serves |
| How fast? | Tournament: seconds. History: minutes | A separate path for real-time data |
| Machine learning? | No | No extra components |
| Number of users? | One or two | No replication of the serving layer |
| User skills? | Not technical people | A BI tool instead of SQL |

**Requirements and constraints**

| Question | Answer | Consequence for the architecture |
|---|---|---|
| High availability? | No | One *namenode* and one broker |
| Recovery from failure? | The archive is downloaded again, the tournament is repeated | Two HDFS copies, no backups |
| 24/7 access? | No, only while in use | The cluster is started when needed |
| Security and personal data? | Public names and ratings | Ports reachable only from `localhost` |
| Master data (MDM)? | No | Players from the two sources are not joined by name |
| Current challenges: performance, scaling, storage, concurrency, query time? | The archive is too large to process by hand, and queries over the whole PGN take too long | Parallel processing (Spark), partitioning by month, finished results for the dashboards |

### Conclusion of the session

**Three answers narrow the choice the most:** raw text and JSON need a lake, live moves need stream processing, and joining the stream with history needs both kinds of processing to read the same tables.

**Questions without a certain answer, and who can give it:**

| Question | Who answers |
|---|---|
| How quickly must the streamer get the data? The estimate is a few seconds. | The streamer, after a trial on a tournament |
| How many simultaneous users are there at the peak? | The streamer, based on the number of people working on the broadcast |
| Do history and stream count as different sources, since both come from the Lichess open database? | Approved by the professor: both datasets are accepted (PGN files and a JSON stream) |
| Is a sample of 100,000 games per month enough? | The coach, after the first results |

**Topics for later:**

- Do chances computed from games of all time controls hold for tournament games? This is why the **share of remaining time** is compared, not the number of seconds. Even so, the result is read with care.

---

## 3. Choice of architecture

> **Data organisation:** a data lakehouse with the medallion architecture
> **Processing pattern:** Lambda

| Option | Decision | Why |
|---|:---:|---|
| Relational warehouse | ❌ | Needs a schema before writing, and the sources are PGN and JSON |
| Plain data lake | ❌ | No transactions, while stream and batch jobs run at the same time |
| **Data lakehouse** | ✅ | Raw files and reliable tables in one place |
| Modern data warehouse (MDW) | ❌ | A lake and a warehouse are two systems to maintain |
| Data mesh | ❌ | Solves a problem of many teams and domains, and here there is one |

**Why Lambda and not Kappa?** Kappa treats everything as a stream and replays history from a log. The archive, however, is a set of static files, so sending it through Kafka would only add a step. The known drawback of Lambda, the same logic written twice, is small here: the batch layer computes the history, and the speed layer only **reads** it.

| Layer of the Lambda architecture | In this system |
|---|---|
| Batch layer | Spark jobs over the archive |
| Speed layer | Spark Structured Streaming over the moves |
| Serving layer | The PostgreSQL database `serving` |

---

## 4. System diagram

Diagram of the current state (KT3): [docs/architecture_kt3.png](docs/architecture_kt3.png).

```mermaid
flowchart TB
    A["🗃️ <b>Lichess archive</b><br/>history, PGN files"]
    B["🏆 <b>Lichess arena tournament</b>"]

    AF["<b>Airflow</b><br/>ingestion and scheduling"]
    SIM["<b>Tournament simulator</b><br/>many games at once"]
    K["<b>Kafka</b><br/>tournament.moves<br/>tournament.games"]

    subgraph LAKE["🗄️ Data lakehouse: HDFS + Delta Lake"]
        R["🥉 <b>Raw zone</b>"]
        T["🥈 <b>Transformation zone</b>"]
        C["🥇 <b>Curated zone</b>"]
        R -- "Spark" --> T
        T -- "Spark" --> C
    end

    SS["⚡ <b>Spark Structured Streaming</b><br/>stream processing"]
    PG[("<b>PostgreSQL</b><br/>serving database")]
    MB["📊 <b>Metabase</b><br/>coach and streamer"]

    A --> AF --> R
    B --> SIM --> K --> SS
    SS -- "raw messages" --> R
    C -. "join of the stream<br/>with history" .-> SS
    C -- "history" --> PG
    SS -- "tournament" --> PG
    PG --> MB

    classDef batch fill:#dbeafe,stroke:#2f5d8a,color:#1b2a3a
    classDef stream fill:#ffedd5,stroke:#c2410c,color:#1b2a3a
    classDef serve fill:#dcfce7,stroke:#15803d,color:#1b2a3a
    class A,AF,R,T,C batch
    class B,SIM,K,SS stream
    class PG,MB serve
    style LAKE fill:transparent,stroke:#2f5d8a
```

🟦 **History** takes the slower path but processes everything. 🟧 **The tournament** brings little data, but the result arrives within seconds. 🟩 The user sees both. The paths meet at the dashed line, where a position from the tournament is looked up in the opening book.

---

## 5. Components and their roles

The versions are the same as in the lab exercises.

| Component | Docker image | Role | Why this one |
|---|---|---|---|
| **HDFS** | `apache/hadoop:3.5.0` | Stores all three zones | Splits large files into blocks that Spark reads in parallel |
| **Delta Lake** | a library in the Spark image | Transactions and a schema over Parquet files | Stream and batch jobs can safely work on the same tables |
| **Spark** | `apache/spark:4.2.0-java17` | Batch and stream processing | One tool and one API for both layers |
| **Kafka** | `apache/kafka:4.1.1` | Receives the moves and keeps their order within a game | Separates the simulator from the processing, so messages survive an outage |
| **Kafka UI** | `provectuslabs/kafka-ui:v0.7.2` | View of topics and messages | The stream is visible without the command line |
| **Simulator** | `python:3.11-slim-bullseye` | Plays the tournament games as if they were live | A repeatable stream |
| **Airflow** | `apache/airflow:3.3.2-python3.10` | Starts ingestion and the batch jobs | Ordering, retries and an overview of the runs |
| **PostgreSQL** | `postgres:17.7` | The serving database `serving`; the metadata databases of Airflow and Metabase are on the same server | The results are small and aggregated, and Metabase supports it directly |
| **Metabase** | `metabase/metabase:v0.65.2.2` | Dashboards for both personas | Needs no knowledge of SQL |
| **Theme** (`metabase-theme`) | `nginx:1.29-alpine` | Proxy in front of Metabase that adds `theme.css` | The free version of Metabase has no appearance settings |
| **Board** (`board`) | `chess-board` | Display of live games and exploration of openings, embedded in the dashboards | Metabase cannot show a chess board; the service only reads the `serving` database |

<details>
<summary><b>What was left out or simplified compared with the lab exercises</b></summary>

| In the exercises | Here | Reason |
|---|---|---|
| Hive and Hue | Not used | Delta tables keep their own schema, and Spark runs the queries |
| YARN | Spark Standalone | Spark is the only user of the cluster |
| Two Kafka brokers | One | Tens of thousands of messages per tournament, a low rate |
| Airflow with Celery and Redis | `airflow standalone` | A single computer has no remote workers |

</details>

---

## 6. Data lakehouse

```text
hdfs://namenode:9000/lake
├── raw/                        🥉 data exactly as it arrived
│   ├── lichess_archive/month=2018-01/games.pgn
│   └── tournament_events/
├── transformed/                🥈 cleaned and typed
│   ├── games/                  (partition: month)
│   └── moves/                  (partition: month)
├── curated/                    🥇 ready to use
│   ├── opening_book/
│   └── win_odds/
└── _checkpoints/               how far stream processing has got
```

| Zone | Rule | Table | One row is |
|---|---|---|---|
| 🥉 **Raw** | Only appended to, nothing is changed | `lichess_archive` | a line of PGN text |
| | | `tournament_events` | a Kafka message, with its partition and offset |
| 🥈 **Transformation** | Can always be recomputed from raw | `games` | a game: players, ratings, ECO, result |
| | | `moves` | a move: position, clock, material |
| 🥇 **Curated** | Shaped by the questions | `opening_book` | a position: number of games and outcomes |
| | | `win_odds` | time and material: number of wins, draws and losses |

The answers to the ten batch questions are also tables in the curated zone (`q01_results_by_opening` to `q10_clock_and_material`), with copies in PostgreSQL.

### The key that connects the two worlds

The same position is recognised by the first four fields of the FEN record. The move counters are removed, because the same position can be reached in different ways.

```text
FEN:            r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 2 3
position_key:   r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq -
```

---

## 7. Batch path

```mermaid
flowchart LR
    S(["🕐 Airflow DAG<br/>raw_ingestion"]) --> A["Create the<br/>Delta tables"]
    A --> B["Load 9 months<br/>at most 3 at a time"]
    B --> C{"More than<br/>300 MB?"}
    C -- yes --> D(["✅ Raw zone ready"])
    C -- no --> E(["❌ The DAG reports an error"])
```

- **Manual start.** The DAG is started with a button in Airflow, so bringing the system up does not load any data (as required at the KT2 defense).
- **Which data.** January of every year from 2018 to 2026, 100,000 games each, about 2 GB in total. The archive has clock times only since April 2017, so it does not go further back.
- **No local copies.** The file is decompressed on the fly, written to HDFS and cut off after the given number of games.
- **Safe to repeat.** A file gets its final name only once it is complete. Months already loaded are skipped.

When the archive is loaded, Airflow starts the second DAG, `batch_processing`, by itself, and once that has built all its tables, the third one, `player_analysis` (section 9):

| Task | Job | Result |
|---|---|---|
| `transform` (9 times) | `transform.py` | The PGN of one month becomes rows in the tables `games` and `moves`. Every game is replayed with the `chess` library, and the job checks that the number of moves matches in both tables |
| `curated` | `curated.py` | `opening_book` and `win_odds`, the two tables the stream is joined with |
| `questions` (10 times) | `questions.py` | One table per question, in the curated zone and in PostgreSQL |
| `questions` (2 more times) | `questions.py` | `opening_variations` (variations inside an opening) and `next_moves` (what was played in a position and with what outcome), for the board |

Processing is repeatable: the same data gives the same results. For this reason rankings have an extra criterion for ties, and the memory of the Stockfish engine is cleared before every position.

> ⚠️ **Limitation:** the first 100,000 games of a month are not a random sample but the start of the first day of the month. The sample is enlarged with the `GAMES_PER_MONTH` variable.

### Batch questions and window functions

**8 of the 10 questions** use analytical window functions. In **5** of them (⭐) the window function is not the last step: another window function or a join is applied to its result.

| # | Question | Window function | How |
|:---:|---|---|---|
| 1 | Percentage of wins, draws and losses by ECO family and rating group | `RANK` | Families are ranked by White's score within the rating group |
| 2 ⭐ | Which opening families gain or lose popularity from year to year? | `SUM OVER`, then `LAG` | Share of the family in the year, then the change from the previous year |
| 3 ⭐ | The ten most played families by year and the stability of the ranking | `DENSE_RANK`, then `LAG` | Rank in the year, then how far it moved from the previous year |
| 4 | Average game length by ECO family, result and rating group | none | Plain aggregation |
| 5 | Share of draws over the years and how it depends on the rating difference | `AVG OVER` | Three-year moving average, by rating-difference group |
| 6 | Players with the best score with White and with Black by opening family | `ROW_NUMBER` | The top ten by family and colour, by the lower bound of the Wilson interval, so a small number of games gives no advantage |
| 7 ⭐ | The longest streaks of consecutive wins | `ROW_NUMBER`, difference of two sequences | "Islands": every winning streak gets its own label, then its length is measured |
| 8 ⭐ | At which ply do games leave known theory? | `COUNT OVER`, then `MAX OVER` | Number of games with the same position, then the last ply above the threshold *N* |
| 9 | Openings in which the weaker player wins most often | none | Conditional aggregation |
| 10 ⭐ | Outcome of the game by remaining time and material, per time control | `LAG`, then `NTILE` | Time spent per move, then the remaining time split into deciles |

The theory threshold *N* (question 8) is 50 games.

**Rating groups.** The result of every question is computed separately for each rating group (below 1200, then in steps of 200 points, and 2200 and over) and for all players together, in the column `rating_band`. A player therefore sees what their peers play, not only the average of the whole archive. The coach chooses the group with a filter on the "Coach: opening history" dashboard, and the board follows it on the *Explore* tab.

---

## 8. Tournament stream

```mermaid
sequenceDiagram
    participant S as Simulator
    participant K as Kafka
    participant P as Spark Streaming
    participant H as HDFS
    participant D as PostgreSQL

    Note over S: reads tournament.pgn
    loop all games of the tournament, many at once
        S->>K: start of the game
        S->>K: moves, at the pace of the real clocks
        S->>K: end of the game and the result
    end
    P->>K: read new messages
    P->>H: raw messages, every 30 s
    P->>D: state of the boards, every 2 s
```

**How time passes.** Every game starts at its real moment. From the recorded clock times the simulator works out how long the player was thinking and waits that long before sending the move, divided by the speed. An arena player may halve their time before the first move (*berserk*), and this does not count as thinking. With the default `SPEED=1` the tournament lasts as long as it did in reality, and with `SPEED=60` it is sixty times shorter.

**Where the tournament comes from.** It is stored in `simulator/tournament.pgn`. The script `extract.py` took it out of a monthly Lichess archive, so the simulator does not need the internet.

| Kafka topic | Events | Partitions | Key |
|---|---|:---:|---|
| `tournament.moves` | moves | 4 | `game_id` |
| `tournament.games` | start and end of a game | 4 | `game_id` |

The key `game_id` sends all moves of a game to the same partition, so their order is preserved.

<details>
<summary><b>Example message</b></summary>

The fourth ply of a game:

```json
{
  "event": "move",
  "tournament": "<tournament id> 2026-12-18 10:00:00",
  "game_id": "<game id>",
  "time_control": "600+0",
  "white": "white_player",
  "black": "black_player",
  "white_elo": 1497,
  "black_elo": 1511,
  "ply": 4,
  "san": "c5",
  "uci": "c7c5",
  "fen": "rnbqkbnr/pp1p1ppp/4p3/2p5/2PP4/8/PP2PPPP/RNBQKBNR w KQkq - 0 3",
  "white_clock": 595,
  "black_clock": 600,
  "result": "*",
  "event_time": "2026-12-18T10:00:00+00:00"
}
```

</details>

### Five stream processors (`stream.py`)

| # | Question, for every participant | Processing | Table |
|:---:|---|---|---|
| 1 | How do they play in time trouble? | Sliding window of 5 minutes every minute: time per move, captures and checks, separately below 10% of the time | `live_time_pressure` |
| 2 | Do they prefer bishops or knights? | Aggregation of bishop and knight moves, and of moves made with both bishops on the board | `live_minor_pieces` |
| 3 | Which pieces do they use most? | Aggregation by piece and colour, in consecutive windows of 5 minutes | `live_pieces` |
| 4 | What are their chances with this time and material? | Join of the stream with history, table `win_odds` | `live_chances` |
| 5 | What is their opening repertoire? | Join of the stream with history (`opening_book`), then a join of two streams: moves and ends of games | `live_repertoire` |

Results are written as an *upsert* by primary key, so a repeated micro-batch does not change the result. Every run of the simulator has its own label, and the dashboard shows the latest one.

> **Note:** windows are measured by the time a message was sent. With `SPEED=10` a 5-minute window covers 50 minutes of the tournament.

---

## 9. Running it

You need Docker with the Compose plugin, about 10 GB of free memory and about 20 GB of disk space.

```bash
cd KT2
cp .env.example .env                    # fill in the two passwords
docker compose up -d --build             # the whole system, without loading data
# history: Airflow → DAG raw_ingestion → Trigger; processing then starts by itself
python3 metabase/setup.py                # account and dashboards, after batch processing
docker compose up -d --build stream simulator   # stream processing and start of the tournament, after batch processing
# faster: SPEED=10 docker compose up -d --build stream simulator
docker compose down                      # shutdown, the data stays
```

| Tool | Address | What it shows |
|---|---|---|
| Airflow | <http://localhost:8080> | Loading of the archive |
| HDFS | <http://localhost:9870> | Files by zone |
| Spark | <http://localhost:8000> | Cluster and jobs |
| Spark Streaming | <http://localhost:4040> | Stream processing |
| Kafka UI | <http://localhost:8092> | Moves as they arrive |
| Metabase | <http://localhost:3000> | Dashboards |
| Board | <http://localhost:8090> | Live games and openings |

**Metabase:** `metabase/setup.py` creates the account `admin@chess.local` (the password is `METABASE_PASSWORD` from the `.env` file), the connection to the `serving` database and four dashboards. The first, "Chess: start here", opens as the start page and leads to the other three. Each of those is split into tabs, one for each job:

| Dashboard | Tabs |
|---|---|
| **Coach: player analysis** | *Lesson plan*: sentences about what the player should fix and which moves; *Openings*; *Clock*; *Progress* |
| **Coach: opening history** | *Explore*: openings and their variations on the board; *What scores*; *How games go* |
| **Streamer: live tournament** | *Live*: games worth following and facts that can be said right away; *Players*; *Tournament so far* |

The question number from sections 7 and 8 is in the description of each chart. The streamer dashboard refreshes every 10 seconds (`#refresh=10` in the address). The games worth following are chosen by the view `games_to_watch`: games where someone has less than 10% of their time left come first, then those where the player with less time is ahead, then games between stronger players.

**Board:** a game opens with a click and can be followed while it runs, and the arrow keys step through the moves. Next to every position is how often each move was played in history and how those games ended. That is a frequency, not an engine evaluation. Beside the history there is a prediction: which move a person of that rating would most likely play, and how expected the played move was. It is computed by the smallest version of the [Maia-3](https://github.com/CSSLab/maia3) model (46 MB, no graphics card, about 35 ms per position), which is downloaded when the image is built. On 50 games of the player Papp04 (1,593 moves) the first suggestion is right in 55% of cases, and the played move is among the first three in 82%. History knows only 15% of those positions, and on them it is as good as the model (54% and 55%). The measurement is repeated with `docker compose run --rm -T board python accuracy.py Papp04`. It has not been checked whether some of those games were among the ones the model was trained on.

In Metabase the board appears in three forms. On the player page the coach sees bad habits in the opening: the red arrow is the move the player usually makes, and the green one is the move that brought more points to players of their rating group. In the opening history the coach sees variations with their shares and outcomes. The streamer sees live games, and the board can switch to the most interesting one by itself.

**Player analysis:** the "Coach: player analysis" dashboard shows the openings, moves, time and progress of the selected player. Available players are those with at least 100 games in the archive, and any player whose games are downloaded from Lichess (*Export games* on the profile, with clocks and openings) into the folder `KT2/players/`. After adding a file, start the DAG `player_analysis` by hand and then run `metabase/setup.py`. The *score* is the number of points won per game as a percentage, where a win is worth 1 and a draw half a point. It is compared with the *expected* score, which follows from the ratings of both players by the Elo formula, so stronger opponents do not spoil the picture of an opening. Weak spots are compared with players of the same rating group. The average time per move is also shown for every type of game, next to the opponent's time. Games of downloaded players are kept in separate tables and are not part of the ten batch questions.

**Time trouble:** the last task of the same DAG (`time_trouble.py`) measures how the quality of moves drops with the time on the clock: more than 3 minutes, 1 to 3 minutes, 30 to 60 seconds, 10 to 30 seconds, and 10 seconds or less. A sample of moves after the tenth is taken from each group. Positions in which one side is already ahead by more than three pawns are skipped: there even a bad move barely changes the evaluation, and since they are more common when time is short, they would hide the effect of time trouble. Stockfish 14 (15,000 nodes per position) computes how much worse the move is than the best one, in pawns, and the share of blunders (a loss of at least two pawns). Maia-3 computes how often the player made the move that a person of their rating would most likely play. Because of the small number of nodes the evaluations are approximate, so they are meant for comparing groups, not for analysing a single move.

**Settings** are given in front of the command:

| Variable | Default | Meaning |
|---|---|---|
| `GAMES_PER_MONTH` | `100000` | Number of games per month of the archive |
| `SPEED` | `1` | How many times faster the tournament runs |

<details>
<summary><b>File layout</b></summary>

```text
KT2/
├── docker-compose.yml          all services
├── .env.example                 passwords to fill in
├── airflow/dags/               raw_ingestion, batch_processing and player_analysis
├── spark/jobs/                 table definitions, batch jobs and stream processing
├── simulator/                  the simulator and a copy of the tournament
├── postgres/init.sql           three databases, tables and views for the stream
├── metabase/                   setup.py, dashboards are in coach.py and streamer.py, the look in theme/
├── board/                      display of games and openings
├── players/                    downloaded games of individual players (not in the repository)
└── submission/                 documents of KT2: kt1_presentation.pdf,
                                architecture_diagram.png, design_sessions.pdf
```

</details>

---

## 10. What is done

| Requirement | Where |
|---|---|
| Three zones and automatic loading | `create_lakehouse.py`, DAG `raw_ingestion` |
| 10 batch questions, 8 with window functions | `questions.py` |
| 5 stream processors, joins and time windows | `stream.py` |
| Orchestration of the processing | DAG `batch_processing` |
| Visualisation | Metabase, four dashboards; `board`, live games and openings |

---

<sub>Sources: lectures and lab exercises of the ASVSP course · J. Serra, <i>Deciphering Data Architectures</i>, O'Reilly, 2024, ch. 3 · <a href="https://database.lichess.org/">Lichess open database</a> (CC0) · <a href="https://github.com/lichess-org/chess-openings">opening names</a> (CC0) · <a href="https://github.com/shaack/cm-chessboard">cm-chessboard</a> (MIT) · <a href="https://github.com/CSSLab/maia-platform-frontend">Maia-3</a> (GPL-3.0, not part of the repository) · <a href="https://stockfishchess.org/">Stockfish</a> (GPL-3.0, installed when the image is built)</sub>
