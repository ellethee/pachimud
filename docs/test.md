# Test

`uv run pytest -q` lancia tutta la suite. Non serve `pachimud.yaml`: ogni test che ha bisogno di una configurazione se la scrive in
una cartella temporanea (fixture `make_cfg`/`cfg_path`, derivate da `pachimud.yaml.example`).

## Il database dei test: SQLite o PostgreSQL

I test che toccano il database lo prendono dalle fixture `db_url` (un database vuoto) ed `empty_db` (uno nuovo a ogni chiamata),
in `tests/conftest.py` e `tests/testdb.py`. Di serie e' un file SQLite temporaneo; con la variabile `PACHIMUD_TEST_DATABASE_URL` e'
quel database PostgreSQL. Questi test hanno il marker `postgres`, messo da solo a chi usa le fixture:

- la catena alembic completa con le estensioni di `pachimud.yaml.example`: `pachimud db upgrade` su un database vuoto, downgrade fino
  alla base e di nuovo upgrade; lo schema di `db upgrade` confrontato con quello di `db init` (tabelle, colonne, tipi principali,
  nullable, chiavi esterne) (`tests/test_db_migrations.py`);
- le migrazioni con dati (stato delle estensioni in `ext_*`, banca, dalla prima revisione all'ultima), `db init` e `db copy`
  (`tests/test_ext_migrations.py`, `tests/test_database.py`);
- i test d'integrazione col server vero (`tests/integration/`), compresi quelli di `test_shutdown.py` che avviano `pachimud serve` in un
  sottoprocesso (SIGTERM/SIGINT con giocatori collegati, comando `shutdown` con livelli, conto alla rovescia, `cancel`, `reboot` e codici
  d'uscita, SIGKILL, database bloccato o che rifiuta le scritture all'arresto, backup a server acceso e ripristino) e
  `test_save_failures.py` (salvataggi che falliscono a meta', timeout, `quit` col database giu', avvisi agli immortali).

Un test nuovo che legge o scrive il database usa `db_url` (o `empty_db`) e le funzioni di `tests/testdb.py` (`rows`, `insert_row`,
`run_on_db`, `schema`), che valgono per entrambi: niente `sqlite3` diretto, o il test gira solo su SQLite.

### Provarli su PostgreSQL in locale

Ogni test svuota il database (ricrea lo schema `public`): serve un database usa-e-getta, e il nome deve cominciare con `pachimud_ci`
(altrimenti pytest si ferma subito). Mai il database di lavoro.

```bash
createdb -h localhost pachimud_ci_prova
PACHIMUD_TEST_DATABASE_URL=postgresql+asyncpg://$USER@localhost/pachimud_ci_prova uv run pytest -q -m postgres
dropdb -h localhost pachimud_ci_prova
```

La password, se serve, va in `~/.pgpass` o in `PGPASSWORD`, non nell'URL. Con la variabile si puo' lanciare anche tutta la suite
(`uv run pytest -q`): i test col marker vanno su PostgreSQL, gli altri restano come sono.

## Tetti di prestazione (`-m perf`)

`tests/test_perf_budget.py` ha il marker `perf` ed e' escluso di serie (`addopts = "-m 'not perf'"` in `pyproject.toml`): i tempi
dipendono dalla macchina e la suite non deve rallentare. Si lancia con `uv run pytest -q -m perf` (`-s` stampa le misure; un altro `-m`
sostituisce quello di `addopts`). Con un carico piccolo e fisso (Ravnfjord e 20 zone sintetiche di `tools/bench_perf.py`; 50 giocatori
telnet su SQLite) controlla che reset delle zone, giro dei mob, round di combattimento (50 mob; 50 giocatori nella stessa stanza, e quanto quel round blocca il loop),
salvataggio periodico di 50 personaggi e pulse del Ticker restino sotto soglie circa 5 volte le misure: come sono state scelte e i numeri
sono in `docs/prestazioni.md`. La prova di carico completa (client simulati, minuti di gioco) e' `tools/load_test.py`, fuori da pytest.

## CI

`.github/workflows/ci.yml` ha due job:

- `check` (Python 3.12 e 3.14): tutta la suite su SQLite, pyright, `pachimud validate --strict`, `locale check`, schemi JSON;
- `postgres`: un servizio PostgreSQL (immagine ufficiale fissata, la stessa major di `compose.yaml`) e `pytest -m postgres` con
  `PACHIMUD_TEST_DATABASE_URL` che lo punta. Installa anche `pg_dump`/`pg_restore` della stessa major per i test di backup e
  ripristino, che si saltano (non falliscono) se mancano o sono piu' vecchi del server (`testdb.pg_tools_problem`).

## Errori delle migrazioni trovati su PostgreSQL (corretti)

Il job `postgres` ha trovato due errori reali, corretti il 2026-12-02:

- il downgrade di `1d51263b0036` ricreava `mob_instance` con `sa.DATETIME()`, tipo che PostgreSQL non ha: ora `sa.DateTime()`, e il
  downgrade arriva fino alla base anche su PostgreSQL;
- `f3c6d8e0a2b4` creava `board_message.created_at` e `mail_message.created_at` senza fuso, mentre i modelli (`UTCDateTime`) e `db init`
  li vogliono con fuso: l'ora di bacheche e posta si spostava del fuso del server. La migrazione `c4e8a1f6b3d7` li porta a
  `TIMESTAMP WITH TIME ZONE` (solo PostgreSQL; su SQLite il tipo non conta).
