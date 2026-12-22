---
title: "Sesije projektovanja arhitekture"
subtitle: "Šahovska otvaranja: istorija i igra uživo, KT2"
author: "Papp Tamas, E2 25-2026"
lang: sr-Latn
---
## 1. Učesnici i cilj sesije

| Uloga | Ko | Šta donosi |
|---|---|---|
| Poslovna zainteresovana strana | Trener šahovskog kluba (persona 1) | Slučajeve korišćenja nad istorijom partija |
| Poslovna zainteresovana strana | Strimer i komentator (persona 2) | Slučajeve korišćenja tokom turnira |
| Tehnička zainteresovana strana | Asistent na predmetu | Tehničku specifikaciju, rokove i ograničenja |

Cilj je sistem koji poredi istoriju online partija sa turnirom koji se igra uživo. Rezultat sesije su nacrt arhitekture (dijagram) i grubi plan rada (kraj poglavlja 6).

## 2. Otkrivanje

### 2.1. Trenutni izazovi

Trener ručno poredi baze partija i knjige otvaranja. Jedan mesec Lichess arhive ima desetine GB, pa ga desktop programi za šah ne mogu obraditi. Strimer tokom prenosa nema podatke o igraču za tablom, jer mu pretraga traje duže od samog poteza. Istoriju i trenutnu partiju niko ne povezuje.

### 2.2. Postojeća tehnologija

Nema je. Trener i strimer koriste sajt Lichess i lokalne baze partija.

### 2.3. Već donete odluke

Tehnička specifikacija predmeta traži da sve komponente budu u kontejnerima, da primarni skup bude veći od 300 MB i da drugi skup ima karakteristike toka. Paketna obrada mora imati bar 10 pitanja, a obrada toka do 5 transformacija, uz spajanje toka sa paketnim podacima i agregaciju u vremenskim prozorima. Potrebni su i orkestracija i vizualizacija za krajnjeg korisnika. Konkretni proizvodi nisu zadati.

### 2.4. Sadašnji slučajevi korišćenja

Trener želi rezultate i popularnost otvaranja po rejtingu i godini, dubinu teorije i najbolje igrače po otvaranju (10 paketnih pitanja iz KT1). Strimer za svakog učesnika želi da zna kako igra u vremenskoj nuždi, koje figure koristi, kakve su mu šanse sa trenutnim vremenom i materijalom i kakav mu je repertoar (5 pitanja u realnom vremenu).

### 2.5. Budući slučajevi korišćenja

Drugi turniri, koji se iz arhive izdvajaju skriptom extract.py, i više meseci arhive. Kasnije je moguće pratiti turnir stvarno uživo umesto simulacije.

## 3. Upitnik

### 3.1. Okvir projekta

| # | Pitanje | Odgovor | Posledica po arhitekturu |
|---|---|---|---|
| P1.1 | Da li se koristi oblak? | Ne, oblak se ne koristi. Sistem radi na jednom laptopu sa 16 GB RAM-a i pokreće se pred asistentom. | Sve komponente su u kontejnerima, opisane jednom Docker Compose datotekom. |
| P1.2 | Nova arhitektura ili migracija postojeće? | Ovo je nova arhitektura. Ne postoji stari sistem sa kog bi se prelazilo. | Nema prelaska sa starog sistema. |
| P1.3 | Koje veštine imaju inženjeri? | Poznati su alati sa vežbi: HDFS, Spark, Kafka, Airflow, PostgreSQL i Metabase. Za simulator i poslove koristi se Python. | Koriste se isti alati i iste Docker slike kao na vežbama. |
| P1.4 | Koliki je budžet? | Budžeta nema, na raspolaganju je samo lični računar. Zato se koriste besplatni alati i mali broj čvorova. | Manje resursa uz sporije učitavanje: uzorak od 50.000 partija po mesecu, dva HDFS čvora, dva Spark radnika i jedan Kafka broker. |
| P1.5 | Koji je planirani rok? | KT2 je do 19.12.2026, a KT3 u januarsko-februarskom roku. Nema vremena za učenje više alata za istu namenu. | Ne čeka se nijedan novi proizvod. Spark se koristi i za paketnu obradu i za tok, pa je dovoljno naučiti jedan alat. |
| P1.6 | Da li su prihvatljivi alati otvorenog koda i proizvodi u pretpregledu? | Alati otvorenog koda su prihvatljivi. Proizvodi u pretpregledu nisu, jer sistem mora pouzdano da radi na odbrani. | Samo izdate verzije otvorenog koda, fiksirane u Docker slikama. |

