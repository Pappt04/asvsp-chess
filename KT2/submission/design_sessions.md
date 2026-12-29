---
title: "Architecture design sessions"
subtitle: "Chess openings: history and live play, KT2"
author: "Papp Tamas, E2 25-2026"
lang: en
---
## 1. Participants and goal of the session

| Role | Who | What they bring |
|---|---|---|
| Business stakeholder | Chess club coach (persona 1) | Use cases over the history of games |
| Business stakeholder | Streamer and commentator (persona 2) | Use cases during a tournament |
| Technical stakeholder | Teaching assistant of the course | Technical specification, deadlines and constraints |

The goal is a system that compares the history of online games with a tournament being played live. The session produces a draft of the architecture (the diagram) and a rough work plan (end of chapter 6).

## 2. Discovery

### 2.1. Current challenges

The coach compares game databases and opening books by hand. One month of the Lichess archive is tens of GB, so desktop chess programs cannot process it. During a broadcast the streamer has no data about the player at the board, because searching takes longer than the move itself. Nobody connects history with the current game.

### 2.2. Existing technology

There is none. The coach and the streamer use the Lichess website and local game databases.

### 2.3. Decisions already made

The technical specification of the course requires all components to be in containers, the primary dataset to be larger than 300 MB, and the second dataset to behave like a stream. Batch processing must have at least 10 questions and stream processing up to 5 transformations, with a join of the stream with batch data and aggregation in time windows. Orchestration and visualisation for the end user are also required. Specific products are not prescribed.

### 2.4. Current use cases

The coach wants the results and popularity of openings by rating and year, the depth of theory, and the best players by opening (10 batch questions from KT1). For every participant the streamer wants to know how they play in time trouble, which pieces they use, what their chances are with the current time and material, and what their repertoire is (5 real-time questions).

### 2.5. Future use cases

Other tournaments, extracted from the archive with the script extract.py, and more months of the archive. Later it would be possible to follow a tournament truly live instead of simulating it.

## 3. Questionnaire

### 3.1. Project scope

| # | Question | Answer | Consequence for the architecture |
|---|---|---|---|
| Q1.1 | Will the cloud be used? | No. The system runs on one laptop with 16 GB of RAM and is started in front of the teaching assistant. | All components are in containers, described by a single Docker Compose file. |
| Q1.2 | New architecture or migration of an existing one? | This is a new architecture. There is no old system to move away from. | No transition from an old system. |
| Q1.3 | What skills do the engineers have? | The tools from the lab exercises are known: HDFS, Spark, Kafka, Airflow, PostgreSQL and Metabase. Python is used for the simulator and the jobs. | The same tools and the same Docker images as in the exercises. |
| Q1.4 | What is the budget? | There is no budget, only a personal computer. This is why free tools and a small number of nodes are used. | Fewer resources with slower loading: a sample of 50,000 games per month, two HDFS nodes, two Spark workers and one Kafka broker. |
| Q1.5 | What is the planned deadline? | KT2 is due by 19 December 2026, and KT3 in the January–February exam period. There is no time to learn several tools for the same purpose. | No waiting for any new product. Spark is used for both batch and stream processing, so one tool is enough to learn. |
| Q1.6 | Are open-source tools and preview products acceptable? | Open-source tools are. Preview products are not, because the system must work reliably at the defense. | Only released open-source versions, pinned in the Docker images. |

### 3.2. Data

| # | Question | Answer | Consequence for the architecture |
|---|---|---|---|
| Q2.1 | Will non-relational data be used? | Yes. The archive and the tournament are PGN text, and the events in the stream are JSON messages. | A data lake is needed, where raw files are kept unchanged. |
| Q2.2 | How much data must be stored? | About 1 GB of PGN text: 9 months of 50,000 games each, since 50,000 games from January 2026 take 116 MB. The amount can be raised with a parameter. | The lake is divided into the zones raw, transformed and curated, and the tables into partitions by month. |
| Q2.3 | Are there data streams? | Yes, the moves of an arena tournament. Many games are played at the same time. | A message queue and a stream processing tool are needed. |
| Q2.4 | How much data is imported daily? | The archive is loaded once, not daily. The tournament gives tens of thousands of events over a few hours, which is a low rate. | The archive is transferred compressed and unpacked on the fly, three months in parallel. One broker is enough for the stream. |
| Q2.5 | Are the sources in the cloud or local? | The source is the Lichess open database on the internet, and the system is local. The archive is downloaded over HTTP, and the tournament is extracted in advance into a file read by the simulator. | A chain from HTTP download to the local lake is needed: orchestrated download of the archive. The tournament is extracted in advance into a file read by the simulator. |
| Q2.6 | Is moving the data a challenge? | Yes. One full monthly file is too large for the laptop's disk. | The transfer stops after a given number of games, with no local copy. Months already loaded are skipped. |

