# Persistenza, arresto, backup e ripristino

Come il gioco salva i dati, cosa si puo' perdere quando il processo muore, come si ferma senza perdere nulla e come si fanno e si
provano i backup. Provato il 2026-12-02 su SQLite e PostgreSQL 18 (test in `tests/integration/test_shutdown.py` e
`tests/integration/test_save_failures.py`).

## Quando si salva

| Cosa | Quando | Dove |
| --- | --- | --- |
| Personaggio (riga di `player_character`: statistiche, oro, inventario, equipaggiamento, cassetta, effetti...) e stato delle estensioni (`ext_*`, per esempio le rune) | salvataggio periodico ogni `pulse_save` pulse (1200 = **5 minuti**), solo chi e' cambiato; `save`; `quit`/`rent` e caduta della connessione; uscita di un link dead; arresto | `Character.save_to_db` |
| Oggetti a terra delle stanze `SAVE_ROOM` | stesso giro periodico; arresto | `zone/room/saved.py` |
| Contatori degli obiettivi (per account) | stesso giro periodico; arresto | `objectives/service.py` |
| Account, banca, posta, bacheche, clan, mercato | subito, dal comando che li cambia | ognuno nella sua transazione |

Un personaggio si salva **in una sola transazione**: la riga e gli stati `ext_*` cambiati insieme, o niente (e con lui chi ha appena
scambiato oggetti o monete con lui, vedi «Cosa si perde in un crash»). Un errore o un crash a
meta' non lasciano mai, per esempio, l'oggetto sacrificato tolto senza le rune avute in cambio. Due salvataggi dello stesso
personaggio non si sovrappongono (un lock per personaggio: periodico, `save`, logout e arresto si mettono in fila).

Il salvataggio periodico gira in un task a parte (il Ticker non aspetta il database), `performance.save_concurrency` personaggi alla
volta, ognuno entro `performance.save_timeout` secondi (`docs/prestazioni.md`). Una modifica fatta mentre il database sta scrivendo
resta da salvare al giro dopo.

## Se il database da' errore o non risponde

- Ogni personaggio ha la sua transazione: un errore (o un timeout) su uno **non ferma gli altri**. Il log dice chi:
  `salvataggio periodico di 'Ann' fallito` con l'errore.
- Il personaggio resta "da salvare" e il giro dopo **ritenta**, finche' il database torna.
- `quit` (o la caduta della connessione) con il salvataggio fallito: il personaggio **resta nel mondo** come link dead e il salvataggio
  periodico ritenta; se il giocatore rientra ritrova il personaggio in memoria, aggiornato. Un link dead che scade col database giu'
  resta finche' il salvataggio non riesce. (Fa eccezione `linkdead_timeout: 0`: li' il personaggio esce comunque.)
- Con PostgreSQL ogni query ha il tetto `save_timeout` (`command_timeout` di asyncpg); con SQLite c'e' il `busy_timeout` di 30 s.
- Stanze `SAVE_ROOM` e obiettivi fanno lo stesso: restano da salvare e si ritentano al giro dopo (log `SAVE_ROOM: salvataggio fallito`,
  `obiettivi: salvataggio fallito per l'account N`).
- Le colonne intere sono a 32 bit: un valore oltre 2.147.483.647 farebbe fallire ogni salvataggio. Per questo monete, banca, esperienza e
  punti quest di un personaggio restano tra 0 e 2.147.483.647 (`MAX_COUNTER`): chi supera il tetto si ferma li'
  e il log lo dice (`WARNING gold di Ann: ... fuori da 0..2147483647`); un accredito bancario a un conto offline che non ci sta si rifiuta.

### Avvisi agli immortali

Gli immortali collegati (livello 51 e oltre) vedono in gioco i salvataggi periodici che falliscono, con le righe `Sysmess:`
(`server.save_alert.*` nei cataloghi), senza esserne inondati (`server/save_alerts.py`):

- alla fine di un giro, **un avviso per tipo** (personaggi, stanze `SAVE_ROOM`, obiettivi degli account) con chi ha **appena
  cominciato** a fallire: `Sysmess: salvataggio periodico fallito per i personaggi: Ann, Bob. Il gioco ritenta a ogni giro.`;
- finche' una cosa continua a fallire non si ripete; chi comincia a fallire dopo ha il suo avviso al giro in cui succede;
- quando torna a salvarsi, un avviso di ripristino: `Sysmess: di nuovo salvati i personaggi: Ann, Bob.`

Valgono solo per il salvataggio periodico (ogni `pulse_save`); `save`, `quit` e l'arresto lo dicono gia' al giocatore o nel log. I
mortali non vedono nulla. Il log resta la fonte completa (ogni errore con il suo traceback).