### 3.2. Podaci

| # | Pitanje | Odgovor | Posledica po arhitekturu |
|---|---|---|---|
| P2.1 | Da li će se koristiti nerelacioni podaci? | Da. Arhiva i turnir su PGN tekst, a događaji u toku su JSON poruke. | Potrebno je jezero podataka u kom se sirovi fajlovi čuvaju neizmenjeni. |
| P2.2 | Koliko podataka treba skladištiti? | Oko 1 GB PGN teksta: 9 meseci po 50.000 partija, jer 50.000 partija iz januara 2026. ima 116 MB. Količina se može povećati parametrom. | Jezero se deli na zone raw, transformed i curated, a tabele na particije po mesecu. |
| P2.3 | Da li postoje tokovi podataka? | Da, potezi sa arena turnira. Veliki broj partija igra se istovremeno. | Potrebni su red poruka i alat za obradu toka. |
| P2.4 | Koliko podataka se uvozi dnevno? | Arhiva se učitava jednom, a ne svakodnevno. Turnir daje desetine hiljada događaja tokom nekoliko sati, što je mali protok. | Arhiva se prenosi komprimovana i raspakuje u hodu, tri meseca paralelno. Za tok je dovoljan jedan broker. |
| P2.5 | Da li su izvori u oblaku ili lokalno? | Izvor je Lichess otvorena baza na internetu, a sistem je lokalan. Arhiva se preuzima preko HTTP-a, a turnir je unapred izdvojen u fajl koji čita simulator. | Potreban je lanac preuzimanja preko HTTP-a do lokalnog jezera: orkestrirano preuzimanje arhive. Turnir je unapred izdvojen u fajl koji čita simulator. |
| P2.6 | Da li je premeštanje podataka izazov? | Da. Jedan ceo mesečni fajl je prevelik za disk laptopa. | Prenos se prekida posle zadatog broja partija, bez lokalne kopije. Već učitani meseci se preskaču. |

### 3.3. Upotreba podataka

| # | Pitanje | Odgovor | Posledica po arhitekturu |
|---|---|---|---|
| P3.1 | Kontrolne table ili direktni upiti? | Obe persone koriste kontrolne table. Direktne upite postavlja samo projektant. | Table se moraju otvarati brzo, pa se prikazuju unapred izračunati rezultati iz relacione baze. |
| P3.2 | Paketni ili interaktivni upiti? | Koriste se oba. Paketni upiti prolaze kroz milione poteza, a interaktivni samo filtriraju gotove rezultate. | Računanje radi klaster nad jezerom, a rezultate služi mala relaciona baza. |
| P3.3 | Koliko brzo izveštaji moraju da se izvrše? Postoji li SLA? | Formalni SLA ne postoji. Za turnir je cilj nekoliko sekundi od poteza do ekrana, a paketni posao sme da traje više minuta. | Dva puta obrade. Obrada toka upisuje stanje tabli na svake 2 sekunde, a paketni rezultati se čuvaju u jednoj agregiranoj kopiji. |
| P3.4 | Da li se podaci koriste za prediktivnu analitiku ili ML? | Ne koriste se. Šanse za pobedu su udeo ishoda u istorijskim partijama, bez modela mašinskog učenja. | Nema komponenti za mašinsko učenje. |
| P3.5 | Koliko istovremenih korisnika ima u vršnom opterećenju, a koliko u proseku? | U vršnom opterećenju su to najviše 2 ili 3 korisnika: strimer, saradnik na prenosu i trener. U proseku je jedan. | Uslužna baza se ne replicira. Alat za vizualizaciju ne sme ograničavati broj korisnika. |
| P3.6 | Kolike su veštine krajnjih korisnika? Koliko samouslužnog BI-ja? | Korisnici ne znaju SQL. Žele gotove table sa filterima. | Za netehničke korisnike predavanje preporučuje relaciono skladište, pa se rezultati služe iz PostgreSQL-a, uz BI alat sa gotovim tablama. |

### 3.4. Zahtevi i ograničenja

