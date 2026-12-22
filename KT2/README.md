# ♟️ KT2: Arhitektura sistema

**Šahovska otvaranja: istorija i igra uživo** · Papp Tamas · E2 25-2026

Sistem poredi dve stvari: šta o otvaranjima i šansama za pobedu govori **arhiva od nekoliko stotina hiljada online partija** i šta se upravo dešava na **turniru na kom se sve partije prate istovremeno**.

**Sadržaj:** [Promena od KT1](#1-šta-se-promenilo-od-kt1) · [Sesija projektovanja](#2-sesija-projektovanja-arhitekture-ads) · [Izbor arhitekture](#3-izbor-arhitekture) · [Dijagram](#4-dijagram-sistema) · [Komponente](#5-komponente-i-njihova-zaduženja) · [Skladište](#6-jezersko-skladište) · [Paketni tok](#7-paketni-tok) · [Tok sa turnira](#8-tok-sa-turnira) · [Pokretanje](#9-pokretanje) · [Plan za KT3](#10-šta-ostaje-za-kt3)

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

> Ceo upitnik sa predavanja *01 ASVSP Uvod* (slajdovi 108–116), sa svim pitanjima P1.1–P4.5, otkrivanjem, rezultatom na tabli i vezom odluka [O1]–[O12] sa dijagramom, nalazi se u [predaja/Sesije_Projektovanja.pdf](predaja/Sesije_Projektovanja.pdf). Ovde je kraća verzija.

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
| Koliko podataka? | Oko 1 GB, uz mogućnost rasta | Particionisanje po mesecu |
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
| Da li istorija i tok važe kao različiti izvori, pošto oba potiču iz Lichess otvorene baze? | Asistent na predmetu |
| Da li je uzorak od 50.000 partija mesečno dovoljan? | Trener, posle prvih rezultata |

**Teme za kasnije:**

- Koliko partija mora da sadrži pozicija da bi se smatrala teorijom? Prag *N* se bira u KT3, na osnovu podataka.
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
| **PostgreSQL** | `postgres:17.7` | Uslužna baza; odvojena instanca čuva metapodatke alata | Rezultati su mali i agregirani, a Metabase ga direktno podržava |
| **Metabase** | `metabase/metabase:v0.65.2.2` | Kontrolne table za obe persone | Ne traži znanje SQL-a |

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

Tabele za preostala paketna pitanja dodaju se u curated zonu u KT3, zajedno sa upitima koji ih pune.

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
- **Koji podaci.** Januar svake godine od 2018. do 2026, po 50.000 partija, ukupno oko 1 GB. Arhiva sadrži vreme na satu tek od aprila 2017, zato se ne ide dalje u prošlost.
- **Bez lokalnih kopija.** Fajl se raspakuje u hodu, upisuje u HDFS i prekida posle zadatog broja partija.
- **Bezbedno ponavljanje.** Fajl dobija konačno ime tek kada je ceo. Već učitani meseci se preskaču.

> ⚠️ **Ograničenje:** prvih 50.000 partija u mesecu nije slučajan uzorak, već početak prvog dana u mesecu. Uzorak se povećava promenljivom `GAMES_PER_MONTH`.

### Pitanja za paketnu obradu i window funkcije

Analitičke window funkcije koristi **8 od 10 pitanja**. Kod **5** njih (⭐) window funkcija nije poslednji korak: na njen rezultat se primenjuje još jedna window funkcija ili spajanje.

| # | Pitanje | Window funkcija | Kako |
|:---:|---|---|---|
| 1 | Procenat pobeda, remija i poraza po ECO porodici i rejting grupi | `RANK` | Porodice se rangiraju po rezultatu belog unutar rejting grupe |
| 2 ⭐ | Koje porodice otvaranja dobijaju ili gube popularnost iz godine u godinu? | `SUM OVER`, pa `LAG` | Udeo porodice u godini, pa promena u odnosu na prethodnu godinu |
| 3 ⭐ | Deset najigranijih porodica po godini i stabilnost rang liste | `DENSE_RANK`, pa `LAG` | Rang u godini, pa pomeraj ranga u odnosu na prethodnu godinu |
| 4 | Prosečna dužina partije po ECO porodici, rezultatu i rejting grupi | ne | Obična agregacija |
| 5 | Udeo remija kroz godine i zavisnost od razlike u rejtingu | `AVG OVER` | Klizni prosek kroz tri godine, po grupi razlike u rejtingu |
| 6 | Igrači sa najboljim rezultatom belim i crnim po porodici otvaranja | `ROW_NUMBER` | Najboljih deset po porodici i boji |
| 7 ⭐ | Najduži nizovi uzastopnih pobeda | `ROW_NUMBER`, razlika dva niza | „Ostrva”: svaki niz pobeda dobija svoju oznaku, pa se meri dužina |
| 8 ⭐ | Na kom polupotezu partije napuštaju poznatu teoriju? | `COUNT OVER`, pa `MAX OVER` | Broj partija sa istom pozicijom, pa poslednji polupotez iznad praga *N* |
| 9 | Otvaranja u kojima slabiji igrač najčešće pobeđuje | ne | Uslovna agregacija |
| 10 ⭐ | Ishod partije prema preostalom vremenu i materijalu, po kontroli vremena | `LAG`, pa `NTILE` | Vreme potrošeno po potezu, pa podela preostalog vremena na grupe |

Rezultati pitanja 8 i 10 se pune u tabele `opening_book` i `win_odds`. Te dve tabele koristi i obrada toka sa turnira.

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

**Kako vreme teče.** Svaka partija počinje u svom stvarnom trenutku, a simulator iz zapisa na satu računa koliko je igrač razmišljao i toliko čeka pre slanja poteza, podeljeno brzinom. Uz podrazumevanih `SPEED=1` turnir traje koliko i u stvarnosti, a uz `SPEED=60` šezdeset puta kraće.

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
  "tournament": "<oznaka turnira>",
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

### Kako arhitektura odgovara na pitanja u realnom vremenu

| # | Pitanje, za svakog učesnika | Šta se koristi |
|:---:|---|---|
| 1 | Kako igra u vremenskoj nuždi? | Klizni prozor nad satovima i potezima |
| 2 | Da li više voli lovce ili skakače? | Agregacija poteza po igraču |
| 3 | Koje figure najviše koristi? | Agregacija po figuri i boji, u prozorima |
| 4 | Kolike su mu šanse sa ovim vremenom i materijalom? | Spajanje toka sa tabelom `win_odds` |
| 5 | Kakav mu je repertoar otvaranja? | Spajanje toka sa `opening_book` i spajanje poteza sa krajem partije |

---

## 9. Pokretanje

Potrebni su Docker sa Compose dodatkom, oko 10 GB slobodne memorije i oko 15 GB diska.

```bash
docker compose up -d --build             # ceo sistem, bez učitavanja podataka
# učitavanje arhive: Airflow → DAG raw_ingestion → Trigger
docker compose up -d --build simulator   # početak turnira, kada je sistem spreman
# ubrzano: SPEED=60 docker compose up -d --build simulator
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

**Povezivanje Metabase-a** (jednom, pri prvom otvaranju): tip `PostgreSQL`, host `postgres`, port `5432`, baza `serving`, korisnik `chess`, lozinka iz fajla `.env`. Pogled `live_board` prikazuje trenutno stanje svake table.

Umesto ručnog podešavanja može `python3 metabase/setup.py`: napravi admin nalog (`admin@chess.local`, lozinka iz fajla `.env`), vezu ka bazi `serving` i tablu "Turnir uživo" koja se osvežava na 10 s.

**Podešavanja** se navode ispred komande:

| Promenljiva | Podrazumevano | Značenje |
|---|---|---|
| `GAMES_PER_MONTH` | `50000` | Broj partija po mesecu arhive |
| `SPEED` | `1` | Koliko puta turnir teče brže |

<details>
<summary><b>Raspored fajlova</b></summary>

```text
KT2/
├── docker-compose.yml          svi servisi
├── airflow/dags/               učitavanje arhive u sirovu zonu
├── spark/jobs/                 definicija tabela i uvlačenje toka
├── simulator/                  simulator i kopija turnira
├── serving/init.sql            tabela i pogled uslužne baze
├── postgres/init.sql           baza za metapodatke alata
└── predaja/                    fajlovi za Canvas: Prezentacija_KT1.pdf,
                                Dijagram_Arhitekture.png, Sesije_Projektovanja.pdf
```

</details>

---

## 10. Šta ostaje za KT3

| Deo | KT2 | KT3 |
|---|---|---|
| Kontejneri | Definisani svi | |
| Skladište | Zone i šeme tabela, punjenje sirove zone | Punjenje zone transformacija i curated zone |
| Paketna obrada | Pitanja i window funkcije određeni | 10 upita: 8 sa window funkcijama, od toga 5 složenijih |
| Obrada toka | Simulacija turnira i uvlačenje poteza | 5 obrada, spajanja i vremenski prozori |
| Orkestracija | DAG za učitavanje | DAG za paketne poslove |
| Vizualizacija | Metabase i baza `serving` | Kontrolne table za obe persone |

---

<sub>Izvori: predavanja i vežbe iz predmeta ASVSP · J. Serra, <i>Deciphering Data Architectures</i>, O'Reilly, 2024, pogl. 3 · <a href="https://database.lichess.org/">Lichess otvorena baza</a> (CC0)</sub>