## Cosa si perde in un crash

Un crash (SIGKILL, OOM killer, macchina spenta, `docker kill`) perde **le modifiche fatte dopo l'ultimo salvataggio riuscito** di ogni
personaggio, e solo quelle:

- al massimo **l'intervallo di salvataggio** (`pulse_save`: 5 minuti di serie) piu' la durata del giro di salvataggio; chi ha fatto
  `save`, `quit` o e' caduto da poco perde meno;
- **nessun personaggio a meta'**: il database ha sempre l'ultimo salvataggio intero (un salvataggio interrotto dal crash e' annullato
  dal database); al riavvio il personaggio si carica normalmente;
- **passaggi fra due giocatori** (`give` di oggetti e di monete, `market accept`, il premio di una sfida): non si duplicano e non
  spariscono. Chi sposta qualcosa da A a B li lega (`Character.link_for_save`) e da quel momento **ogni** salvataggio di uno dei due
  (periodico, `save`, `quit`, arresto, un comando di banca) scrive i due personaggi, righe e stati `ext_*`, **nella stessa transazione**:
  un crash prima del commit lascia tutti e due com'erano prima del passaggio, uno dopo li lascia tutti e due com'erano dopo. Se il
  database da' errore il legame resta e si riprova insieme (il giro periodico mette tutti e due nell'errore, nel log e nell'avviso
  agli immortali, come ogni salvataggio fallito); nessuna modifica fatta dopo l'istantanea si perde. I lock di salvataggio dei
  personaggi legati si prendono sempre nello stesso ordine (niente deadlock) e le righe si fotografano senza `await` in mezzo. Restano
  fuori solo i trasferimenti che passano per piu' transazioni volute (il `credit` di banca: paga prima chi invia e poi accredita,
  con rimborso; un crash fra le due scritture puo' far perdere monete, mai crearle) e quelli verso i mob (non si salvano);
- stanze `SAVE_ROOM` e obiettivi: lo stesso intervallo;
- account, banca, posta, bacheche, clan, mercato: niente (si scrivono subito).

Per perdere meno, abbassa `pulse_save` (per esempio 240 = 1 minuto): il giro scrive solo chi e' cambiato, il costo sul Ticker e' nullo
(task a parte) e quello sul database e' di una transazione per personaggio cambiato.

Una transazione confermata non si perde nemmeno a macchina spenta di colpo, con le impostazioni di serie: SQLite in WAL con
`synchronous` FULL (il default, PachiMud non lo cambia) e PostgreSQL con `fsync` e `synchronous_commit` attivi. Su dischi o volumi che
mentono sul flush (alcune VM, NFS) questa garanzia non vale: per questo servono i backup.

## Arresto pulito

`SIGTERM` (`kill`, systemd, `docker stop`/`docker compose stop`), `SIGINT` (Ctrl-C) e il comando di gioco `shutdown` (sotto)
fermano il gioco in ordine; i segnali anche se arrivano durante l'avvio:

1. il Ticker si ferma (il salvataggio periodico in corso e' annullato: la sua transazione non lascia nulla a meta');
2. ogni giocatore riceve l'avviso (`server.shutdown`: "Il gioco si sta spegnendo: il tuo personaggio viene salvato. A presto!";
   dopo `shutdown reboot` `server.reboot`: "Il gioco si sta riavviando...");
3. la porta si chiude e le connessioni pure: i comandi ancora nel buffer (e quelli in attesa di un `WAIT_STATE`) non si eseguono, cosi'
   nessuna modifica arriva dopo il salvataggio;
4. si salvano tutti i personaggi (collegati e link dead, `save_concurrency` alla volta, stato delle estensioni compreso), le stanze
   `SAVE_ROOM` e gli obiettivi.

Tutto entro `performance.shutdown_timeout` secondi (20 di serie). Codici d'uscita:

| Codice | Quando |
| --- | --- |
| **0** | arresto (segnale o `shutdown`) con tutto salvato |
| **75** | `shutdown reboot` con tutto salvato (`REBOOT_EXIT_CODE`, `EX_TEMPFAIL` di `sysexits.h`): il gestore del processo deve rilanciarlo |
| **1** | qualcosa non e' stato salvato (anche dopo un `reboot`), arresto oltre il tempo massimo, crash |

