# Osservabilita'

Cosa si puo' osservare del server in esecuzione, dove e come. La regola: il minimo che serve a chi gestisce un MUD vero, nessuna
dipendenza e nessun servizio in piu' (niente Prometheus, OpenTelemetry o porte HTTP). Tutto e' in memoria nel processo del gioco e si
legge in tre modi: dal gioco (`world` degli immortali), dal canale live (`perf.stats`) e dal log (la riga `Metriche:`).

## Le metriche

Stanno in `src/pachimud/server/metrics.py`. I contatori sono interi aggiornati dove succede la cosa; il resto si legge da cio' che il
server tiene gia' (giocatori, `Ticker.timings`, ora di avvio, `/proc`) e solo quando qualcuno le chiede. Le chiavi sono le stesse nel log
e in livectl:

| Chiave | Cosa |
| --- | --- |
| `uptime_s` | secondi dall'avvio del server |
| `players` | giocatori in gioco adesso (non conta chi e' ancora al login) |
| `linkdead` | personaggi link dead adesso |
| `peak_players` | massimo di giocatori in gioco insieme dall'avvio |
| `commands` | comandi eseguiti (trovati fra quelli che il giocatore puo' usare, anche quelli finiti con un errore) |
| `command_errors` | comandi finiti con un'eccezione non prevista (vedi «Errori dei comandi») |
| `logins` | accessi a un account riusciti (password giusta o account nuovo) |
| `login_failures` | password sbagliate (i blocchi che ne seguono sono nel log, `docs/sicurezza.md`) |
| `saves` | salvataggi di un personaggio riusciti: periodico, `save`, uscita, link dead, arresto |
| `save_failures` | salvataggi di un personaggio falliti, scaduti (`save_timeout`) o interrotti |
| `last_save_age_s` | secondi dall'ultimo salvataggio riuscito di un personaggio |
| `pulse_p95_ms` | p95 della durata di un pulse (tutti i suoi handler), sugli ultimi 4096 pulse (~17 minuti) |
| `lag_p95_ms` | p95 del ritardo con cui parte un pulse: lo fanno salire anche i comandi lunghi dei giocatori |
| `slow_pulses` | pulse oltre il budget di 50 ms |
| `rss_mb` | memoria residente del processo in MB (`/proc/self/statm`) |

`-` (nel log e in `world`) o `null` (in livectl) vuol dire non misurato: nessun pulse ancora, nessun salvataggio riuscito, memoria fuori
da Linux. I contatori partono da zero a ogni avvio del processo. Le durate dei pulse sono quelle di `Ticker.timings`
(`docs/prestazioni.md`): `perf.stats` con `reset: true` le azzera (e con loro `slow_pulses`), i contatori no.

I salvataggi contati sono quelli dei personaggi. Stanze `SAVE_ROOM` e obiettivi degli account hanno gia' i loro avvisi agli immortali e
le righe del log quando falliscono (`docs/backup.md`, «Avvisi agli immortali»).

**Costo.** Nel percorso caldo c'e' solo un `+= 1` su un attributo per comando, login e salvataggio: 23 ns misurati (i7-1165G7 con la
macchina carica), contro i millisecondi di un comando. L'istantanea completa costa ~1,1 ms (ordina due volte 4096 campioni per i p95) e
si fa solo quando qualcuno la chiede: `world` di un immortale, `perf.stats`, la riga del log (una ogni 5 minuti di serie).

## Dal gioco: `world`

`world`, per tutti, mostra versione, ora di avvio, ora attuale, l'«indice di attesa» del loop e i conteggi del mondo, e agli immortali
anche i flag di sistema:

- a tutti l'**indice di attesa**: la media del ritardo d'inizio degli ultimi pulse;
- agli **immortali** (livello sopra 50, la stessa soglia dei flag di sistema), dopo i conteggi, sei righe di metriche.

```
Indice di attesa: 0.4 ms
...
Giocatori: 12 in gioco, 1 link dead, picco 20
Comandi: 3456 eseguiti, 0 finiti con un errore
Login: 40 riusciti, 2 password sbagliate
Salvataggi dei personaggi: 300 riusciti, 0 falliti; secondi dall'ultimo riuscito: 35
Pulse: p95 0.4 ms, ritardo p95 1.2 ms, oltre 50.0 ms: 0
Attivo da 3:12:05, memoria 185.3 MB
```

Il livello del comando sta in `definitions/commands/misc.yaml` (`world`, per tutti); i testi in `commands.misc.world.*` dei cataloghi.

## Dal canale live: `perf.stats`

livectl `perf.stats` (`docs/livectl-pachimud.md`) ha, oltre alle durate per handler, la chiave `metrics` con lo stesso dizionario della
riga del log:

```json
{"pulse": 1234, "budget_ms": 50.0, "timings": {"...": "..."}, "world": {"players": 12, "mobs": 6150, "objects": 11950},
 "metrics": {"uptime_s": 11525, "players": 12, "linkdead": 1, "peak_players": 20, "commands": 3456, "command_errors": 0,
             "logins": 40, "login_failures": 2, "saves": 300, "save_failures": 0, "last_save_age_s": 35, "pulse_p95_ms": 0.4,
             "lag_p95_ms": 1.2, "slow_pulses": 0, "rss_mb": 185.3}}
```

Anche `info` ora riporta i link dead veri in `players.linkdead`. Un sistema di monitoraggio esterno puo' interrogare `perf.stats` sul
socket del canale live (serve il token, `LIVECTL_TOKEN`): `tools/load_test.py` lo fa gia' (`Live` nel suo codice).

## Nel log: la riga `Metriche:`

Ogni `logging.metrics_interval` secondi (default 300; 0 = nessuna riga) il Ticker scrive una riga a livello INFO; un'ultima riga segue
l'arresto, dopo i salvataggi, perche' i contatori finiscono col processo:

```
[2026-12-03 09:56:06,091] INFO [pachimud.server.tick:228] Metriche: uptime_s=3 players=1 linkdead=0 peak_players=1 commands=1 command_errors=0 logins=1 login_failures=0 saves=1 save_failures=0 last_save_age_s=0 pulse_p95_ms=0.099 lag_p95_ms=4.634 slow_pulses=0 rss_mb=129.6
```

```yaml
logging:
  level: "INFO"
  metrics_interval: 300   # secondi; 0 = nessuna riga
```

**Perche' testo `chiave=valore` e non JSON.** Il log e' fatto per essere letto da una persona (`docker compose logs`, `journalctl`), con un
solo formato per console e file (`apply_logging_config`); `chiave=valore` si legge a occhio, si filtra con `grep` e si spezza con `awk`
senza toccare il formato delle altre righe ne' aggiungere librerie. Un log tutto JSON servirebbe solo con un raccoglitore di log
(Loki, ELK): se arrivera', bastera' un formatter in `LOGGING_CONFIG`.

Con il loop fermo a lungo (un blocco, `SIGSTOP`) il Ticker recupera i pulse persi uno dopo l'altro: dopo un blocco piu' lungo
dell'intervallo compaiono piu' righe `Metriche:` di fila, con `lag_p95_ms` alto. E' il segno del blocco, non un errore.

### Leggere i log

Il server scrive il log su stderr (livello `logging.level`) e nel file `logging.file` (`app.log` nella cartella corrente, a rotazione).

**Docker compose.** Nel container `app.log` e' un link a `/dev/null`: il log e' solo quello di Docker.

```bash
docker compose logs -f pachimud                                  # in diretta
docker compose logs --since 1h pachimud | grep 'Metriche:'        # le metriche dell'ultima ora
docker compose logs pachimud | grep -E 'ERROR|CRITICAL|Sysmess'   # errori (i traceback seguono la riga ERROR)
docker compose logs --since 24h pachimud | grep -o 'command_errors=[0-9]*' | tail -1
```

Il driver di serie di Docker (`json-file`) non ruota i file. Il `compose.yaml` del repository lo fa gia' per tutti e tre i servizi
(`logging: {driver: json-file, options: {max-size: 10m, max-file: "5"}}`, cioe' al massimo 50 MB per servizio): i valori si cambiano con
`LOG_MAX_SIZE` e `LOG_MAX_FILES` in `.env`. Con un altro modo di avviare il container, imposta lo stesso limite nel `daemon.json` di Docker.

**systemd** (unita' in `docs/backup.md`). stdout e stderr finiscono nel journal:

```bash
journalctl -u pachimud -f                                         # in diretta
journalctl -u pachimud --since "1 hour ago" | grep 'Metriche:'
journalctl -u pachimud --since today | grep -E 'ERROR|CRITICAL'
```

Il journal da' a tutte le righe la stessa priorita' (`journalctl -p err` non le distingue): si filtra sul testo. Il file `app.log` resta
nella `WorkingDirectory` dell'unita': se il journal basta, `logging.file` puo' puntare a `/dev/null`.

## Errori dei comandi

Quando un comando solleva un'eccezione non prevista (un bug):

1. il giocatore riceve il messaggio generico `errors.command_failed` («Si è verificato un errore durante l'esecuzione del comando.») e
   continua a giocare;
2. il log ha una riga ERROR col nome del comando e del personaggio, seguita dal traceback: `Comando kick fallito per Ann`. **Mai gli
   argomenti**: un `tell` e' privato (le password non passano dai comandi: si chiedono con l'eco spento, fuori dal gioco);
3. `command_errors` sale di uno;
4. gli immortali collegati ricevono una riga `Sysmess:`: `Sysmess: il comando kick di Ann è finito con un
   errore (3 dall'avvio), dettagli nel log. Per un minuto gli altri errori vanno solo nel log.` Al massimo **una al minuto**
   (`ALERT_EVERY`), qualunque sia il comando: un errore che si ripete a ogni comando di ogni giocatore non li inonda; il contatore
   nella riga dice quanti ce ne sono stati.

Gli errori previsti non contano: sintassi sbagliata (`CommandSyntaxError`, WARNING col solo nome del comando) e `CommandError` (WARNING).
Il meccanismo di `server/save_alerts.py` non e' adatto qui: segue i giri di salvataggio (cosa ha cominciato a fallire, cosa si e' ripreso),
mentre i comandi non hanno giri; resta in comune `announce`, che manda le righe `Sysmess:`.

## Controllo di salute (Docker)

Il `HEALTHCHECK` del `Dockerfile` (che vale anche per `compose.yaml`) apre una connessione alla porta del gioco e aspetta il primo
byte, la negoziazione telnet che manda il gioco, entro 3 secondi. Prima bastava la connessione: ma la accetta il kernel anche con il loop
del gioco bloccato. Ora il container diventa `unhealthy` (`docker compose ps`) se il processo e' morto, la porta e' chiusa o il loop
resta fermo piu' di ~3 secondi per tre controlli di fila (uno ogni 30 secondi). L'editor parte solo con il gioco `healthy`.

Docker non riavvia da solo un container `unhealthy` (lo fanno Swarm o un osservatore esterno come `autoheal`): `restart: on-failure`
guarda solo l'uscita del processo. Ogni controllo lascia nel log le due righe INFO di telnetlib3 (`Connection from`, `Connection lost`),
come prima. Senza Docker, lo stesso comando (`python -c ...` del `Dockerfile`, con la porta giusta) va bene per un controllo di systemd o
di un monitoraggio esterno.

## Cosa non c'e' (e perche')

- **Endpoint Prometheus/OpenTelemetry o una porta HTTP**: una dipendenza e un servizio in piu' da proteggere; `perf.stats` e la riga del
  log bastano a un MUD, e chi vuole un grafico puo' leggere `perf.stats` dal socket del canale live.
- **Log JSON**: vedi sopra.
- **Latenza per comando**: la vedono i client (`tools/load_test.py`); nel server la misura `lag` (un comando lungo ritarda il pulse).
- **Metriche salvate fra un avvio e l'altro**: l'ultima riga `Metriche:` all'arresto resta nel log.