### 3.3. Use of the data

| # | Question | Answer | Consequence for the architecture |
|---|---|---|---|
| Q3.1 | Dashboards or ad hoc queries? | Both personas use dashboards. Only the designer runs ad hoc queries. | Dashboards must open quickly, so they show precomputed results from a relational database. |
| Q3.2 | Batch or interactive queries? | Both are used. Batch queries go through millions of moves, and interactive ones only filter finished results. | The cluster computes over the lake, and a small relational database serves the results. |
| Q3.3 | How quickly must reports run? Is there an SLA? | There is no formal SLA. For the tournament the goal is a few seconds from the move to the screen, and a batch job may take several minutes. | Two processing paths. Stream processing writes the state of the boards every 2 seconds, and batch results are kept in one aggregated copy. |
| Q3.4 | Is the data used for predictive analytics or ML? | No. The winning chances are the share of outcomes in historical games, without a machine learning model. | No machine learning components. |
| Q3.5 | How many simultaneous users are there at the peak, and how many on average? | At the peak there are at most 2 or 3 users: the streamer, someone helping with the broadcast, and the coach. On average there is one. | The serving database is not replicated. The visualisation tool must not limit the number of users. |
| Q3.6 | What skills do the end users have? How much self-service BI? | The users do not know SQL. They want ready dashboards with filters. | For non-technical users the lecture recommends a relational store, so results are served from PostgreSQL, with a BI tool and ready dashboards. |

### 3.4. Requirements and constraints

| # | Question | Answer | Consequence for the architecture |
|---|---|---|---|
| Q4.1 | Requirements for high availability and disaster recovery (RTO, RPO)? | High availability is not needed, and recovery may take about an hour. Data is not lost for good, because the archive can be downloaded again and the tournament repeated. | One namenode and one broker, no backups. HDFS keeps two copies of each block, Kafka keeps messages on disk, and stream processing continues from the last checkpoint. |
| Q4.2 | Is 24/7 access needed? | No. The system runs only during preparation, a broadcast and the defense. | The cluster is started when needed, and the data stays in Docker volumes. |
| Q4.3 | Special security requirements, contractual limits, data sovereignty? | The archive, which the tournament also comes from, is published under the CC0 licence. The only personal data are public names and ratings, and the place of storage is not restricted. | One lake is enough, without anonymisation. The services have no access control, so they are reachable only from localhost. |
| Q4.4 | Is master data management (MDM) needed? | No. In both datasets the players are Lichess accounts, so the username is a unique key. | No separate system for master data. The datasets are connected by the chess position, that is, the shortened FEN record (position_key). |
| Q4.5 | What are the current challenges: performance, scaling, storage, concurrency, query time? | Processing millions of moves in one process takes too long, and the monthly files are too large for the disk. Stream and batch jobs must work on the same tables at the same time. | Parallel processing on a cluster, a sample and partitions by month, transactional tables in the lake. The number of months and games is set by parameters. |

## 4. Result of the session

The rough sketch of the architecture is the document architecture_diagram.png, also attached at the end of this document.

Goals, by priority:

1. The streamer gets data about a player a few seconds after the move (Q3.3).
2. The coach gets statistics by opening, rating and year on a dashboard (Q3.1, Q3.6).
3. The tournament can be repeated at any moment, including at the defense (Q4.1, Q4.2).
4. The whole system runs on one computer, at no cost (Q1.1, Q1.4).

Current challenges and the decisions that solve them:

| Challenge | Decision |
|---|---|
| The coach compares game databases by hand. | Batch processing computes the statistics, and Metabase shows them (D3, D8). |
| The streamer has no data while the game is running. | Stream processing writes the state of the boards to the serving database every 2 seconds (D3, D7). |
| The archive is too large to download. | The transfer stops after N games and is unpacked on the fly (D6, D12). |
| Processing millions of moves takes too long. | Parallel processing on a Spark cluster (D9). |
| Stream and batch jobs work on the same tables. | Transactional Delta tables (D2). |
| History and the tournament are not connected. | Join by position_key (D10). |