Con 1 il log dice cosa manca: `Arresto: NON salvati: personaggi: Ann; stanze SAVE_ROOM: 3001; obiettivi degli account: ann.` (o
`Salvataggio di X interrotto` se e' scaduto il tempo); se e' tutto a posto `Arresto: tutto salvato (personaggi, stanze SAVE_ROOM,
obiettivi).` Se anche la chiusura finale si blocca, dopo `shutdown_timeout` + 5 secondi l'uscita e' forzata (sempre con 1). Un secondo
Ctrl-C non interrompe l'arresto.

Il tempo massimo va tenuto sotto quello del gestore del processo, che dopo manda SIGKILL:

- Docker: `stop_grace_period: 30s` per il servizio `pachimud` in `compose.yaml` (il default di Docker sarebbe 10 s);
- systemd: `TimeoutStopSec=30` (il default e' 90 s), `KillSignal=SIGTERM` (di serie).

### Il comando `shutdown` (dal gioco)

Per chi ha almeno il livello **58** (`SILLYLORD`; il livello sta in
`definitions/commands/wiz.yaml` e si cambia da li' o da uno strato di contenuti):

| Sintassi | Effetto |
| --- | --- |
| `shutdown` | "Spegnimento ordinato da X." a tutti, poi l'arresto ordinato; esce con 0 |
| `shutdown reboot` | "Riavvio ordinato da X." a tutti, poi l'arresto ordinato; esce con 75 e il gestore lo rilancia |
| `shutdown [reboot] <secondi>` | conto alla rovescia annunciato a tutti subito e a 600, 300, 120, 60, 30, 10 e 5 secondi dalla fine, poi come sopra |
| `shutdown cancel` | annulla il conto alla rovescia (annunciato a tutti); il gioco continua |

`shutdown` va scritto per intero: le abbreviazioni (`shut`, `shutd`...) trovano `shutdow`, che dice solo "Se vuoi spegnere qualcosa,
dillo chiaramente!". Altri argomenti: "Vai a spegnere qualcuno della tua taglia." Un secondo `shutdown` mentre c'e' gia'
un conto alla rovescia e' rifiutato (prima `shutdown cancel`). Il log registra chi l'ha chiesto (`Spegnimento ordinato da X.`,
`Riavvio fra 60 s chiesto da X.`, `Spegnimento annullato da X.`).

Sotto quel livello non si spegne dal gioco, neppure con una password: passerebbe in chiaro su telnet, nello `snoop` e nella cronologia
dei comandi. Chi gestisce il server lo ferma con un segnale (`docker compose stop`, `systemctl stop`).

### Riavvio automatico: Docker e systemd

Il gestore del processo deve **rilanciare** il gioco dopo un `reboot` (75) e dopo un crash, e **non** dopo uno `shutdown` riuscito (0).

- **Docker** (`compose.yaml`): `restart: on-failure` per il servizio `pachimud` (gia' cosi'). Riparte con ogni codice diverso da 0
  (75, 1, crash); con 0 resta fermo fino al prossimo `docker compose up -d`. `on-failure` pero' non riavvia il container quando
  riparte Docker (riavvio della macchina): per farlo, al boot lancia `docker compose up -d` (per esempio un'unita' systemd o
  `@reboot` di cron). Con `restart: unless-stopped` invece riparte anche al boot, ma pure dopo `shutdown`, che diventa un riavvio
  (lo spegnimento vero resta `docker compose stop pachimud`). Vedi `docs/docker.md`.
- **systemd** (gioco installato senza Docker):

  ```ini
  # /etc/systemd/system/pachimud.service
  [Unit]
  Description=PachiMud
  After=network-online.target postgresql.service
  Wants=network-online.target

  [Service]
  User=pachimud
  WorkingDirectory=/srv/pachimud
  ExecStart=/srv/pachimud/.venv/bin/pachimud serve --cfg-path /srv/pachimud/pachimud.yaml
  # 1 e i crash: rilancia; 75 (reboot) non e' un errore ma va rilanciato lo stesso; 0 resta fermo
  Restart=on-failure
  SuccessExitStatus=75
  RestartForceExitStatus=75
  TimeoutStopSec=30

  [Install]
  WantedBy=multi-user.target
  ```

  Con 0 (`shutdown`, `systemctl stop`) l'unita' resta ferma; al boot riparte comunque (`systemctl enable pachimud`).

## Backup

### `pachimud db backup`

```bash
uv run pachimud db backup --cfg-path pachimud.yaml               # -> backup/<database>-AAAAMMGG-HHMMSS.dump (PostgreSQL) o .db (SQLite)
uv run pachimud db backup --cfg-path pachimud.yaml --out-dir /srv/backup/pachimud
```

- PostgreSQL: chiama `pg_dump --format=custom` del sistema (deve essere della stessa major del server o piu' nuovo; su Debian/Ubuntu
  `postgresql-client-<versione>`). La password passa in `PGPASSWORD`, mai negli argomenti; vanno bene anche `~/.pgpass` e `PG*`.
- SQLite: copia coerente con l'API di backup di SQLite, valida anche a server acceso (a differenza di `cp`, che puo' prendere il file
  a meta' di una scrittura e senza il `-wal`).
- Se fallisce non lascia un file a meta' ed esce con 1. La cartella di serie `backup/` e' ignorata da git e da Docker.

Si puo' fare a server acceso: il dump e' una fotografia coerente del database in quell'istante (cio' che i giocatori non hanno ancora
salvato non c'e', vedi sopra).

### A mano (PostgreSQL)

```bash
pg_dump --format=custom --file=pachimud-$(date +%F-%H%M).dump pachimud        # PGHOST/PGUSER/~/.pgpass come per psql
```

### Con Docker compose

Il `pg_dump` del container `postgres` ha sempre la versione giusta:

```bash
docker compose exec -T postgres pg_dump -U pachimud --format=custom pachimud > backup/pachimud-$(date +%F-%H%M).dump
```

### Frequenza consigliata

- **ogni giorno** (cron o timer di systemd), tenendo almeno 7 giornalieri e 4 settimanali, con una copia su un'altra macchina;
- **sempre prima di `pachimud db upgrade`** e di ogni aggiornamento del gioco;
- **ogni tanto un ripristino di prova** (sotto): un backup mai ripristinato non e' un backup.

Esempio di cron (alle 4:30, tiene 14 giorni):

```bash
30 4 * * * cd /srv/pachimud && uv run pachimud db backup --out-dir /srv/backup/pachimud && find /srv/backup/pachimud -name '*.dump' -mtime +14 -delete
```

## Ripristino

Sempre su un **database nuovo** (mai sopra quello in uso), poi si prova ad avviare il gioco.

### PostgreSQL

```bash
createdb pachimud_ripristino
pg_restore --no-owner --exit-on-error --dbname=pachimud_ripristino backup/pachimud-20261202-143811.dump
# pachimud.yaml (o una copia) con database_url: postgresql+asyncpg://.../pachimud_ripristino
uv run pachimud db upgrade --cfg-path ripristino.yaml       # porta lo schema all'ultima versione (no-op se e' gia' aggiornato)
uv run pachimud serve --cfg-path ripristino.yaml            # prova di avvio: entra con un personaggio, poi Ctrl-C
```

Se il ripristino e' buono: ferma il gioco, rinomina i database (`ALTER DATABASE pachimud RENAME TO pachimud_vecchio;` e
`ALTER DATABASE pachimud_ripristino RENAME TO pachimud;`, senza connessioni aperte) o cambia `database_url`, riavvia.

### Con Docker compose

```bash
docker compose stop pachimud pachimudeditor
docker compose exec postgres createdb -U pachimud pachimud_ripristino
docker compose exec -T postgres pg_restore -U pachimud --no-owner --exit-on-error -d pachimud_ripristino < backup/pachimud-AAAA-MM-GG-HHMM.dump
# per sostituire il database in uso, dopo averlo controllato:
docker compose exec postgres psql -U pachimud -d postgres -c 'ALTER DATABASE pachimud RENAME TO pachimud_vecchio' \
  -c 'ALTER DATABASE pachimud_ripristino RENAME TO pachimud'
docker compose start pachimud pachimudeditor                # l'entrypoint esegue `db upgrade` all'avvio
```

### SQLite

A server **fermo**: copia il file del backup al posto del database (`cp backup/pachimud-AAAAMMGG-HHMMSS.db pachimud.db`) e cancella
eventuali `pachimud.db-wal` e `pachimud.db-shm` rimasti accanto; poi `uv run pachimud db upgrade` e avvio di prova. Il file del backup
e' gia' un database: per provarlo basta puntarci `database_url` (`sqlite+aiosqlite:///backup/pachimud-....db`).

## Prima di `db upgrade` (aggiornamento del gioco)

1. ferma il gioco (SIGTERM / `docker compose stop pachimud`) e controlla che sia uscito con 0 (tutti salvati);
2. `pachimud db backup` (o il `pg_dump` sopra);
3. aggiorna il codice e lancia `pachimud db upgrade` (con Docker lo fa l'entrypoint all'avvio);
4. avvia e prova un login.

Se l'upgrade va male si torna indietro **ripristinando il backup** (con il codice vecchio): le migrazioni hanno anche il downgrade, ma
il backup e' la strada sicura.