| # | Pitanje | Odgovor | Posledica po arhitekturu |
|---|---|---|---|
| P4.1 | Zahtevi za visoku dostupnost i oporavak od otkaza (RTO, RPO)? | Visoka dostupnost nije potrebna, a oporavak sme da traje oko sat vremena. Podaci se ne gube trajno, jer se arhiva može ponovo preuzeti, a turnir ponoviti. | Jedan namenode i jedan broker, bez rezervnih kopija. HDFS čuva dve kopije blokova, Kafka čuva poruke na disku, a obrada toka nastavlja od poslednje kontrolne tačke. |
| P4.2 | Da li je potreban pristup 24/7? | Nije potreban. Sistem radi samo tokom pripreme, prenosa i odbrane. | Klaster se pokreće po potrebi, a podaci ostaju u Docker volumenima. |
| P4.3 | Posebni bezbednosni zahtevi, ugovorna ograničenja, suverenitet podataka? | Arhiva, iz koje potiče i turnir, objavljena je pod licencom CC0. Od ličnih podataka postoje samo javna imena i rejtinzi, a mesto skladištenja nije ograničeno. | Dovoljno je jedno jezero, bez anonimizacije. Servisi nemaju kontrolu pristupa, pa su dostupni samo sa localhost adrese. |
| P4.4 | Da li je potrebno upravljanje matičnim podacima (MDM)? | Nije potrebno. Igrači su u oba skupa Lichess nalozi, pa je korisničko ime jedinstven ključ. | Nema posebnog sistema za matične podatke. Skupovi se povezuju preko šahovske pozicije, odnosno skraćenog FEN zapisa (position_key). |
| P4.5 | Koji su trenutni izazovi: performanse, skaliranje, skladištenje, konkurentnost, vreme upita? | Obrada miliona poteza u jednom procesu traje predugo, a mesečni fajlovi su preveliki za disk. Tok i paketni poslovi treba istovremeno da rade nad istim tabelama. | Paralelna obrada na klasteru, uzorak i particije po mesecu, transakcione tabele u jezeru. Broj meseci i partija zadaju se parametrima. |

## 4. Rezultat sesije

Gruba skica arhitekture je dokument Dijagram_Arhitekture.png, priložen i na kraju ovog dokumenta.

Ciljevi, po prioritetu:

1. Strimer dobija podatak o igraču nekoliko sekundi posle poteza (P3.3).
2. Trener dobija statistiku po otvaranju, rejtingu i godini na kontrolnoj tabli (P3.1, P3.6).
3. Turnir može da se ponovi u bilo kom trenutku, pa i na odbrani (P4.1, P4.2).
4. Ceo sistem radi na jednom računaru, bez troškova (P1.1, P1.4).

Trenutni izazovi i odluke koje ih rešavaju:

| Izazov | Odluka |
|---|---|
| Trener ručno poredi baze partija. | Paketna obrada računa statistiku, a Metabase je prikazuje (O3, O8). |
| Strimer nema podatak dok partija traje. | Obrada toka upisuje stanje tabli u uslužnu bazu na 2 sekunde (O3, O7). |
| Arhiva je prevelika za preuzimanje. | Prenos se prekida posle N partija i raspakuje u hodu (O6, O12). |
| Obrada miliona poteza traje predugo. | Paralelna obrada na Spark klasteru (O9). |
| Tok i paketni poslovi rade nad istim tabelama. | Transakcione Delta tabele (O2). |
| Istorija i turnir nisu povezani. | Spajanje po position_key (O10). |

Teme za kasnije:

| Tema | Šta treba uraditi | Rok |
|---|---|---|
| Od koliko partija pozicija postaje teorija? | Izabrati prag N na osnovu podataka. | KT3 |
| Da li šanse iz partija svih kontrola vremena važe za turnirske partije? | Porediti udeo preostalog vremena umesto sekundi i oprezno tumačiti rezultat. | KT3 |
| Izgled kontrolnih tabli | Pokazati prvu verziju treneru i strimeru. | KT3 |
| Praćenje turnira uživo | Sačuvani PGN zameniti Lichess API-jem uživo; menja se samo izvor. | posle KT3 |

## 5. Odgovori na zadatak sa predavanja

### 5.1. Odgovori koji najviše sužavaju izbor

| Odgovor | Šta isključuje |
|---|---|
| P2.1, podaci su PGN i JSON | Samo relaciono skladište, jer ono traži šemu pre upisa. |
| P2.3 i P3.3, tok sa rokom od nekoliko sekundi | Arhitekturu sa samo paketnom obradom. |
| P4.5, tok i paketni poslovi nad istim tabelama | Obično jezero bez transakcija. |
| P1.1 i P1.4, jedan računar bez budžeta | Oblak i komercijalne proizvode, a ograničava i broj čvorova. |
| P3.6, korisnici ne znaju SQL | Služenje rezultata direktno iz jezera. |

### 5.2. Pitanja bez sigurnog odgovora