Topics for later:

| Topic | What to do | Deadline |
|---|---|---|
| How many games make a position theory? | Choose the threshold N from the data. | KT3 |
| Do chances from games of all time controls hold for tournament games? | Compare the share of remaining time instead of seconds, and read the result with care. | KT3 |
| Look of the dashboards | Show a first version to the coach and the streamer. | KT3 |
| Following a tournament live | Replace the stored PGN with the live Lichess API; only the source changes. | after KT3 |

## 5. Answers to the lecture assignment

### 5.1. Answers that narrow the choice the most

| Answer | What it rules out |
|---|---|
| Q2.1, the data is PGN and JSON | A relational warehouse alone, because it needs a schema before writing. |
| Q2.3 and Q3.3, a stream with a limit of a few seconds | An architecture with batch processing only. |
| Q4.5, stream and batch jobs over the same tables | A plain lake without transactions. |
| Q1.1 and Q1.4, one computer without a budget | The cloud and commercial products; it also limits the number of nodes. |
| Q3.6, the users do not know SQL | Serving results directly from the lake. |

### 5.2. Questions without a certain answer

| Question | Who could answer |
|---|---|
| How many seconds of delay does the streamer really accept (Q3.3)? | The streamer, after a trial on a tournament |
| How many people use the dashboards at the same time during a broadcast (Q3.5)? | The streamer |
| Are 50,000 games per month enough (Q1.4, Q2.2)? | The coach, after seeing the first results |
| Do history and stream count as different sources, since both come from the Lichess open database? | The teaching assistant of the course |

## 6. Architecture

Based on the answers, the choice is a data lakehouse with the zones raw, transformed and curated, and the Lambda processing pattern, with a batch layer, a speed layer and a serving layer.

| Option | Chosen | Reason |
|---|---|---|
| Relational warehouse | no | Needs a schema before writing, and the sources are PGN and JSON (Q2.1). |
| Plain data lake | no | No transactions, while stream and batch jobs run at the same time (Q4.5). |
| Data lakehouse | yes | Keeps raw files and transactional tables in the same place (Q2.1, Q4.5). |
| Modern data warehouse (MDW) | no | A lake and a warehouse would be two systems to maintain (Q1.4). |
| Data mesh | no | There is one team and one domain. |
| Lambda | yes | The tournament needs seconds, and history minutes (Q3.3). The archive is static files (Q2.4). |
| Kappa | no | The archive would have to pass through Kafka, which is only an extra step. |

### 6.1. Decisions in the diagram

::: dec

| # | Decision | Questions it comes from | Rejected option |
|---|---|---|---|
| D1 | All components in containers, Docker Compose on one computer | Q1.1, Q1.4; the specification requires containers | Cloud, several physical computers |
| D2 | Data lakehouse: HDFS and Delta Lake, zones raw, transformed and curated | Q2.1 needs a lake, Q4.5 transactions, Q2.2 the division into zones, Q4.1 two copies of the blocks | Relational warehouse, plain lake, MDW, data mesh |
| D3 | Lambda: separate batch layer and speed layer | Q3.3 (seconds for the tournament, minutes for history), Q3.2 | Kappa |
| D4 | Kafka with one broker (KRaft), two topics, key game_id | Q2.3 needs a message queue, Q2.4 (tens of thousands of events), Q4.1 | Sending directly to processing, several brokers |
| D5 | Tournament simulator, many games at once, at the pace of the clocks | Q4.1 (the tournament is repeated), Q4.2, Q1.5 (the defense is not during a tournament), Q2.5 | Following live games, which cannot be repeated |
| D6 | Airflow DAG: download, unpacking on the fly, stop after N games, three months in parallel | Q2.5, Q2.4, Q2.6, Q1.3 | Manual download, cron scripts |
| D7 | PostgreSQL as the serving layer with finished results | Q3.1, Q3.6, Q3.5 | Queries directly over the lake, a distributed database (Citus, MongoDB) |
| D8 | Metabase for both personas | Q3.6, Q3.5, Q1.6 | SQL console, a separate web application |
| D9 | Spark 4.2 cluster with two workers, for both kinds of processing | Q4.5 needs parallel processing, Q1.5 one tool, Q1.3 | Hive for batch and Kafka Streams or Faust for the stream |
| D10 | Join of the stream with curated tables by position_key | Q4.4 (no MDM, so the position is the key); the specification requires a join of the stream with batch data | Join by player name |
| D11 | Ports reachable only from localhost; one namenode, no backups | Q4.3, Q4.1, Q4.2 | Publicly reachable services, a standby namenode |
| D12 | Partitions by month in the raw and transformed zones | Q2.2, Q4.5 | One file without partitions |

