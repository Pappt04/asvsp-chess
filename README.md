# Šahovska otvaranja: istorija i igra uživo

Projekat iz predmeta Arhitektura sistema velikih skupova podataka · Papp Tamas · E2 25-2026

Sistem poredi dve stvari: šta o otvaranjima i šansama za pobedu govori **arhiva od oko 900.000 online partija** i šta se upravo dešava na **turniru na kom se sve partije prate istovremeno**.

**Sadržaj:** [Promena od KT1](#1-šta-se-promenilo-od-kt1) · [Sesija projektovanja](#2-sesija-projektovanja-arhitekture-ads) · [Izbor arhitekture](#3-izbor-arhitekture) · [Dijagram](#4-dijagram-sistema) · [Komponente](#5-komponente-i-njihova-zaduženja) · [Skladište](#6-jezersko-skladište) · [Paketni tok](#7-paketni-tok) · [Tok sa turnira](#8-tok-sa-turnira) · [Pokretanje](#9-pokretanje) · [Šta je urađeno](#10-šta-je-urađeno)

---

## 1. Šta se promenilo od KT1

| | KT1 | KT2 |
|---|---|---|
| **Drugi skup podataka** | Lichess TV i partije praćenih igrača | Ceo **Lichess arena turnir** |
| **Obim praćenja** | Pojedinačne partije | Sve partije turnira, veliki broj njih istovremeno |
| **Način dolaska** | Povezivanje na partije uživo | Simulacija: potezi stižu ritmom pravih satova, ubrzano |

Simulacija omogućava da se isti turnir ponovi na odbrani, bez čekanja da se negde igra. Pitanja iz KT1 ostaju ista, samo se sada postavljaju za **svakog učesnika turnira**.

Oba skupa potiču iz Lichess otvorene baze. Istorija su januarske arhive od 2018. do 2026, a tok je jedan arena turnir iz meseca koji se ne učitava u istoriju.

---

## 2. Sesija projektovanja arhitekture (ADS)

Po postupku sa predavanja: prvo pitanja i posledice po arhitekturu, a tek onda tehnologije. Persone su u ulozi zainteresovanih strana.

> Ceo upitnik sa predavanja *01 ASVSP Uvod* (slajdovi 108–116), sa svim pitanjima P1.1–P4.5, otkrivanjem, rezultatom na tabli i vezom odluka [O1]–[O12] sa dijagramom, nalazi se u [predaja/Sesije_Projektovanja.pdf](KT2/predaja/Sesije_Projektovanja.pdf). Ovde je kraća verzija.

### Ko šta traži

| Persona | Trenutni problem | Prioritetan cilj |
|---|---|---|
| 🎓 **Trener** | Ručno poredi baze i knjige otvaranja | Pouzdana istorijska statistika po otvaranju i rejtingu |
| 🎥 **Strimer** | Nema činjenice o igraču dok partija traje | Podatak na ekranu nekoliko sekundi posle poteza |

### Upitnik

**Okvir projekta**

| Pitanje | Odgovor | Posledica po arhitekturu |
|---|---|---|
| Oblak? | Ne, jedan računar | Sve u Docker kontejnerima |
| Nova arhitektura ili migracija? | Nova | Nema prelaska sa starog rešenja |
| Veštine? | Alati sa vežbi | HDFS, Spark, Kafka, Airflow i Metabase |
| Budžet? | Nula, 16 GB RAM-a | Otvoreni kod i mali broj čvorova |
| Rok? | KT3, januarsko-februarski rok | Jedan alat za obe vrste obrade |
| Otvoreni kod i *preview* proizvodi? | Da / ne | Samo stabilne, fiksirane verzije |

**Podaci**

| Pitanje | Odgovor | Posledica po arhitekturu |
|---|---|---|
| Nerelacioni podaci? | Da, PGN tekst i JSON | **Potrebno je jezero podataka** |
| Koliko podataka? | Oko 2 GB, uz mogućnost rasta | Particionisanje po mesecu |
| Postoje li tokovi? | Da, potezi sa turnira | **Potrebni su Kafka i obrada tokova** |
| Koliki je dnevni uvoz? | Arhiva jednokratno, turnir desetine hiljada događaja | Dovoljan je jedan Kafka broker |
| Gde su izvori? | Na internetu | Uvlačenje preko HTTP-a |
| Da li je premeštanje problem? | Da, mesečni fajlovi imaju desetine GB | Prenos se prekida posle *N* partija |

**Upotreba**

| Pitanje | Odgovor | Posledica po arhitekturu |
|---|---|---|
| Kontrolne table ili direktni upiti? | Kontrolne table | **Gotovi rezultati u relacionoj bazi** |
| Paketni ili interaktivni upiti? | Teški paketni, laki interaktivni | Spark računa, PostgreSQL služi |
| Koliko brzo? | Turnir: sekunde. Istorija: minuti | Zaseban put za podatke u realnom vremenu |
| Mašinsko učenje? | Ne | Bez dodatnih komponenti |
| Broj korisnika? | Jedan do dva | Bez replikacije uslužnog sloja |
| Veštine korisnika? | Nisu tehnička lica | BI alat umesto SQL-a |

**Zahtevi i ograničenja**

| Pitanje | Odgovor | Posledica po arhitekturu |
|---|---|---|
| Visoka dostupnost? | Ne | Jedan *namenode* i jedan broker |
| Oporavak od otkaza? | Arhiva se ponovo preuzima, turnir ponavlja | Dve HDFS kopije, bez rezervnih kopija |
| Pristup 24/7? | Ne, samo tokom rada | Klaster se pali po potrebi |
| Bezbednost i lični podaci? | Javna imena i rejtinzi | Portovi dostupni samo sa `localhost` |
| Matični podaci (MDM)? | Ne | Igrači iz dva izvora se ne spajaju po imenu |
| Trenutni izazovi: performanse, skaliranje, skladištenje, konkurentnost, vreme upita? | Arhiva je prevelika za ručnu obradu, a upiti nad celim PGN-om traju predugo | Paralelna obrada (Spark), particionisanje po mesecu, gotovi rezultati za kontrolne table |

### Zaključak sesije

**Izbor najviše sužavaju tri odgovora:** sirov tekst i JSON traže jezero, potezi uživo traže obradu toka, a spajanje toka sa istorijom traži da obe obrade čitaju iste tabele.

**Pitanja bez sigurnog odgovora i ko ga daje:**

| Pitanje | Ko daje odgovor |
|---|---|
| Koliko brzo strimer mora da dobije podatak? Procena je nekoliko sekundi. | Strimer, posle probe na turniru |
| Koliko istovremenih korisnika ima na vrhuncu? | Strimer, prema broju saradnika na prenosu |
| Da li istorija i tok važe kao različiti izvori, pošto oba potiču iz Lichess otvorene baze? | Odobreno od strane profesora: oba skupa se prihvataju (PGN fajlovi i JSON tok) |
| Da li je uzorak od 100.000 partija mesečno dovoljan? | Trener, posle prvih rezultata |

**Teme za kasnije:**

- Da li šanse iz partija svih kontrola vremena važe za turnirske partije? Zato se poredi **udeo preostalog vremena**, a ne broj sekundi. Rezultat se i tada tumači oprezno.

---

## 3. Izbor arhitekture

> **Organizacija podataka:** jezersko skladište sa medaljonskom arhitekturom
> **Obrazac obrade:** Lambda

| Mogućnost | Odluka | Zašto |
|---|:---:|---|
| Relaciono skladište | ❌ | Traži šemu pre upisa, a izvori su PGN i JSON |
| Obično jezero podataka | ❌ | Nema transakcija, a tok i paketni poslovi rade istovremeno |
| **Jezersko skladište** | ✅ | Sirovi fajlovi i pouzdane tabele na jednom mestu |
| Savremeno skladište (MDW) | ❌ | Jezero i skladište su dva sistema za održavanje |
| Mreža podatkovnih proizvoda | ❌ | Rešava problem više timova i domena, a ovde postoji jedan |

**Zašto Lambda, a ne Kappa?** Kappa sve posmatra kao tok i istoriju ponavlja iz dnevnika. Arhiva je, međutim, skup statičnih fajlova, pa bi njeno propuštanje kroz Kafku samo dodalo korak. Poznata mana arhitekture Lambda, ista logika napisana dva puta, ovde je mala: paketni sloj računa istoriju, a brzi sloj je samo **čita**.

| Sloj Lambda arhitekture | U ovom sistemu |
|---|---|
| Paketni sloj | Spark poslovi nad arhivom |
| Sloj za obradu u realnom vremenu | Spark Structured Streaming nad potezima |
| Uslužni sloj | PostgreSQL baza `serving` |

---

## 4. Dijagram sistema

Dijagram trenutnog stanja (KT3): [docs/Dijagram_Arhitekture_KT3.png](docs/Dijagram_Arhitekture_KT3.png).

```mermaid
flowchart TB
    A["🗃️ <b>Lichess arhiva</b><br/>istorija, PGN fajlovi"]
    B["🏆 <b>Lichess arena turnir</b>"]

    AF["<b>Airflow</b><br/>učitavanje i raspored"]
    SIM["<b>Simulator turnira</b><br/>mnogo partija istovremeno"]
    K["<b>Kafka</b><br/>tournament.moves<br/>tournament.games"]

    subgraph LAKE["🗄️ Jezersko skladište: HDFS + Delta Lake"]
        R["🥉 <b>Sirova zona</b>"]
        T["🥈 <b>Zona transformacija</b>"]
        C["🥇 <b>Curated zona</b>"]
        R -- "Spark" --> T
        T -- "Spark" --> C
    end

    SS["⚡ <b>Spark Structured Streaming</b><br/>obrada toka"]
    PG[("<b>PostgreSQL</b><br/>uslužna baza")]
    MB["📊 <b>Metabase</b><br/>trener i strimer"]

    A --> AF --> R
    B --> SIM --> K --> SS
    SS -- "sirove poruke" --> R
    C -. "spajanje toka<br/>sa istorijom" .-> SS
    C -- "istorija" --> PG
    SS -- "turnir" --> PG
    PG --> MB

    classDef batch fill:#dbeafe,stroke:#2f5d8a,color:#1b2a3a
    classDef stream fill:#ffedd5,stroke:#c2410c,color:#1b2a3a
    classDef serve fill:#dcfce7,stroke:#15803d,color:#1b2a3a
    class A,AF,R,T,C batch
    class B,SIM,K,SS stream
    class PG,MB serve
    style LAKE fill:transparent,stroke:#2f5d8a
```

🟦 **Istorija** ide sporijim putem, ali obrađuje sve. 🟧 **Turnir** donosi malo podataka, ali rezultat stiže za nekoliko sekundi. 🟩 Korisnik vidi oba. Putevi se sreću na isprekidanoj liniji, gde se pozicija sa turnira traži u knjizi otvaranja.

---

## 5. Komponente i njihova zaduženja

Verzije su iste kao na vežbama.

| Komponenta | Docker slika | Zaduženje | Zašto baš ona |
|---|---|---|---|
| **HDFS** | `apache/hadoop:3.5.0` | Čuva sve tri zone | Deli velike fajlove na blokove koje Spark čita paralelno |
| **Delta Lake** | biblioteka u Spark slici | Transakcije i šema nad Parquet fajlovima | Tok i paketni posao bezbedno rade nad istim tabelama |
| **Spark** | `apache/spark:4.2.0-java17` | Paketna obrada i obrada toka | Jedan alat i jedan API za oba sloja |
| **Kafka** | `apache/kafka:4.1.1` | Prima poteze i čuva njihov redosled po partiji | Razdvaja simulator od obrade, pa poruke preživljavaju zastoj |
| **Kafka UI** | `provectuslabs/kafka-ui:v0.7.2` | Pregled tema i poruka | Tok se vidi bez komandne linije |
| **Simulator** | `python:3.11-slim-bullseye` | Pušta partije turnira kao da se igraju | Ponovljiv prikaz toka |
| **Airflow** | `apache/airflow:3.3.2-python3.10` | Pokreće učitavanje i paketne poslove | Redosled, ponovni pokušaji i pregled izvršavanja |
| **PostgreSQL** | `postgres:17.7` | Uslužna baza `serving`; na istom serveru su i baze sa metapodacima Airflow-a i Metabase-a | Rezultati su mali i agregirani, a Metabase ga direktno podržava |
| **Metabase** | `metabase/metabase:v0.65.2.2` | Kontrolne table za obe persone | Ne traži znanje SQL-a |
| **Tema** (`metabase-theme`) | `nginx:1.29-alpine` | Posreduje do Metabase-a i dodaje mu `theme.css` | Besplatna verzija Metabase-a nema podešavanje izgleda |
| **Tabla** (`board`) | `chess-board` | Prikaz partija uživo i istraživanje otvaranja, ugrađen u obe kontrolne table | Metabase nema prikaz šahovske table; servis samo čita bazu `serving` |

<details>
<summary><b>Šta je sa vežbi izostavljeno ili pojednostavljeno</b></summary>

| Sa vežbi | Ovde | Razlog |
|---|---|---|
| Hive i Hue | Nema ih | Delta tabele čuvaju sopstvenu šemu, a upite izvršava Spark |
| YARN | Spark Standalone | Spark je jedini korisnik klastera |
| Dva Kafka brokera | Jedan | Desetine hiljada poruka po turniru, mali protok |
| Airflow sa Celery i Redis | `airflow standalone` | Na jednom računaru nema udaljenih radnika |

</details>

---

## 6. Jezersko skladište

```text
hdfs://namenode:9000/lake
├── raw/                        🥉 podaci onakvi kakvi su stigli
│   ├── lichess_archive/month=2018-01/games.pgn
│   └── tournament_events/
├── transformed/                🥈 očišćeno i tipizirano
│   ├── games/                  (particija: month)
│   └── moves/                  (particija: month)
├── curated/                    🥇 spremno za upotrebu
│   ├── opening_book/
│   └── win_odds/
└── _checkpoints/               dokle je stigla obrada toka
```

| Zona | Pravilo | Tabela | Jedan red je |
|---|---|---|---|
| 🥉 **Sirova** | Samo se dodaje, ništa se ne menja | `lichess_archive` | linija PGN teksta |
| | | `tournament_events` | poruka iz Kafke, sa particijom i pozicijom |
| 🥈 **Transformacije** | Uvek može ponovo da se izračuna iz sirove | `games` | partija: igrači, rejting, ECO, rezultat |
| | | `moves` | potez: pozicija, sat, materijal |
| 🥇 **Curated** | Oblikovana prema pitanjima | `opening_book` | pozicija: broj partija i ishodi |
| | | `win_odds` | vreme i materijal: broj pobeda, remija i poraza |

Odgovori na deset paketnih pitanja su takođe tabele u curated zoni (`q01_results_by_opening` do `q10_clock_and_material`), a kopije su im u PostgreSQL-u.

### Ključ koji povezuje dva sveta

Ista pozicija se prepoznaje po prva četiri polja FEN zapisa. Brojači poteza se uklanjaju, jer do iste pozicije može da se stigne različitim putem.

```text
FEN:            r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 2 3
position_key:   r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq -
```

---

## 7. Paketni tok

```mermaid
flowchart LR
    S(["🕐 Airflow DAG<br/>raw_ingestion"]) --> A["Kreiraj<br/>Delta tabele"]
    A --> B["Učitaj 9 meseci<br/>najviše 3 istovremeno"]
    B --> C{"Više od<br/>300 MB?"}
    C -- da --> D(["✅ Sirova zona spremna"])
    C -- ne --> E(["❌ DAG prijavljuje grešku"])
```

- **Ručni početak.** DAG se pokreće dugmetom u Airflow-u, pa podizanje sistema ne učitava podatke (kao što se traži na odbrani KT2).
- **Koji podaci.** Januar svake godine od 2018. do 2026, po 100.000 partija, ukupno oko 2 GB. Arhiva sadrži vreme na satu tek od aprila 2017, zato se ne ide dalje u prošlost.
- **Bez lokalnih kopija.** Fajl se raspakuje u hodu, upisuje u HDFS i prekida posle zadatog broja partija.
- **Bezbedno ponavljanje.** Fajl dobija konačno ime tek kada je ceo. Već učitani meseci se preskaču.

Kada se arhiva učita, Airflow sam pokreće drugi DAG, `batch_processing`, a kada on napravi sve tabele, i treći, `player_analysis` (odeljak 9):

| Zadatak | Posao | Rezultat |
|---|---|---|
| `transform` (9 puta) | `transform.py` | PGN jednog meseca postaje redovi u tabelama `games` i `moves`. Svaka partija se odigrava pomoću biblioteke `chess`, a posao proverava da se broj poteza u obe tabele slaže |
| `curated` | `curated.py` | `opening_book` i `win_odds`, dve tabele sa kojima se spaja tok |
| `questions` (10 puta) | `questions.py` | Po jedna tabela za svako pitanje, u curated zoni i u PostgreSQL-u |
| `questions` (još 2 puta) | `questions.py` | `opening_variations` (varijante unutar otvaranja) i `next_moves` (šta se u poziciji igralo i sa kojim ishodom), za prikaz table |

Obrada je ponovljiva: isti podaci daju iste rezultate. Zato rangiranja imaju i dodatni kriterijum za jednake vrednosti, a memorija programa Stockfish se prazni pre svake pozicije.

> ⚠️ **Ograničenje:** prvih 100.000 partija u mesecu nije slučajan uzorak, već početak prvog dana u mesecu. Uzorak se povećava promenljivom `GAMES_PER_MONTH`.

### Pitanja za paketnu obradu i window funkcije

Analitičke window funkcije koristi **8 od 10 pitanja**. Kod **5** njih (⭐) window funkcija nije poslednji korak: na njen rezultat se primenjuje još jedna window funkcija ili spajanje.

| # | Pitanje | Window funkcija | Kako |
|:---:|---|---|---|
| 1 | Procenat pobeda, remija i poraza po ECO porodici i rejting grupi | `RANK` | Porodice se rangiraju po rezultatu belog unutar rejting grupe |
| 2 ⭐ | Koje porodice otvaranja dobijaju ili gube popularnost iz godine u godinu? | `SUM OVER`, pa `LAG` | Udeo porodice u godini, pa promena u odnosu na prethodnu godinu |
| 3 ⭐ | Deset najigranijih porodica po godini i stabilnost rang liste | `DENSE_RANK`, pa `LAG` | Rang u godini, pa pomeraj ranga u odnosu na prethodnu godinu |
| 4 | Prosečna dužina partije po ECO porodici, rezultatu i rejting grupi | ne | Obična agregacija |
| 5 | Udeo remija kroz godine i zavisnost od razlike u rejtingu | `AVG OVER` | Klizni prosek kroz tri godine, po grupi razlike u rejtingu |
| 6 | Igrači sa najboljim rezultatom belim i crnim po porodici otvaranja | `ROW_NUMBER` | Najboljih deset po porodici i boji, po donjoj granici Vilsonovog intervala, pa mali broj partija ne daje prednost |
| 7 ⭐ | Najduži nizovi uzastopnih pobeda | `ROW_NUMBER`, razlika dva niza | „Ostrva”: svaki niz pobeda dobija svoju oznaku, pa se meri dužina |
| 8 ⭐ | Na kom polupotezu partije napuštaju poznatu teoriju? | `COUNT OVER`, pa `MAX OVER` | Broj partija sa istom pozicijom, pa poslednji polupotez iznad praga *N* |
| 9 | Otvaranja u kojima slabiji igrač najčešće pobeđuje | ne | Uslovna agregacija |
| 10 ⭐ | Ishod partije prema preostalom vremenu i materijalu, po kontroli vremena | `LAG`, pa `NTILE` | Vreme potrošeno po potezu, pa podela preostalog vremena na decile |

Prag *N* za teoriju (pitanje 8) je 50 partija.

**Rejting grupe.** Rezultat svakog pitanja je izračunat posebno za svaku rejting grupu (ispod 1200, zatim po 200 poena, i 2200 i više) i za sve igrače zajedno, u koloni `rating_band`. Igrač zato vidi šta igraju njemu ravni, a ne samo prosek cele arhive. Trener grupu bira filterom na tabli „Coach: opening history“, a prikaz table na stranici *Explore*.

---

## 8. Tok sa turnira

```mermaid
sequenceDiagram
    participant S as Simulator
    participant K as Kafka
    participant P as Spark Streaming
    participant H as HDFS
    participant D as PostgreSQL

    Note over S: čita tournament.pgn
    loop sve partije turnira, mnoge istovremeno
        S->>K: početak partije
        S->>K: potezi, ritmom pravih satova
        S->>K: kraj partije i rezultat
    end
    P->>K: čitaj nove poruke
    P->>H: sirove poruke, na 30 s
    P->>D: stanje tabli, na 2 s
```

**Kako vreme teče.** Svaka partija počinje u svom stvarnom trenutku, a simulator iz zapisa na satu računa koliko je igrač razmišljao i toliko čeka pre slanja poteza, podeljeno brzinom. Igrač u areni sme da prepolovi svoje vreme pre prvog poteza (*berserk*), i to se ne računa kao razmišljanje. Uz podrazumevanih `SPEED=1` turnir traje koliko i u stvarnosti, a uz `SPEED=60` šezdeset puta kraće.

**Odakle turnir.** Sačuvan je u `simulator/tournament.pgn`. Skripta `extract.py` ga je izdvojila iz mesečne Lichess arhive, pa simulatoru ne treba internet.

| Kafka tema | Događaji | Particije | Ključ |
|---|---|:---:|---|
| `tournament.moves` | potezi | 4 | `game_id` |
| `tournament.games` | početak i kraj partije | 4 | `game_id` |

Ključ `game_id` šalje sve poteze jedne partije u istu particiju, pa njihov redosled ostaje očuvan.

<details>
<summary><b>Primer poruke</b></summary>

Četvrti polupotez jedne partije:

```json
{
  "event": "move",
  "tournament": "<oznaka turnira> 2026-12-18 10:00:00",
  "game_id": "<oznaka partije>",
  "time_control": "600+0",
  "white": "igrac_beli",
  "black": "igrac_crni",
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

### Pet obrada toka (`stream.py`)

| # | Pitanje, za svakog učesnika | Obrada | Tabela |
|:---:|---|---|---|
| 1 | Kako igra u vremenskoj nuždi? | Klizni prozor od 5 minuta na svaki minut: vreme po potezu, uzimanja i šahovi, posebno ispod 10% vremena | `live_time_pressure` |
| 2 | Da li više voli lovce ili skakače? | Agregacija poteza lovcem i skakačem, i poteza sa oba lovca | `live_minor_pieces` |
| 3 | Koje figure najviše koristi? | Agregacija po figuri i boji, u uzastopnim prozorima od 5 minuta | `live_pieces` |
| 4 | Kolike su mu šanse sa ovim vremenom i materijalom? | Spajanje toka sa istorijom, tabela `win_odds` | `live_chances` |
| 5 | Kakav mu je repertoar otvaranja? | Spajanje toka sa istorijom (`opening_book`), pa spajanje dva toka: poteza i kraja partije | `live_repertoire` |

Rezultati se upisuju kao *upsert* po primarnom ključu, pa ponovljen mikro-paket ne menja rezultat. Svako pokretanje simulatora ima svoju oznaku, a kontrolna tabla prikazuje poslednje.

> **Napomena:** prozori se mere vremenom slanja poruke. Uz `SPEED=10` prozor od 5 minuta obuhvata 50 minuta turnira.

---

## 9. Pokretanje

Potrebni su Docker sa Compose dodatkom, oko 10 GB slobodne memorije i oko 20 GB diska.

```bash
cd KT2
cp .env.example .env                    # upisati dve lozinke
docker compose up -d --build             # ceo sistem, bez učitavanja podataka
# istorija: Airflow → DAG raw_ingestion → Trigger; obrada se zatim pokreće sama
python3 metabase/setup.py                # nalog i kontrolne table, posle paketne obrade
docker compose up -d --build stream simulator   # obrada toka i početak turnira, posle paketne obrade
# ubrzano: SPEED=10 docker compose up -d --build stream simulator
docker compose down                      # gašenje, podaci ostaju
```

| Alat | Adresa | Šta se tu vidi |
|---|---|---|
| Airflow | <http://localhost:8080> | Učitavanje arhive |
| HDFS | <http://localhost:9870> | Fajlovi po zonama |
| Spark | <http://localhost:8000> | Klaster i poslovi |
| Spark Streaming | <http://localhost:4040> | Obrada toka |
| Kafka UI | <http://localhost:8092> | Potezi dok stižu |
| Metabase | <http://localhost:3000> | Kontrolne table |
| Tabla | <http://localhost:8090> | Partije uživo i otvaranja |

**Metabase:** `metabase/setup.py` pravi nalog `admin@chess.local` (lozinka je `METABASE_PASSWORD` iz fajla `.env`), vezu ka bazi `serving` i četiri kontrolne table. Prva, „Chess: start here“, otvara se kao početna strana i vodi u ostale tri. Svaka od njih je podeljena na stranice (tabove), po jednu za svaki posao:

| Kontrolna tabla | Stranice |
|---|---|
| **Coach: player analysis** | *Lesson plan*: rečenice o tome šta igrač treba da popravi i koje poteze; *Openings*; *Clock*; *Progress* |
| **Coach: opening history** | *Explore*: otvaranja i njihove varijante na tabli; *What scores*; *How games go* |
| **Streamer: live tournament** | *Live*: partije koje vredi pratiti i činjenice koje mogu odmah da se izgovore; *Players*; *Tournament so far* |

Broj pitanja iz odeljaka 7 i 8 stoji u opisu grafikona. Strimerska tabla se osvežava na 10 sekundi (`#refresh=10` u adresi). Partije koje vredi pratiti bira pogled `games_to_watch`: prednost imaju one u kojima je nekom ostalo manje od 10% vremena, zatim one u kojima vodi igrač sa manje vremena, pa partije jačih igrača.

**Tabla:** partija se otvara klikom i prati dok traje, a kroz poteze se ide strelicama. Uz svaku poziciju stoji koliko često je koji potez igran u istoriji i kako su se te partije završile. To je učestalost, a ne ocena šahovskog programa. Pored istorije stoji i predviđanje: koji potez bi čovek tog rejtinga najverovatnije odigrao, i koliko je odigrani potez bio očekivan. Računa ga najmanja verzija modela [Maia-3](https://github.com/CSSLab/maia3) (46 MB, bez grafičke karte, oko 35 ms po poziciji), koja se preuzima pri pravljenju slike. Na 50 partija igrača Papp04 (1.593 poteza) prvi predlog je tačan u 55% slučajeva, a odigrani potez je među prva tri u 82%. Istorija poznaje samo 15% tih pozicija, a na njima je jednako dobra kao model (54% i 55%). Merenje se ponavlja sa `docker compose run --rm -T board python accuracy.py Papp04`. Nije provereno da li su neke od tih partija bile među onima na kojima je model obučen.

U Metabase-u se tabla prikazuje u tri oblika. Trener na stranici igrača vidi loše navike u otvaranju: crvena strelica je potez koji igrač obično povlači, a zelena onaj koji je igračima njegove rejting grupe doneo više poena. Na istoriji otvaranja vidi varijante sa udelima i ishodima. Strimer vidi partije uživo, a tabla može sama da prelazi na najzanimljiviju.

**Analiza igrača:** tabla „Coach: player analysis“ prikazuje otvaranja, poteze, vreme i napredak izabranog igrača. Dostupni su igrači sa bar 100 partija u arhivi, kao i svaki igrač čije se partije preuzmu sa Lichess-a (*Export games* na profilu, sa satovima i otvaranjima) u folder `KT2/players/`. Posle dodavanja fajla ručno se pokreće DAG `player_analysis`, a zatim `metabase/setup.py`. Učinak (*score*) je broj osvojenih poena po partiji u procentima, gde pobeda nosi 1, a remi pola poena. Poredi se sa očekivanim (*expected*), koji po Elo formuli sledi iz rejtinga oba igrača, pa jači protivnici ne kvare sliku o otvaranju. Slaba mesta se porede sa igračima iste rejting grupe. Prikazano je i prosečno vreme po potezu za svaku vrstu partija, uz vreme protivnika. Partije preuzetih igrača su u posebnim tabelama i ne ulaze u deset paketnih pitanja.

**Vremenska nužda:** poslednji zadatak istog DAG-a (`time_trouble.py`) meri kako kvalitet poteza opada sa vremenom na satu: više od 3 minuta, 1 do 3 minuta, 30 do 60, 10 do 30, i 10 sekundi ili manje. Posle desetog poteza uzima se uzorak poteza iz svake grupe. Pozicije u kojima je jedna strana već u prednosti većoj od tri pešaka se preskaču: u njima ni loš potez skoro ne menja ocenu, a kako su češće pri kraju vremena, sakrile bi uticaj vremenske nužde. Stockfish 14 (15.000 čvorova po poziciji) računa koliko je potez lošiji od najboljeg, izraženo u pešacima, i udeo grubih grešaka (gubitak od bar dva pešaka). Maia-3 računa koliko često je igrač povukao potez koji bi čovek njegovog rejtinga najverovatnije odigrao. Ocene su zbog malog broja čvorova približne, pa služe za poređenje grupa, a ne za analizu pojedinačnog poteza.

**Podešavanja** se navode ispred komande:

| Promenljiva | Podrazumevano | Značenje |
|---|---|---|
| `GAMES_PER_MONTH` | `100000` | Broj partija po mesecu arhive |
| `SPEED` | `1` | Koliko puta turnir teče brže |

<details>
<summary><b>Raspored fajlova</b></summary>

```text
KT2/
├── docker-compose.yml          svi servisi
├── .env.example                 lozinke koje treba zadati
├── airflow/dags/               raw_ingestion, batch_processing i player_analysis
├── spark/jobs/                 definicija tabela, paketni poslovi i obrada toka
├── simulator/                  simulator i kopija turnira
├── postgres/init.sql           tri baze, tabele i pogledi za tok
├── metabase/                   setup.py, table su u coach.py i streamer.py, izgled u theme/
├── board/                      prikaz partija i otvaranja
├── players/                    preuzete partije pojedinih igrača (nisu u repozitorijumu)
└── predaja/                    fajlovi za Canvas: Prezentacija_KT1.pdf,
                                Dijagram_Arhitekture.png, Sesije_Projektovanja.pdf
```

</details>

---

## 10. Šta je urađeno

| Zahtev | Gde |
|---|---|
| Tri zone i automatsko učitavanje | `create_lakehouse.py`, DAG `raw_ingestion` |
| 10 paketnih pitanja, 8 sa window funkcijama | `questions.py` |
| 5 obrada toka, spajanja i vremenski prozori | `stream.py` |
| Orkestracija obrade | DAG `batch_processing` |
| Vizualizacija | Metabase, četiri kontrolne table; `board`, partije uživo i otvaranja |

---

<sub>Izvori: predavanja i vežbe iz predmeta ASVSP · J. Serra, <i>Deciphering Data Architectures</i>, O'Reilly, 2024, pogl. 3 · <a href="https://database.lichess.org/">Lichess otvorena baza</a> (CC0) · <a href="https://github.com/lichess-org/chess-openings">nazivi otvaranja</a> (CC0) · <a href="https://github.com/shaack/cm-chessboard">cm-chessboard</a> (MIT) · <a href="https://github.com/CSSLab/maia-platform-frontend">Maia-3</a> (GPL-3.0, nije deo repozitorijuma) · <a href="https://stockfishchess.org/">Stockfish</a> (GPL-3.0, instalira se pri pravljenju slike)</sub>