| Pitanje | Od koga bi stigao odgovor |
|---|---|
| Koliko sekundi kašnjenja strimer zaista prihvata (P3.3)? | Od strimera, posle probe na turniru |
| Koliko ljudi istovremeno koristi table tokom prenosa (P3.5)? | Od strimera |
| Da li je 50.000 partija po mesecu dovoljno (P1.4, P2.2)? | Od trenera, kad vidi prve rezultate |
| Da li se istorija i tok računaju kao različiti izvori, pošto oba potiču iz Lichess otvorene baze? | Od asistenta na predmetu |

## 6. Arhitektura

Na osnovu odgovora izabrano je jezersko skladište (data lakehouse) sa zonama raw, transformed i curated, i obrazac obrade Lambda, sa paketnim slojem, slojem za obradu u realnom vremenu i uslužnim slojem.

| Mogućnost | Izabrana | Razlog |
|---|---|---|
| Relaciono skladište | ne | Traži šemu pre upisa, a izvori su PGN i JSON (P2.1). |
| Obično jezero podataka | ne | Nema transakcija, a tok i paketni poslovi rade istovremeno (P4.5). |
| Jezersko skladište | da | Čuva sirove fajlove i transakcione tabele na istom mestu (P2.1, P4.5). |
| Savremeno skladište (MDW) | ne | Jezero i skladište bi bila dva sistema za održavanje (P1.4). |
| Data mesh | ne | Postoje jedan tim i jedan domen. |
| Lambda | da | Turnir traži sekunde, a istorija minute (P3.3). Arhiva su statični fajlovi (P2.4). |
| Kappa | ne | Arhiva bi morala da prođe kroz Kafku, što je samo dodatni korak. |

### 6.1. Odluke na dijagramu

::: dec

| # | Odluka | Pitanja iz kojih potiče | Odbačena mogućnost |
|---|---|---|---|
| O1 | Sve komponente u kontejnerima, Docker Compose na jednom računaru | P1.1, P1.4; specifikacija traži kontejnere | Oblak, više fizičkih računara |
| O2 | Jezersko skladište: HDFS i Delta Lake, zone raw, transformed i curated | P2.1 traži jezero, P4.5 transakcije, P2.2 podelu na zone, P4.1 dve kopije blokova | Relaciono skladište, obično jezero, MDW, data mesh |
| O3 | Lambda: odvojeni paketni sloj i sloj za obradu u realnom vremenu | P3.3 (sekunde za turnir, minuti za istoriju), P3.2 | Kappa |
| O4 | Kafka sa jednim brokerom (KRaft), dve teme, ključ game_id | P2.3 traži red poruka, P2.4 (desetine hiljada događaja), P4.1 | Slanje direktno u obradu, više brokera |
| O5 | Simulator turnira, mnogo partija istovremeno, u ritmu satova | P4.1 (turnir se ponavlja), P4.2, P1.5 (odbrana nije u vreme turnira), P2.5 | Praćenje partija uživo, koje se ne može ponoviti |
| O6 | Airflow DAG: preuzimanje, raspakivanje u hodu, prekid posle N partija, tri meseca paralelno | P2.5, P2.4, P2.6, P1.3 | Ručno preuzimanje, cron skripte |
| O7 | PostgreSQL kao uslužni sloj sa gotovim rezultatima | P3.1, P3.6, P3.5 | Upiti direktno nad jezerom, distribuirana baza (Citus, MongoDB) |
| O8 | Metabase za obe persone | P3.6, P3.5, P1.6 | SQL konzola, posebna web aplikacija |
| O9 | Spark 4.2 klaster sa dva radnika, za obe vrste obrade | P4.5 traži paralelnu obradu, P1.5 jedan alat, P1.3 | Hive za paketnu obradu i Kafka Streams ili Faust za tok |
| O10 | Spajanje toka sa curated tabelama po position_key | P4.4 (bez MDM-a, pa se spaja pozicija); specifikacija traži spajanje toka sa paketnim podacima | Spajanje po imenu igrača |
| O11 | Portovi dostupni samo sa localhost adrese; jedan namenode, bez rezervnih kopija | P4.3, P4.1, P4.2 | Javno dostupni servisi, namenode sa rezervom |
| O12 | Particije po mesecu u zonama raw i transformed | P2.2, P4.5 | Jedan fajl bez particija |

:::

### 6.2. Komponente sa vežbi koje nisu korišćene

| Na vežbama | U projektu | Razlog |
|---|---|---|
| Hive i Hue | Ne koriste se | Delta tabele čuvaju sopstvenu šemu, a upite izvršava Spark (O2). |
| YARN | Spark Standalone | Jedan računar, a Spark je jedini korisnik klastera (P1.1). |
| Dva Kafka brokera | Jedan broker | Desetine hiljada poruka po turniru, bez zahteva za dostupnošću (P2.4, P4.1). |
| Airflow sa Celery i Redis | airflow standalone | Na jednom računaru nema udaljenih radnika (P1.1). |

