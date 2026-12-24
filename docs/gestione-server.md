# Gestire un server PachiMud

Il percorso completo per chi apre e tiene acceso un server: installazione, configurazione, primo avvio, primo immortale, backup,
aggiornamenti, arresto, log, sicurezza in rete e guai comuni. I dettagli stanno nei documenti a cui rimanda ogni sezione; questo li
mette in ordine.

## 1. Cosa serve

- Linux (il server usa segnali POSIX, socket Unix e `/proc`; la CI gira su Ubuntu).
- **Docker** (`docker compose` v2 e `buildx`), oppure **Python 3.12 o piu' recente** con [uv](https://docs.astral.sh/uv/).
- **PostgreSQL** (la CI e l'immagine usano la 17) per un server vero; SQLite va bene per prove e server piccoli. Per i backup di
  PostgreSQL serve `pg_dump` della stessa major del server o piu' nuovo.
- **Un mondo.** Il pacchetto `pachimud` e' il motore: contiene i cataloghi e le razze dei mostri, piu' i pacchetti `pachimud.packs.base` (4 razze, 4 classi e le abilita' essenziali) e `pachimud.packs.classic` (che comprende `base` e aggiunge le altre classi, razze e abilita', i social e due zone di soli
  prototipi, `summons` e `survival`), ma nessuna zona giocabile. La zona di prova RavnFjord (stanza iniziale 400001) sta nel repository, in
  `definitions/zones/`, ed e' gia' nell'immagine Docker. Il tuo mondo lo scrivi tu (`docs/contenuti.md`).

## 2. Installazione

### Con Docker

PostgreSQL, gioco ed editor web insieme: `cp .env.example .env`, almeno `POSTGRES_PASSWORD`, poi `docker compose up -d --build`. Tutto il
resto (variabili, volumi, editor, porte) in `docs/docker.md`. Con Docker la configurazione si fa con le variabili di `.env`, non con
`pachimud.yaml`: salta al punto 4.

### Con uv, dal repository (consigliato senza Docker)

Un utente di sistema dedicato e una cartella sua, per esempio `/srv/pachimud`:

```bash
sudo useradd --system --create-home --home-dir /srv/pachimud --shell /usr/sbin/nologin pachimud
sudo -u pachimud -H -s                                # i comandi che seguono come utente pachimud (uv installato per tutti)
git clone https://github.com/ellethee/pachimud.git /srv/pachimud/app
cd /srv/pachimud/app && git checkout v0.1.4          # una versione rilasciata, non `main`
uv sync --frozen --no-dev                             # crea .venv con le versioni esatte di uv.lock
.venv/bin/pachimud --version
```

Cosi' hai anche `pachimud.yaml.example`, la zona RavnFjord e i documenti. Il tuo mondo tienilo **fuori** dalla copia del repository
(per esempio `/srv/pachimud/mondo`, con la struttura di `definitions/`) e aggiungilo con `extra_definition_paths`: gli aggiornamenti
non lo toccano.

### Con uv, solo il pacchetto

Quando la versione e' pubblicata su PyPI, `uv venv /srv/pachimud/.venv && uv pip install --python /srv/pachimud/.venv pachimud==0.1.0`
(oppure il wheel di un rilascio al posto del nome). Il pacchetto non ha `pachimud.yaml.example` ne' zone giocabili: per cominciare,
in una cartella vuota

```bash
pachimud new world      # pachimud.yaml minimo (SQLite) e una zona di tre stanze in definitions/
pachimud db init
pachimud serve          # poi: telnet localhost 6000
```

Per un server vero la configurazione si completa come al punto 3.

## 3. Configurazione (`pachimud.yaml`)

Copia `pachimud.yaml.example` (commentato voce per voce) in `pachimud.yaml`, accanto all'installazione e leggibile solo dall'utente del
gioco (`chmod 600`). I percorsi relativi del file valgono rispetto alla sua cartella. Lo schema completo e' `pachimud.json` fra i JSON
Schema (`pachimud json-schema`); una chiave sconosciuta da' un avviso nel log, non un errore.

Cosa cambiare per forza:

| Chiave | Cosa mettere |
| --- | --- |
| `database_url` | `postgresql+asyncpg://pachimud:${PGPASSWORD}@localhost/pachimud`: `${VARIABILE}` si espande dall'ambiente, la password non sta mai nel file (oppure `~/.pgpass`). SQLite: `sqlite+aiosqlite:///pachimud.db` |
| `host`, `port` | `0.0.0.0` e la porta pubblica (6001 nell'esempio; di serie 6000). `127.0.0.1` se davanti c'e' un proxy (punto 10) |
| `server_name`, `welcome_message`, `default_language` | nome del MUD, benvenuto (`{G}` ... `{x}` sono colori), lingua di chi non ne ha scelta una (`it` o `en`) |
| `start_room` | una stanza che esiste nel tuo mondo: senza, il server non parte |
| `extra_definition_paths`, `extensions` | il tuo mondo e i sistemi opzionali che vuoi (`docs/estensioni-opzionali.md`, `docs/estendere.md`) |
| `livectl` | spento (`enabled: false`) se non usi l'editor web; altrimenti punto 10 e `docs/livectl-pachimud.md` |
| `security` | i default vanno bene con i client collegati direttamente; dietro un proxy leggi `docs/sicurezza.md` |
| `protocols.mssp` | `hostname`, `website` e, solo se vuoi, `contact` (pubblico) per i siti di elenco dei MUD |
| `logging` | `level: INFO`; `file` (di serie `app.log` nella cartella corrente, a rotazione) |

Utili da conoscere: `idle_timeout` (secondi senza input prima di chiudere la connessione, di serie 1800), `linkdead_timeout`,
`pulse_save` (ogni quanto si salva: `docs/backup.md`), `performance.*` (`docs/prestazioni.md`), `pvp`.

Prima di avviare, `pachimud doctor` controlla in una volta configurazione, contenuti, database (raggiungibile e all'ultima versione),
porta e cartelle scrivibili, senza avviare ne' scrivere niente; ogni riga e' `OK`, `AVVISO` o `ERRORE`, con il rimedio, e con un errore esce con 1:

```bash
.venv/bin/pachimud doctor --cfg-path /srv/pachimud/pachimud.yaml
```

Per i soli contenuti (con file e riga di ogni problema):

```bash
.venv/bin/pachimud validate --strict --cfg-path /srv/pachimud/pachimud.yaml
```

## 4. Primo avvio

PostgreSQL: un utente e un database del gioco (la password si chiede in modo interattivo).

```bash
sudo -u postgres createuser --pwprompt pachimud
sudo -u postgres createdb --owner=pachimud pachimud
```

Poi lo schema e il server:

```bash
export PGPASSWORD=...                                  # o ~/.pgpass; mai negli argomenti ne' nei file del repository
.venv/bin/pachimud db init --cfg-path /srv/pachimud/pachimud.yaml     # database vuoto; se ha gia' le tabelle: db upgrade
.venv/bin/pachimud serve --cfg-path /srv/pachimud/pachimud.yaml
```

Il gioco scrive `app.log` (e le segnalazioni `bug`/`idea`/`typo` in `reports/`) nella cartella da cui parte: deve essere scrivibile
dall'utente del gioco. Per tenerlo acceso usa l'unita' systemd di `docs/backup.md` («Riavvio automatico»), con le variabili segrete in un
file a parte:

```ini
# in [Service], oltre a quanto e' in docs/backup.md
EnvironmentFile=/etc/pachimud/env        # PGPASSWORD=... e LIVECTL_TOKEN=...; proprietario root, chmod 600
```

Collegati con `telnet <host> <porta>` (o un client MUD) e crea account e personaggio. Con Docker l'entrypoint fa da solo `db init` o
`db upgrade`.

## 5. Il primo immortale

Immortale e' un personaggio con il livello piu' alto fra le sue classi **sopra 50**. Nessun giocatore e' promosso da solo: il primo si
fa dalla riga di comando con `pachimud db promote`, gli altri li promuove lui in gioco con `advance` (livello 59, al massimo fino a 59).

1. Crea il personaggio collegandoti, poi esci con `quit`. Deve essere **fuori dal gioco**: il gioco salva il personaggio che ha in
   memoria e coprirebbe la modifica (il comando non puo' saperlo e lo ricorda a ogni uso). Un personaggio caduto senza `quit` resta
   nel mondo `linkdead_timeout` secondi (15 minuti di serie): aspetta o riavvia il gioco. Il gioco puo' restare acceso.
2. Portalo a 60 (il livello piu' alto: tutti i comandi degli immortali sono fra 51 e 59):

   ```bash
   .venv/bin/pachimud db promote Nome 60 --cfg-path /srv/pachimud/pachimud.yaml
   # con Docker: docker compose exec pachimud pachimud db promote Nome 60 --cfg-path /tmp/pachimud.yaml
   ```

   Porta a quel livello **tutte** le sue classi (un multiclasse le tiene tutte), mette `level` al piu' alto e l'esperienza almeno a
   quella del livello, come `advance`; punti ferita, mana e pratiche restano quelli di prima (a un immortale non servono). Stampa
   cosa ha cambiato (`Nome: class_levels: {'warrior': 1} -> {'warrior': 60}`). Rifiuta, senza toccare nulla, un personaggio che non
   c'e', un livello fuori da 1-60 o piu' basso di quello che ha gia'.

3. Rientra: `world` ora mostra anche le metriche, `wizhelp` i comandi degli immortali.

I livelli dei comandi degli immortali stanno in `definitions/commands/wiz.yaml` e si cambiano da uno strato di contenuti
(`docs/contenuti.md`, «Comandi»).

## 6. Backup e ripristino

`pachimud db backup --cfg-path ... --out-dir /srv/backup/pachimud` ogni giorno (cron o timer), sempre prima di un aggiornamento, e
ogni tanto un ripristino di prova su un database nuovo. Comandi, frequenza, ripristino per PostgreSQL, SQLite e Docker, e cosa si perde
in un crash: `docs/backup.md`.

## 7. Aggiornare a una nuova versione

Prima leggi il `CHANGELOG.md` della versione nuova: fino alla 1.0 una versione minore puo' chiedere modifiche a contenuti,
configurazione o estensioni (sezione «Note di migrazione»).

```bash
sudo systemctl stop pachimud                          # avvisa, salva tutti; nel log "Arresto: tutto salvato", uscita 0
.venv/bin/pachimud db backup --cfg-path /srv/pachimud/pachimud.yaml --out-dir /srv/backup/pachimud
git fetch --tags && git checkout v0.2.0 && uv sync --frozen --no-dev        # dal repository
# oppure, solo il pacchetto: uv pip install --python /srv/pachimud/.venv pachimud==0.2.0
.venv/bin/pachimud validate --strict --cfg-path /srv/pachimud/pachimud.yaml  # i tuoi contenuti con lo schema nuovo
.venv/bin/pachimud db upgrade --cfg-path /srv/pachimud/pachimud.yaml         # migrazioni dello schema
.venv/bin/pachimud db names --cfg-path /srv/pachimud/pachimud.yaml          # personaggi con un nome che ora e' vietato (sola lettura)
sudo systemctl start pachimud                         # poi entra con un personaggio e guarda il log
```

Con Docker: backup con `pg_dump` dal container, `git fetch --tags && git checkout v0.2.0 && docker compose up -d --build` (le
migrazioni le lancia l'entrypoint). Le zone nuove dell'immagine non entrano da sole nel volume dei contenuti (`docs/docker.md`).

**Tornare indietro.** Ferma il gioco, rimetti la versione di prima (`git checkout <tag di prima> && uv sync --frozen --no-dev`, o `pachimud==<versione di prima>`,
o il tag vecchio con Docker) e **ripristina il backup** fatto prima dell'aggiornamento (`docs/backup.md`, «Ripristino»): il codice vecchio
non conosce lo schema nuovo. Le migrazioni hanno anche il downgrade, ma il backup e' la strada sicura.

## 8. Arresto e riavvio

- `systemctl stop|restart pachimud` o `docker compose stop|restart pachimud`: SIGTERM, il gioco avvisa, salva tutti ed esce entro
  `performance.shutdown_timeout` (20 s). Il gestore deve aspettare di piu' (`TimeoutStopSec=30`, `stop_grace_period: 30s`).
- Dal gioco, un immortale di livello 58: `shutdown` (resta spento, uscita 0), `shutdown reboot` (uscita 75, il gestore lo rilancia),
  `shutdown 300` con conto alla rovescia, `shutdown cancel`.
- Uscita 1: qualcosa non si e' salvato; il log dice cosa (`Arresto: NON salvati: ...`).

Codici d'uscita, unita' systemd e politica di riavvio di Docker: `docs/backup.md` («Arresto pulito», «Riavvio automatico»).

## 9. Log e metriche

Il log va su stderr (il journal con systemd, `docker compose logs` con Docker) e nel file `logging.file`. Ogni 5 minuti una riga
`Metriche:` (giocatori, comandi, errori, login, salvataggi, p95 dei pulse, memoria); gli immortali vedono le stesse metriche con `world`
e ricevono le righe `Sysmess:` quando un salvataggio o un comando fallisce. Come filtrarle, limitare la crescita del log, il controllo
di salute e `livectl perf.stats` per un monitoraggio esterno: `docs/osservabilita.md`. Quanti giocatori regge una macchina:
`docs/prestazioni.md`.

## 10. Sicurezza in rete

- **Firewall**: dall'esterno solo la porta del gioco (ed eventualmente quella TLS). PostgreSQL ascolta solo in locale
  (`listen_addresses = 'localhost'`) o, con Docker, resta senza porte pubblicate.
- **TLS**: il gioco parla telnet in chiaro e non ha TLS proprio. Per offrirlo metti davanti un terminatore TLS (stunnel, HAProxy o
  nginx `stream`) su un'altra porta, che inoltra a `127.0.0.1:<porta>`. Attenzione: dietro un proxy tutti i client hanno l'IP del
  proxy, e `127.0.0.1` e' in `exempt_ips` di serie (niente limiti per IP). Leggi «Dietro un proxy o Docker» in `docs/sicurezza.md` e
  scegli i limiti di conseguenza, oppure attiva il protocollo PROXY (`protocols.proxy_protocol_from`, stesso documento).
- **Canale live (`livectl`)**: e' un socket Unix, non una porta di rete; tienilo spento se non usi l'editor. Se lo accendi:
  `socket_path` assoluto in una cartella dell'utente del gioco, non leggibile da altri; `LIVECTL_TOKEN` di almeno 32 caratteri casuali
  (`openssl rand -hex 32`) solo nell'ambiente del processo; `allow_write: false` finche' non serve. Il gioco crea il socket con permessi
  0600 e controlla l'UID di chi si collega: l'editor deve girare con lo stesso utente (`docs/livectl-pachimud.md`).
- **Editor web**: solo su `127.0.0.1`, e da fuori dietro un reverse proxy con HTTPS (`docs/docker.md`, «Sicurezza»).
- **Segreti**: password del database e token nell'ambiente (`EnvironmentFile`, `.env` di Docker), mai in `pachimud.yaml` ne' negli
  argomenti dei comandi. Il gioco non scrive mai nel log password ne' argomenti dei comandi (`docs/sicurezza.md`).
- **Abusi**: blocco dei login sbagliati, limiti di connessioni, account e comandi sono accesi di serie (`docs/sicurezza.md`).

## 11. Guai comuni

| Sintomo | Causa e rimedio |
| --- | --- |
| `La zona della stanza iniziale N non si e' caricata` all'avvio | `start_room` non esiste nei contenuti caricati: `pachimud validate --cfg-path ...` dice quale stanza e perche' (zone mancanti, `extra_definition_paths` sbagliato) |
| `Errore: ... password ...` da `pachimud db` | manca la password: `PGPASSWORD` nell'ambiente, `~/.pgpass` o `${VARIABILE}` in `database_url` |
| `Il database ha gia' delle tabelle: usa pachimud db upgrade` | `db init` e' solo per un database vuoto |
| `address already in use` | la porta e' occupata (un'altra istanza ancora accesa?) |
| `livectl non attivo: ...` nel log | `LIVECTL_TOKEN` assente o corto, o `socket_path` non assoluto; il gioco parte lo stesso |
| un giocatore non riesce piu' a entrare | blocco per password sbagliate (WARNING nel log con IP e account): scade da solo, i contatori sono in memoria e si azzerano al riavvio |
| `Unable to configure handler 'file'` o `Logging error` | la cartella di lavoro (o `logging.file`) non e' scrivibile dall'utente del gioco |
| `database is locked` con SQLite | troppe scritture insieme: per un server con molti giocatori usa PostgreSQL (`docs/prestazioni.md`) |
| `pg_dump: error: aborting because of server version mismatch` | `pg_dump` piu' vecchio del server: installa il client della stessa major (`docs/backup.md`) |
| uscita con codice 1 all'arresto | qualcosa non si e' salvato: il log elenca personaggi, stanze e account (`docs/backup.md`) |
| il container e' `unhealthy` | il loop del gioco e' bloccato o il processo e' morto: log e `docs/osservabilita.md`, «Controllo di salute» |
| la build Docker fallisce | `docs/docker.md`, «Se la build fallisce» |
| un contenuto non si comporta come previsto | `pachimud validate --strict` (file e riga di ogni problema), `docs/contenuti.md` |