:::

### 6.2. Components from the exercises that are not used

| In the exercises | In the project | Reason |
|---|---|---|
| Hive and Hue | Not used | Delta tables keep their own schema, and Spark runs the queries (D2). |
| YARN | Spark Standalone | One computer, and Spark is the only user of the cluster (Q1.1). |
| Two Kafka brokers | One broker | Tens of thousands of messages per tournament, no availability requirement (Q2.4, Q4.1). |
| Airflow with Celery and Redis | airflow standalone | A single computer has no remote workers (Q1.1). |

### 6.3. Rough work plan

| Step | Deadline |
|---|---|
| Architecture in containers, start without loading data | KT2, defense on 22 and 24 December |
| Loading the archive, filling the transformed and curated zones, 10 batch questions | KT3 |
| 5 stream transformations with joins and windows, dashboards | KT3 |

::: land

## 7. Architecture diagram

![](architecture_diagram.png)

:::

## 8. Components in the diagram

The label "KT3" means that the part is planned and not yet implemented.

### 8.1. Sources

| Component | Explanation |
|---|---|
| Lichess archive | Monthly PGN files, January from 2018 to 2026. This is the primary, historical dataset. |
| Arena tournament (tournament.pgn) | One Lichess arena tournament. The script extract.py took it out of a monthly archive in advance. |

### 8.2. Ingestion and orchestration

| Component | Explanation |
|---|---|
| Airflow (standalone) | Runs the DAG raw_ingestion, started by hand with a button. The DAG keeps the order of the tasks and retries failed loads. |
| create_lakehouse | The first task; spark-submit starts the job create_lakehouse.py. The job creates empty Delta tables in all three zones. |
| load_archive_month | Nine tasks, one per month, at most three at a time, with two retries. Python code reads the archive over HTTP, unpacks it and writes the first N games to HDFS through WebHDFS. |
| check_size | The last task. Reports an error if the raw archive is not larger than 300 MB. |
| DAG for the batch jobs (KT3) | Will run the batch Spark jobs in order, zone by zone. |
| Simulator | A Python program that sends game events to Kafka at the pace of the clocks. It is started by Docker Compose, not by Airflow. |
| Kafka (KRaft) | One broker with the topics tournament.moves and tournament.games, 4 partitions each. The topics are created by the kafka-init container, and the key game_id keeps the order of moves in a game. |
| Kafka UI | Web view of topics and messages. The data does not pass through it. |

### 8.3. Processing

| Component | Explanation |
|---|---|
| Spark cluster | A master and two workers, with 2 cores and 2 GB each. Runs both batch and stream jobs. |
| stream_ingest.py | A Structured Streaming job that is always running, with two queries. One writes raw messages to HDFS every 30 s, and the other writes events to PostgreSQL every 2 s. |
| Batch jobs (KT3) | Raw zone to transformed, transformed to curated, and curated to PostgreSQL. They contain the 10 batch questions and the window functions. |
| Stream processors (KT3) | Five processors for the real-time questions, with time windows. They join the stream with the curated tables by position_key. |

### 8.4. Storage

| Component | Explanation |
|---|---|
| HDFS | One namenode and two datanodes, with two copies of every block. |
| Delta Lake | Transactions and a schema over Parquet files. Stream and batch jobs can therefore safely work on the same tables. |
| Raw zone | PGN files by month and the table tournament_events with unchanged messages. |
| Transformed zone | The tables games and moves, partitioned by month. The tables exist, and filling them is KT3. |
| Curated zone | The tables opening_book and win_odds. The tables exist, and filling them is KT3. |

### 8.5. Serving layer and metadata

| Component | Explanation |
|---|---|
| PostgreSQL serving | The table live_events with the events and the view live_board with the current state of every game. Batch results come in KT3. |
| Metabase | BI tool for both personas. The dashboards are made in KT3. |
| PostgreSQL for metadata | One server with the databases airflow and metabase. It is not part of the analytical data. |
