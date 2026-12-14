# PachiMud con Docker

`compose.yaml` avvia tre servizi: **PostgreSQL**, il **server di gioco** (`pachimud`) e l'**editor web** (`pachimudeditor`).

> **Stato (2026-11-21):** provato con Docker 29 e `docker compose` 2.40 (progetto `pachimud-test`, porte 16101 e 18123): `up -d --build`
> con PostgreSQL, `db init`, semina dei contenuti, telnet con creazione di account e personaggio, livectl (`hello`,
> `content.validate`, `content.reload`, `board.list`), editor (home 200; con `EDITOR_SOURCE=local` anche le rotte nuove
> `/api/content/shops`, `/inns`, `/boards` rispondono 401 senza login), riavvio con i dati intatti e `docker compose stop` che salva
> i personaggi. Sia l'editor da PyPI sia quello da `EDITOR_SOURCE=local` si costruiscono e partono.

### Prerequisiti

`docker compose` (v2) e `docker buildx` (BuildKit) sono necessari. Su Ubuntu il pacchetto `docker.io` non li include:
`sudo apt install docker-compose-v2 docker-buildx`. Il gruppo `docker` va assegnato all'utente (poi nuovo login).

## Primo avvio

```bash
cp .env.example .env
$EDITOR .env             # almeno POSTGRES_PASSWORD (openssl rand -hex 24); per l'editor "live" anche LIVECTL_TOKEN (openssl rand -hex 32)
docker compose up -d --build
docker compose logs -f pachimud
```

Nota: `up -d --build` ricrea sempre il container del gioco (l'immagine ricostruita, anche tutta in cache, ha un ID nuovo) e quindi lo
riavvia, salvando i personaggi. Se non hai cambiato nulla basta `docker compose up -d`.

All'avvio `pachimud` attende PostgreSQL, crea lo schema (`pachimud db init` se il database e' vuoto, altrimenti `db upgrade`),
copia i contenuti del mondo (`definitions/`, zona RavnFjord) nel volume `pachimud-content` e avvia il server. Telnet:
`telnet localhost 6001` (porta `PACHIMUD_PORT`). L'editor: <http://127.0.0.1:8123> (`EDITOR_PORT`).

### Account dell'editor

L'editor parte senza utenti. Il primo si crea a mano (la password si chiede in modo interattivo, non va mai negli argomenti):

```bash
docker compose exec -it pachimudeditor pachimudeditor users create
```

### Il primo immortale

Un account e un personaggio si creano collegandosi (telnet). Per renderlo immortale (livello sopra 50) si usa `pachimud db promote`
nel container del gioco; il personaggio non deve essere collegato (un link dead resta nel mondo 15 minuti: aspetta o riavvia
`pachimud`), o il prossimo salvataggio rimette i valori di prima:

```bash
docker compose exec pachimud pachimud db promote NomePersonaggio 60 --cfg-path /tmp/pachimud.yaml
```

Porta a 60 tutte le classi del personaggio (`docs/gestione-server.md`, «Il primo immortale»). Una volta immortale, con `advance` si
portano gli altri personaggi di livello.

## Servizi, porte e volumi

| Servizio | Porta | Note |
| --- | --- | --- |
| `postgres` | nessuna pubblicata | raggiungibile solo dagli altri servizi (rete `interna`) |
| `pachimud` | `PACHIMUD_BIND:PACHIMUD_PORT` -> 6001 (telnet) | di serie `0.0.0.0:6001` |
| `pachimudeditor` | `EDITOR_BIND:EDITOR_PORT` -> 8123 (HTTP) | di serie **solo** `127.0.0.1:8123` |

| Volume | Contenuto |
| --- | --- |
| `pg-data` | dati di PostgreSQL |
| `pachimud-content` | `/data/definitions`: zone e contenuti del mondo, scritti anche dall'editor |
| `pachimud-run` | `/run/pachimud`: il socket del canale live (`livectl`) fra gioco ed editor |
| `editor-work` | cartella di lavoro dell'editor: utenti, secret key (`.env`), configurazione generata |

`./content` (cartella accanto a `compose.yaml`, montata in sola lettura su `/content`) e' facoltativa: se ha dei file, viene aggiunta a
`extra_definition_paths` (stessa struttura di `definitions/`: gli elementi con lo stesso id sostituiscono quelli del mondo).
I contenuti del volume vengono copiati **solo al primo avvio**: se aggiorni l'immagine con nuove zone, copiale a mano nel volume
o usa un volume nuovo.