### 6.3. Grubi plan rada

| Korak | Rok |
|---|---|
| Arhitektura u kontejnerima, pokretanje bez učitavanja podataka | KT2, odbrana 22. i 24.12. |
| Učitavanje arhive, punjenje zona transformed i curated, 10 paketnih pitanja | KT3 |
| 5 transformacija toka sa spajanjem i prozorima, kontrolne table | KT3 |

::: land

## 7. Dijagram arhitekture

![](Dijagram_Arhitekture.png)

:::

## 8. Komponente na dijagramu

Oznaka „KT3“ znači da je deo planiran i da još nije implementiran.

### 8.1. Izvori

| Komponenta | Objašnjenje |
|---|---|
| Lichess arhiva | Mesečni PGN fajlovi, januar od 2018. do 2026. Ovo je primarni, istorijski skup. |
| Arena turnir (tournament.pgn) | Jedan Lichess arena turnir. Skripta extract.py ga je unapred izdvojila iz mesečne arhive. |

### 8.2. Uvlačenje i orkestracija

| Komponenta | Objašnjenje |
|---|---|
| Airflow (standalone) | Pokreće DAG raw_ingestion, ručno, dugmetom. DAG čuva redosled zadataka i ponavlja neuspela učitavanja. |
| create_lakehouse | Prvi zadatak; spark-submit pokreće posao create_lakehouse.py. Posao pravi prazne Delta tabele u sve tri zone. |
| load_archive_month | Devet zadataka, po jedan za mesec, najviše tri istovremeno, sa dva ponovna pokušaja. Python kod čita arhivu preko HTTP-a, raspakuje je i upisuje prvih N partija u HDFS preko WebHDFS-a. |
| check_size | Poslednji zadatak. Prijavljuje grešku ako sirova arhiva nije veća od 300 MB. |
| DAG za paketne poslove (KT3) | Pokretaće paketne Spark poslove redom po zonama. |
| Simulator | Python program koji šalje događaje partija u Kafku ritmom satova. Pokreće ga Docker Compose, a ne Airflow. |
| Kafka (KRaft) | Jedan broker sa temama tournament.moves i tournament.games, po 4 particije. Teme pravi kontejner kafka-init, a ključ game_id čuva redosled poteza partije. |
| Kafka UI | Veb prikaz tema i poruka. Podaci ne prolaze kroz njega. |

### 8.3. Obrada

| Komponenta | Objašnjenje |
|---|---|
| Spark klaster | Master i dva radnika, po 2 jezgra i 2 GB. Izvršava i paketne i tokovske poslove. |
| stream_ingest.py | Stalno pokrenut Structured Streaming posao sa dva upita. Jedan na 30 s upisuje sirove poruke u HDFS, a drugi na 2 s upisuje događaje u PostgreSQL. |
| Paketni poslovi (KT3) | Sirova zona u transformisanu, transformisana u curated i curated u PostgreSQL. U njima su 10 paketnih pitanja i window funkcije. |
| Obrade toka (KT3) | Pet obrada za pitanja u realnom vremenu, sa vremenskim prozorima. Spajaju tok sa curated tabelama po position_key. |

### 8.4. Skladište

| Komponenta | Objašnjenje |
|---|---|
| HDFS | Jedan namenode i dva datanode, sa dve kopije svakog bloka. |
| Delta Lake | Transakcije i šema nad Parquet fajlovima. Zato tok i paketni poslovi mogu bezbedno da rade nad istim tabelama. |
| Sirova zona (raw) | PGN fajlovi po mesecima i tabela tournament_events sa neizmenjenim porukama. |
| Transformisana zona (transformed) | Tabele games i moves, particionisane po mesecu. Tabele postoje, a punjenje je KT3. |
| Curated zona | Tabele opening_book i win_odds. Tabele postoje, a punjenje je KT3. |

### 8.5. Uslužni sloj i metapodaci

| Komponenta | Objašnjenje |
|---|---|
| PostgreSQL serving | Tabela live_events sa događajima i pogled live_board sa trenutnim stanjem svake partije. Paketni rezultati dolaze u KT3. |
| Metabase | BI alat za obe persone. Kontrolne table se prave u KT3. |
| PostgreSQL za metapodatke | Jedan server sa bazama airflow i metabase. Nije deo analitičkih podataka. |