Tutta la configurazione del gioco arriva da variabili d'ambiente (`.env`, vedi `.env.example`): il file `pachimud.yaml` dentro il
container e' **generato a ogni avvio** da `docker/pachimud.yaml.template`, e `pachimudeditor.yaml` da `docker/editor.yaml.template`;
non modificarli nel container. Per cambiare opzioni non esposte come variabili edita i template e ricostruisci. Il nome del server e il
messaggio di benvenuto stanno fra virgolette doppie nel YAML: non usarne dentro (`"`).

## L'editor

- Si installa da **PyPI** (`pachimudeditor` e `pachimudeditor-adapter-pachimud`, ultima versione; fissala con `EDITOR_VERSION` e
  `ADAPTER_VERSION`, per esempio `==0.1.2`). La versione su PyPI puo' non avere ancora i campi nuovi del gioco (clima delle zone,
  negozi, uscite speciali, ...): se mancano, costruisci l'editor dalla cartella sorella con `EDITOR_SOURCE=local` e
  `EDITOR_SRC_DIR=../pachimudeditor` (il frontend deve essere gia' buildato in `src/pachimudeditor/static`). Del contesto si copiano
  solo `pyproject.toml`, `README.md`, `LICENSE`, `src/` e `adapters/` (non `.venv`, `.git`, `.env`, database, `node_modules`), si toglie
  il blocco `LOCAL-DEV` del `pyproject.toml` e si installano le wheel. Quello che e' nella cartella (anche non committato) entra
  nell'immagine: controlla `git status` dell'editor prima di costruirla per qualcosa che condividi.
- Legge e scrive i YAML nel volume `pachimud-content` e legge account e personaggi dal database `pachimud` (stesse credenziali).
- Con `LIVECTL_TOKEN` (almeno 32 caratteri) gioco ed editor comunicano sul socket del volume `pachimud-run` ("ricarica nel gioco"). Il
  socket e' leggibile solo dall'utente del container (uid 10001, lo stesso nei due servizi). `LIVECTL_ALLOW_WRITE=true` abilita anche
  le scritture dal canale live.
- Le modifiche ai YAML hanno effetto al riavvio del gioco (`docker compose restart pachimud`), oppure subito con il canale live.

## Copiare i dati da un database esistente

Da un file SQLite del gioco (account e personaggi; il database di destinazione deve avere le tabelle ed essere vuoto, e l'entrypoint le
crea):

```bash
docker compose run --rm -v "$PWD/pachimud.db:/src/pachimud.db:ro" pachimud \
  pachimud db copy /src/pachimud.db --cfg-path /tmp/pachimud.yaml
```

Da un PostgreSQL esistente: `pg_dump --format=custom pachimud > pachimud.dump` e poi

```bash
docker compose exec -T postgres pg_restore -U pachimud -d pachimud --clean --if-exists < pachimud.dump
```

Dopo il ripristino l'entrypoint al riavvio esegue `pachimud db upgrade` e porta lo schema all'ultima versione.

## Backup, aggiornamento, arresto

```bash
docker compose exec -T postgres pg_dump -U pachimud --format=custom pachimud > backup-$(date +%F).dump   # backup
git pull && docker compose up -d --build        # aggiornamento (le migrazioni partono da sole all'avvio del gioco)
docker compose down                              # ferma tutto, i volumi restano; `down -v` li CANCELLA
```

All'arresto (`SIGTERM` di `docker compose stop`/`down`) il gioco avvisa i giocatori, salva tutti i personaggi ed esce con 0 entro
`performance.shutdown_timeout` (20 s); `stop_grace_period: 30s` in `compose.yaml` gli lascia il tempo prima del SIGKILL di Docker. Fai
il backup **prima** di ogni aggiornamento: l'upgrade modifica lo schema. Frequenza, ripristino su un database nuovo e prova di avvio:
`docs/backup.md`.

### Spegnere o riavviare dal gioco (`shutdown`)

Un immortale di livello 58 puo' spegnere (`shutdown`) o riavviare (`shutdown reboot`) il gioco, anche con un conto alla rovescia
(`shutdown 300`, `shutdown cancel`; dettagli in `docs/backup.md`). Il processo esce con **0** dopo `shutdown`, con **75** dopo
`shutdown reboot`, con **1** se qualcosa non si e' salvato o in un crash. Per questo il servizio `pachimud` ha `restart: on-failure`
(postgres e l'editor restano `unless-stopped`):

| Uscita | Con `on-failure` | Con `unless-stopped` |
| --- | --- | --- |
| `shutdown` (0) | resta spento | riparte (diventa un riavvio) |
| `shutdown reboot` (75), salvataggi falliti (1), crash | riparte | riparte |
| `docker compose stop` | resta spento | resta spento |
| riavvio della macchina o di Docker | **non** riparte da solo | riparte |

Con `on-failure`, quindi, al boot il gioco va riacceso: `docker compose up -d` da un'unita' systemd (`Type=oneshot`,
`RemainAfterExit=yes`, `After=docker.service`, `WorkingDirectory=` la cartella di `compose.yaml`) o da `@reboot` di cron. Se preferisci
che riparta sempre, rimetti `restart: unless-stopped`: `shutdown` allora riavvia e lo spegnimento vero resta `docker compose stop
pachimud`.

## Sicurezza

- **PostgreSQL non e' pubblicato**: non aggiungere `ports:` al servizio `postgres`.
- `.env` contiene password e token: e' ignorato da git e dal contesto di build (`.dockerignore`). Non committarlo.
- Le password finiscono in un URL: usa solo caratteri alfanumerici (`openssl rand -hex 24`).
- Il limite di tentativi di login e di connessioni (`security:` in `pachimud.yaml`) guarda l'IP del socket: dal tuo host puoi comparire
  con quello del gateway Docker e non con `127.0.0.1`. Vedi `docs/sicurezza.md`.
- L'editor e' pubblicato solo su `127.0.0.1`. Per usarlo da altre macchine metti davanti un reverse proxy con HTTPS: l'editor puo'
  scrivere i contenuti del gioco e (con il canale live) agire sul server.
- `LIVECTL_TOKEN` e' un segreto: almeno 32 caratteri casuali; il gioco lo legge e lo toglie dall'ambiente del processo.
- I processi nei container girano come utente non root (uid 10001).

## Se la build fallisce

- **`python:3.14-slim` non disponibile**: cambia `PYTHON_VERSION` (`--build-arg PYTHON_VERSION=3.13` per il gioco; l'editor
  richiede 3.14 o superiore).
- **`ghcr.io/astral-sh/uv:0.11`** non trovata: usa un'altra versione di `uv` compatibile con `uv.lock` (il progetto richiede
  `uv_build>=0.11.28,<0.14`).
- **`uv sync --frozen` fallisce**: `uv.lock` non e' aggiornato, esegui `uv lock` e riprova.
- **L'editor non vede i campi nuovi**: vedi sopra, `EDITOR_SOURCE=local`. Con l'ultimo editor su PyPI (0.1.1) l'editor segnala nel log
  `unknown_required_column` per le colonne nuove di `player_character` (descrizione, inventario, costo del rent): e' lo schema piu'
  vecchio dell'editor, i personaggi creati dal gioco funzionano.
- **`docker: unknown command: docker compose` / `buildx`**: vedi "Prerequisiti".
- **`app.log` non scrivibile**: il server scrive `app.log` nella cartella corrente; nell'immagine e' un link a `/dev/null`
  (`WORKDIR /var/log/pachimud`), i log sono su stdout (`docker compose logs`).

## Log, metriche e stato di salute

Il log del gioco e' quello di Docker (`docker compose logs -f pachimud`); ogni 5 minuti ha una riga `Metriche:` con giocatori, comandi,
login, salvataggi, durate dei pulse e memoria. Il `HEALTHCHECK` dell'immagine aspetta il primo byte del gioco sulla porta telnet, quindi
il container diventa `unhealthy` anche con il processo vivo ma il loop bloccato (`docker compose ps`). Come filtrare il log, limitarne la
crescita e cosa vedono gli immortali in gioco: `docs/osservabilita.md`. I log dei container ruotano da soli (`logging:` di
`compose.yaml`: 10 MB e 5 file per servizio, `LOG_MAX_SIZE` e `LOG_MAX_FILES` in `.env`).
