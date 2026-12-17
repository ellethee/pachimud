# Prestazioni

Il server e' un solo thread `asyncio`: ogni giro del Ticker che dura piu' di ~50 ms e' lag per tutti i giocatori. Gli interventi
della F11.3 tengono corti i giri piu' costosi, senza cambiare le regole di gioco.

## Opzioni (`pachimud.yaml`)

```yaml
performance:
  max_zone_resets_per_minute: 10   # zone resettate al massimo a ogni minuto (0 = nessun tetto)
  save_concurrency: 8              # giocatori salvati in parallelo dal salvataggio periodico
  save_timeout: 30                 # secondi massimi per un salvataggio e per ogni query (0 = nessun limite)
  shutdown_timeout: 20             # secondi massimi dell'arresto (SIGTERM/SIGINT), poi esce comunque (0 = nessun limite)
  gmcp_slices: 4                   # scaglioni del GMCP italiano (1 = tutti insieme, come prima)
  gc_freeze: true                  # gc.collect() + gc.freeze() dopo l'avvio: il garbage collector non scandisce piu' il mondo iniziale
mobs:
  sleep_empty_zones: false         # true: i mob delle zone senza giocatori non vagano ne' raccolgono
```

## Cosa fanno

- **Reset delle zone**: i YAML dei reset si leggono una volta (al caricamento della zona e a `reload_zone`), non a ogni reset; i
  conteggi dei mob (per vnum e per stanza) si calcolano una volta per reset invece di scandire il mondo per ogni voce; le zone
  partono con eta' sfalsate (`vnum % lifespan_minutes`) e ogni minuto ne scattano al massimo `max_zone_resets_per_minute` (le
  altre scadute aspettano il minuto dopo); fra un reset e l'altro il Ticker cede il loop, cosi' i giocatori aspettano al massimo un
  reset e non tutti quelli del minuto.
- **Giro dei mob** (`mobile_activity`): flag dei mob in cache, meno accessi a `Creature.room`, e ogni 500 mob il giro cede il loop
  (`asyncio.sleep(0)`) perche' i comandi dei giocatori non aspettino il giro intero. Con `mobs.sleep_empty_zones` i mob delle
  zone senza giocatori non vagano, non raccolgono e non tornano a casa (vedi `docs/mob-vivi.md`).
- **Salvataggio periodico**: gira in un task a parte (il Ticker non aspetta il database), `save_concurrency` giocatori alla volta,
  ognuno con il tetto `save_timeout`; include i link dead. Un salvataggio fallito o scaduto resta `dirty` e si riprova al giro
  dopo. Con PostgreSQL `save_timeout` e' anche il `command_timeout` di asyncpg. Lo stato delle estensioni (`ext_<nome>`, `docs/estensioni-opzionali.md`)
  si salva dentro lo stesso `save_if_dirty`, nella stessa transazione della riga del personaggio (tutto o niente); nessuna scrittura per
  chi non l'ha toccato. Cosa succede quando il database sbaglia, all'arresto e in un crash: `docs/backup.md`.
- **Round di combattimento** (`perform_violence_async`): ogni ~20 ms di lavoro (`VIOLENCE_SLICE`) il round cede il loop, come il giro
  dei mob; chi tocca dopo una cessione si ricontrolla come sempre (morto, fuggito, altrove: smette di combattere).
- **Messaggi alla stanza**: i messaggi di colpo (`fight/messages.py`) e gli `echo` di stanza si compongono (nome visto, traduzioni)
  solo per chi li riceve: giocatori collegati e mob con trigger (`Creature.receives_messages`); un mob qualunque li butterebbe.
- **GMCP italiano**: ogni giocatore e' in uno scaglione (a rotazione); a ogni pulse si sincronizzano i giocatori di uno
  scaglione, quindi ognuno una volta al secondo ma non tutti nello stesso istante.

## Misurare

`uv run python tools/bench_perf.py` crea un mondo sintetico (60 zone da 100 stanze, 100 reset di mob e 100 di oggetti per zona,
300 giocatori finti) e un database SQLite temporaneo, e stampa i tempi di reset, `mobile_activity`, salvataggio e GMCP;
`--profile` aggiunge il profilo cProfile, `--sleep-empty-zones` prova l'opzione dei mob, `--zones/--rooms/--mobs/--objs/--players`
cambiano le dimensioni. Per F12.12C: `--crowd N` (costo di un messaggio alla stanza con N giocatori), `--stable` (mondo che i
reset non fanno crescere: si misura la scansione) e `--gc` con `--gc-freeze` e `--gc-threshold G0 G1 G2` (pause del garbage collector).

### I tempi dei pulse nel server

Il Ticker misura ogni giro (`Ticker.timings`, in memoria, due `perf_counter` per handler): per ogni handler (col suo nome:
`violence`, `mobiles`, `tick_characters`, `update_zones`, `save_characters`, `mud_hour`, `gmcp`, `flow`...), per il pulse intero
(`pulse`), per il ritardo con cui parte il pulse rispetto all'orario (`lag`: lo fa salire anche un comando lungo di un giocatore) e per
un giro del salvataggio periodico (`save_round`, che gira in un task a parte). Di ognuno tiene conteggio, media, massimo, quante volte ha
superato 50 ms (`over_budget`) e gli ultimi 4096 campioni per il p95. Si leggono (e si azzerano) da livectl `perf.stats`
(`docs/livectl-pachimud.md`). `violence`, `mobiles` e `update_zones` cedono il loop durante il giro: la loro durata comprende i comandi
dei giocatori serviti nel frattempo, il blocco vero e' un pezzo (~20 ms di round, 500 mob, un reset). I p95 di `pulse` e `lag`, con i
contatori del server (comandi, login, salvataggi, giocatori), compaiono anche nel comando `world` degli immortali, nella chiave
`metrics` di `perf.stats` e nella riga `Metriche:` del log: `docs/osservabilita.md`.

### Prova di carico (`tools/load_test.py`)

```bash
uv run python tools/load_test.py --clients 50,100,200,300 --duration 300 --workdir <cartella su disco> [--db postgres] [--json out.json]
```

Per ogni numero di client avvia `pachimud serve` vero in un sottoprocesso (config temporanea, database nuovo: SQLite nella cartella
temporanea, oppure con `--db postgres` un database usa-e-getta `pachimud_ci_load_*` creato con `createdb` e cancellato alla fine), carica
il mondo (Ravnfjord, dove giocano i client, con 150 fantocci deboli sparsi per le stanze, e 60 zone sintetiche stabili di `bench_perf.py`:
6.000 stanze, ~6.100 mob, ~12.000 oggetti), poi i client creano account e personaggio e giocano: un comando ogni 0,5-1,5 secondi, in
media 1 al secondo (30% movimento sulle uscite viste, 12% `look`, 10% `say`, 15% `inventory`/`equipment`/`score`, 17% `kill` dei
fantocci e dei mob deboli, 8% `get`, 3% `who`, 5% social). Dopo 30 s di riscaldamento azzera i tempi dei pulse e misura per `--duration`
secondi; ogni 60 s resetta Ravnfjord via livectl (ripopola i fantocci, misura il reset con tutti i giocatori), il salvataggio periodico
e' ogni 60 s (`--save-every`). Alla fine resetta 10 zone sintetiche e ferma il server con SIGTERM con tutti collegati (l'arresto salva
tutti). Riporta i tempi dei pulse, la latenza comando -> prompt vista dai client per tipo di comando, i reset, l'arresto, RSS e CPU del
server (da `/proc`, ogni 5 s; la pendenza dell'RSS in MB/minuto e' la spia di una perdita) e la CPU del processo dei client (se fosse
satura le latenze sarebbero gonfiate dal client). La cartella temporanea di sistema e' spesso in RAM (tmpfs): per SQLite su disco serve
`--workdir`.

I numeri di fine prova non dicono **quando** le latenze salgono, quindi durante la misura si scrive anche una riga JSON ogni 10 secondi
(`--interval`, 0 = spento), in `<nome del --json>.intervalli.jsonl` oppure, senza `--json`, in `load-<data-ora>.intervalli.jsonl` nella
`--workdir` (o nella cartella corrente). Ogni riga ha l'ora, p50/p95/p99/max dei comandi finiti nell'intervallo, cosa ha fatto il server
(per `lag`, `pulse`, `gc`, `save_round`...: quante volte, media in ms, quante oltre il budget; la durata del reset di Ravnfjord), RSS e
CPU del server, CPU dei client e lo stato della macchina (load average, pressione su CPU e disco da `/proc/pressure`, frequenza dei
core). Alla fine viene stampato il riepilogo: andamento in 12 fette, p95 con e senza salvataggio/GC/reset, i 5 intervalli peggiori. Le
righe sono su disco man mano: di una prova morta a meta' il riepilogo si rifa' con
`uv run python tools/load_test.py --report <file>.intervalli.jsonl`.

Per leggerlo: p95 che sale fetta dopo fetta con `load`, `psi` e MHz fermi e' un rallentamento del server; p95 che segue `load`, `psi` o
un calo dei MHz e' la macchina; fette buone con pochi intervalli pessimi sono picchi, e la riga dice cosa e' successo li'. Salvataggio e
reset hanno di serie lo stesso periodo (60 s) e possono cadere negli stessi intervalli: per separarli usare `--reset-every 47`. Due prove
si confrontano solo con lo stesso `--db`: SQLite e PostgreSQL danno latenze molto diverse.

## Misure (2026-12-02/03)

Macchina: portatile i7-1165G7 (4 core / 8 thread, 2,8-4,7 GHz), 30 GB di RAM, Linux 7.0, Python 3.14.4, SQLite 3.46.1 su ext4 sopra
dm-crypt (`--workdir` su disco), PostgreSQL 18.6 locale. Il server usa un core; i client girano sulla stessa macchina (la loro CPU e'
nella tabella: mai satura). Il 2026-12-03 la macchina era in uso (un gioco, il browser, altre suite di test: load average 5-17 su 8
thread): quei numeri sono pessimisti e rumorosi, la colonna «carico» lo dice. Mondo: 61 zone, ~6.150 mob, ~11.950 oggetti; ogni client
manda un comando al secondo e tutti giocano a Ravnfjord (una cittadina: con 200-300 giocatori le stanze sono affollate).
`tools/load_test.py --duration 300|180 --warmup 30|20 --workdir .lt [--db postgres]`, `--login-concurrency 5` dal 2026-12-03 (vedi sotto).

Latenza = dall'invio di un comando al prompt successivo, vista dai client. Tempi in ms. `lag` = ritardo con cui parte un pulse;
`violence` e `mobiles` cedono il loop, quindi la loro durata comprende i comandi serviti nel frattempo.

| DB | client | carico | durata | comandi/s | latenza p50/p95/p99/max | lag p95/max | violence media/max | mobiles media/max | save_round media/max | reset Ravnfjord | CPU server media/max % | RSS MB | arresto s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| SQLite | 50 | quieta | 300 s | 49,7 | 1,3 / 20 / 98 / 282 | 2,5 / 962 | 43 / 257 | 335 / 1123 | 1071 / 1941 | 37 | 12,3 / 35 | 179 -> 185 | 1,2 |
| SQLite | 100 | quieta | 300 s | 99,5 | 1,1 / 6,2 / 68 / 230 | 2,0 / 530 | 46 / 233 | 237 / 517 | 778 / 1233 | 45 | 14,7 / - | 182 -> 190 | 0,8 |
| SQLite | 200 | 5-7 | 180 s | 198,8 | 1,7 / 42 / 74 / 153 | 7,7 / 596 | 55 / 129 | 362 / 651 | 1491 / 1586 | 46 | 32 / 42 | 180 -> 187 | 1,3 |
| SQLite | 300 | 6-7 | 180 s | 290,5 | 4,1 / 180 / 322 / 480 | 840 / 2274 | 115 / 522 | 910 / 2335 | 11206 / 27734 | 46 | 66 / 98 | 185 -> 192 | 2,2 |
| PostgreSQL | 50 | 9 | 180 s | 49,6 | 2,0 / 64 / 104 / 149 | 6,3 / 756 | 56 / 140 | 450 / 589 | 1059 / 1205 | 88 | 16,5 / 33 | 183 -> 185 | 1,3 |
| PostgreSQL | 100 | 7-9 | 180 s | 99,0 | 1,8 / 49 / 150 / 280 | 24 / 1521 | 48 / 191 | 421 / 1288 | 1399 / 2701 | 49 | 22 / 63 | 179 -> 183 | 1,1 |
| PostgreSQL | 100 | 9-12 | 180 s | 98,8 | 2,4 / 79 / 119 / 182 | 76 / 1174 | 106 / 223 | 530 / 759 | 1706 / 2022 | 77 | 28 / 54 | 186 -> 189 | 2,1 |
| PostgreSQL | 200 | 8-9 | 180 s | 196,4 | 3,4 / 105 / 163 / 236 | 260 / 1870 | 168 / 617 | 656 / 1131 | 3792 / 4894 | 130 | 50 / 92 | 184 -> 190 | 3,1 |
| PostgreSQL | 200 | 12-17 | 180 s | 191,4 | 7,7 / 208 / 302 / 590 | 958 / 2480 | 302 / 971 | 1216 / 1771 | 7822 / 10624 | 329 | 67 / 97 | 191 -> 195 | 3,2 |
| PostgreSQL | 300 | 7-17 | 180 s | 260,8 | 97 / 469 / 786 / 1013 | 34409 / 36805 | 401 / 4338 | 3015 / 25196 | 41570 / 96607 | 218 | 92 / 98 | 197 -> 201 | 2,6 |

Le righe «quieta» (2026-12-02) sono prima del round di combattimento che cede il loop (gli altri interventi c'erano gia'). Login:
100 personaggi nuovi in 7-14 s, 200 in 21-33 s, 300 in 28-52 s (argon2). Nessun errore dei client in nessuna prova; arresto con tutti
collegati sempre con codice 0 (tutti salvati). Le zone sintetiche si resettano in 11-39 ms. L'RSS cresce di 0,7-2 MB al minuto nei
3-5 minuti di misura (cache che si riempiono o perdita: va visto con una prova di ore).

**Quanti giocatori.** Su questa macchina il server sta nel budget (latenza p95 sotto ~50 ms, lag p95 di pochi ms) fino a circa
**200 giocatori** che mandano un comando al secondo ciascuno su SQLite con la macchina poco carica, e fino a ~100-150 con la macchina
occupata; a 300 il thread del server e' saturo (CPU 66-92% di media, picchi 98%): i comandi rispondono ancora (p50 4-97 ms) ma il p95
sale a 0,2-0,5 s e il Ticker resta indietro di secondi (con PostgreSQL e la macchina carica, 34 s). Un giocatore vero manda meno di un
comando al secondo e si sparpaglia su piu' zone: la stima e' prudente.

**Dove e' il collo di bottiglia.** La CPU del thread unico, non il database: i comandi al secondo crescono come i client, la CPU del
server cresce piu' in fretta (12% a 50, 15% a 100, 32% a 200, 66% a 300 su SQLite) perche' con tutti a Ravnfjord ogni messaggio di
stanza (movimenti, `say`, colpi) si compone per piu' spettatori: il costo per comando sale con l'affollamento. Poi il giro dei mob
(6.000 mob, ~0,25-0,45 s di CPU ogni 7,5 s, a pezzi) e il salvataggio periodico, che gira a parte ma con il loop saturo non tiene il
passo (a 300 giocatori un giro dura 11-42 s, contro 60 s di intervallo). PostgreSQL e SQLite qui si equivalgono: le differenze
nella tabella seguono il carico della macchina piu' che il database.

**Da sapere.** Con 20 creazioni di account insieme su SQLite e la macchina carica, un `INSERT` di `account` ha aspettato oltre il
`busy_timeout` di allora (5 s) ed e' fallito con `database is locked`: il server chiudeva la connessione di quel giocatore (per questo
le prove del 2026-12-03 creano 5 account alla volta). Ora `busy_timeout` e' di 30 s, come `save_timeout`: l'attesa gira nel thread di
aiosqlite e non ferma il gioco. Con PostgreSQL non succede. In una prova PostgreSQL a 200 client con la macchina molto
carica il server ha loggato 2 traceback che non si sono ripetuti (le prove di allora non conservavano il testo; ora `load_test` stampa
il primo traceback del server).

## Colli di bottiglia

### Sistemati (F12.4), con le misure prima e dopo

| Intervento | Prima | Dopo |
|---|---|---|
| Messaggi di colpo ed `echo` composti solo per chi li legge (`receives_messages`) | un colpo in una stanza con mob 258 us; `violence` con 100 client (prova di 60 s) media 51 / p95 62 / max 70 ms, oltre budget 10 round su 15 | 143 us; media 19 / p95 24 / max 27 ms, 0 oltre budget; latenza p99 da 46,6 a 36,6 ms, CPU del server da 14,2% a 11,5% |
| Tag colore dei testi in cache (`_escape_color_tags`), `is_affected` guarda prima gli effetti attivi | - | round in folla -8%, round sparsi -14% |
| Il Ticker cede il loop fra un reset di zona e l'altro | i 10 reset del minuto di fila: `update_zones` media 268-304, max 387-448 ms di blocco (mondo di `bench_perf.py`) | blocco massimo = un reset, 10-20 ms |
| `ZoneManager.get` prende subito una stanza gia' in memoria | `mobile_activity` su 6.000 mob 170 ms | 157 ms (26 us a mob) |
| Il round di combattimento cede il loop ogni ~20 ms (`perform_violence_async`) | 50 giocatori e 50 mob nella stessa stanza: il loop fermo per tutto il round, 650-1300 ms | blocco piu' lungo 49-65 ms (macchina carica, vedi sotto) |

### F12.12C: messaggi alla folla, reset, GC

Ognuno con la sua fotografia di comportamento scritta prima della modifica. Misure sulla stessa macchina (i7-1165G7, load average 4-5,
quindi i numeri assoluti sono pessimisti), prima e dopo nello stesso processo, a turno.

**Messaggi alla stanza composti una volta.** `Room.echo` e `fight.messages.send` componevano (traduzione, `str.format`, tag colore)
il testo per ogni destinatario; ora `character/compose.py::Composed` lo compone una volta per (lingua, nomi visti da chi legge, ruolo
nel colpo) e lo riusa. Restano per destinatario `seen_as` (chi vede chi), `receives_messages` e l'invio. Un testo che usa i dati di chi
legge (`{sexend}`, `{me}`, `{my_*}`, `Translator.viewer_specific`) o che non si puo' analizzare (chiave mancante, `skill:<id>.<chiave>`)
si compone per ognuno, come prima. La fotografia (`tests/test_room_message_composition.py`) confronta, destinatario per destinatario,
cio' che arriva con la composizione ingenua di prima: due lingue, ciechi, sessi diversi, mob con trigger, mob senza, link dead.

| Messaggio (mediana, `tools/bench_perf.py --crowd N`) | giocatori | prima | dopo |
|---|---|---|---|
| `Room.echo` con `actor` | 10 / 50 / 100 | 159 / 867 / 2076 us | 106 / 411 / 906 us |
| `fight.messages.send` (un colpo) | 10 / 50 / 100 | 389 / 2030 / 4622 us | 276 / 865 / 1704 us |

Con 50 giocatori nella stessa stanza un colpo costa meno della meta' (-57%), con 100 poco piu' di un terzo.

**Reset di zona.** I conteggi per vnum erano gia' fatti una volta per reset (F11.3), ma con tre scansioni dell'intero mondo: un
generatore annidato per gli oggetti (il costo maggiore: ~13 ms con 12.000 oggetti, 60% del reset), un giro su tutte le stanze per
gli oggetti per stanza (~3 ms) e uno su tutti i mob (~3-5 ms). Ora gli oggetti si contano con una pila (`ZoneManager._count_objects`,
~7 ms), gli oggetti per stanza solo nelle stanze dei reset con `room_limit` e i mob in un giro solo, solo per i vnum dei reset della
zona. Non ho tenuto un indice per vnum aggiornato dove le cose entrano ed escono: gli oggetti e i mob cambiano di mano in decine di
punti (liste modificate direttamente, `inventory.append`, `contents`, ecc.) e i registri (`ObjectManager.objects` e' debole, non
conta cio' che hanno addosso i giocatori) non coincidono con `_objects_in_world`; un indice sfasato farebbe ripopolare troppo o
troppo poco, per un guadagno residuo di ~7 ms a reset. La fotografia (`tests/test_reset_counts.py`: tre reset di fila su 3 zone,
mondo che cresce e mondo stabile, e il conteggio uguale a quello della scansione di prima con contenitori annidati e inventari)
e' stata scritta prima.

| `reset_zone` (`tools/bench_perf.py --stable`, 60 zone, ~6.000 mob, ~11.800 oggetti, media di una zona, a turno) | prima | dopo |
|---|---|---|
| prova 1 | 22,1 ms (max 31) | 12,6 ms (max 17) |
| prova 2 | 18,3 ms (max 20) | 9,2 ms (max 10) |

**Pause del garbage collector.** Misura in-process (`tools/bench_perf.py --gc`: 60 zone, ~506.000 oggetti Python tracciati, 10 giri
di reset di 20 zone e `mobile_activity`, che fanno crescere il mondo; callback di `gc` su ogni raccolta), tre coppie a turno,
pausa massima di una raccolta (Python 3.14.4, dove le raccolte sono incrementali):

| | prova 1 | prova 2 | prova 3 |
|---|---|---|---|
| come prima | 70,6 ms | 70,3 ms | 61,2 ms |
| `gc.collect()` + `gc.freeze()` dopo il caricamento (`performance.gc_freeze`) | 7,3 ms | 16,0 ms | 7,5 ms |

Una `gc.collect()` a freddo con quel mondo costa 138-192 ms. Il congelamento (acceso di serie, `performance.gc_freeze`) la paga una volta
all'avvio, prima che si colleghi qualcuno (`__init__.py::run_server`), e toglie definizioni, prototipi e mondo iniziale dalle
scansioni; il prezzo e' che un oggetto congelato finito in un ciclo di riferimenti non si libera piu' (le definizioni non muoiono mai;
dal mondo iniziale, al massimo quello una volta). `gc.unfreeze()` all'arresto. Le soglie (`gc.set_threshold(20000, 10, 0)`) le ho
provate e non le ho aggiunte alla configurazione: con il congelamento fanno 10 volte meno raccolte ma piu' lunghe (media 2,2 ms contro
0,5, massimo 4-5 contro 7-9 ms), senza il congelamento il massimo scende solo a 36 ms: il guadagno sulla coda e' trascurabile rispetto
al congelamento. Le raccolte dalla generazione 1 in su compaiono ora in `Ticker.timings` come `gc` (livectl `perf.stats`,
`tools/load_test.py`), per vedere sul server vero se le pause tornano.

Queste sono microbenchmark in un processo solo; la prova di carico completa e' qui sotto.

### Prova di carico su PostgreSQL, macchina scarica (2026-12-10)

Stessa macchina, load average 0,3-0,9, PostgreSQL 18.7 locale, `--clients 50,100 --duration 300 --warmup 30 --login-concurrency 5
--db postgres`, con `--perf gc_freeze=true` e poi `false`. Colonne come nella tabella sopra (tempi in ms; `gc` = raccolte dalla
generazione 1 in su).

| client | gc_freeze | comandi/s | latenza p50/p95/p99/max | lag p95/max | violence media/max | mobiles media/max | save_round media/max | gc max | reset Ravnfjord | CPU server media/max % | RSS MB | arresto s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 50 | acceso | 49,8 | 0,8 / 1,8 / 31 / 62 | 1,8 / 79 | 25 / 44 | 167 / 199 | 363 / 396 | 8,6 | 17 | 6,8 / 12 | 177 -> 183 | 0,8 |
| 100 | acceso | 99,6 | 0,9 / 2,2 / 34 / 70 | 1,8 / 132 | 35 / 70 | 177 / 216 | 507 / 553 | 4,8 | 25 | 11 / 18 | 179 -> 187 | 0,8 |
| 50 | spento | 49,9 | 0,8 / 1,7 / 30 / 64 | 1,8 / 74 | 23 / 36 | 168 / 201 | 369 / 405 | < 0,01 | 17 | 6,9 / 12 | 177 -> 183 | 0,7 |
| 100 | spento | 99,5 | 0,8 / 2,1 / 32 / 74 | 1,8 / 125 | 31 / 59 | 174 / 204 | 482 / 535 | < 0,01 | 22 | 11 / 18 | 180 -> 187 | 0,8 |

Nessun errore dei client, nessun traceback, arresto sempre con codice 0. Con 100 giocatori c'e' ancora molto margine (CPU media
11%). **`gc_freeze` qui non cambia nulla di misurabile** (la variazione e' rumore): il guadagno visto nel microbenchmark (pause da
60-70 ms) in questa prova non compare, e con il congelamento spento le raccolte registrate durano meno di 0,01 ms (non spiegato).
Il confronto con le righe PostgreSQL del 2026-12-03 (p95 49-79 ms) non dice quanto vale il codice nuovo: allora la macchina aveva
load 7-12. L'RSS cresce ancora di 1-1,4 MB al minuto: serve una prova di ore per distinguere cache da perdita.

### Non sistemati (grandi)

- **Combattimento in una stanza affollata**: resta il costo per spettatore (`seen_as`/`can_see`, `message`, la riga scritta al
  client), ~16 us per colpo e per spettatore dopo F12.12C (era ~40). Il round cresce ancora col quadrato della folla. Rimedi
  possibili: unire l'output di un giocatore per pulse, un'opzione "meno spam" di combattimento.
- **Giro dei mob**: 26-31 us a mob, con 6.000 mob 160-330 ms a giro ogni 7,5 s (a pezzi da 500 mob, ~15 ms). Con
  `mobs.sleep_empty_zones` i mob delle zone vuote non vagano.
- **Reset di zona**: il conteggio degli oggetti scandisce ancora tutti gli oggetti del mondo, ora piu' in fretta (~0,6 us a
  oggetto, ~7 ms con 12.000: vedi F12.12C). Un indice per vnum aggiornato dove le cose entrano ed escono,
  guadagnerebbe gli ultimi ms ma costa un rischio di sfasamento che qui non conviene.
- **Salvataggio su SQLite su disco**: 8-21 ms a personaggio (100 personaggi ~0,8-1 s a giro); gira in un task a parte, ma le parti in
  Python (serializzazione, aiosqlite) occupano il loop a pezzi. PostgreSQL: vedi «Misure».
- **Login**: argon2 nel thread pool, 64 MB e ~0,1-0,2 s di CPU a login: 100 login insieme impiegano ~7-13 s (le misure di `login`).
- **Pause sporadiche**: con 100 client, oltre ai giri sopra, il loop si ferma qualche volta 100-400 ms. Diagnosi (estensione di prova
  con `gc.callbacks` e un thread di guardia che stampa lo stack del thread principale quando il loop tarda oltre 150 ms): GC di
  generazione 2 fino a ~130 ms (heap ~190 MB), generazione 1 fino a ~40 ms; con la macchina carica le pause cadono in punti a caso
  (`sock.send`, `randint`): e' il processo che non ha la CPU, non il codice. Rimedio applicato in F12.12C: `performance.gc_freeze`
  (sopra); le pause dovute al processo senza CPU restano.

### Memoria in un'ora (2026-12-12)

`--clients 50 --duration 3600 --db postgres`. Prima: RSS da 180 a 200 MB, pendenza 0,34 MB/minuto (0,25 nella seconda meta'). La causa
principale erano i cadaveri fuori da terra, che non marcivano mai (19, 79, 149 addosso ai client in tre campioni a 2 minuti). Con la
correzione: da 180 a 192 MB, 0,16 MB/minuto (0,12 nella seconda meta'), oggetti del mondo stabili intorno a 13.000. Il resto non e'
spiegato: mucchi di monete a terra che nessuno raccoglie, cache o frammentazione; per deciderlo serve una prova di piu' ore. La
seconda misura aveva attiva una diagnostica che conta gli oggetti ogni 5 minuti, quindi le sue latenze non si confrontano.

Le latenze misurate fra il 2026-12-10 (`5afac93`, il prompt si rimanda dopo i messaggi spontanei) e il 2026-12-12 non valgono: il
client prendeva quel prompt per la risposta.

## Tetti dei test

`tests/test_perf_budget.py` (marker `perf`, `uv run pytest -q -m perf -s`). Le soglie sono circa 5 volte il massimo misurato qui
(i7-1165G7), cosi' un test fallisce per un peggioramento di diverse volte e non per una macchina un po' piu' lenta o occupata;
I tetti di F12.12C non sono stati toccati: le misure sono scese, le soglie restano larghe (5 volte il massimo di prima) perche' un
fallimento segnali un peggioramento di diverse volte; provati anche su un solo core condiviso (`taskset -c 0`, circa 2 volte piu' lento): tutti verdi con margine di almeno 2,4 volte.

| Tetto | Carico | Misura | Soglia |
|---|---|---|---|
| `RESET_ZONE_MS` | reset di una zona, ~2.000 mob e ~4.000 oggetti nel mondo | 4,5-9 ms (dopo F12.12C 1,9) | 50 ms |
| `RESET_ALL_MS` | reset di tutte le 21 zone, di fila | 67-106 ms (dopo F12.12C 26) | 500 ms |
| `MOBILE_MS` | un giro dei mob su ~2.000 mob | 56-67 ms | 350 ms |
| `VIOLENCE_MS` | round con 50 mob che combattono, senza giocatori | 2-4 ms | 20 ms |
| `SAVE_50_MS` | salvataggio periodico di 50 personaggi cambiati, SQLite | 116-126 ms (226 con la macchina carica) | 1000 ms (dipende dal disco) |
| `CROWD_VIOLENCE_MS` | round con 50 giocatori e 50 mob nella stessa stanza | 350-520 ms (650-1300 con la macchina carica; dopo F12.12C 165-172) | 2500 ms |
| `CROWD_BLOCK_MS` | blocco piu' lungo del loop in quel round fatto dal Ticker | 49-65 ms con la macchina carica (dopo F12.12C 29) | 150 ms |
| `BUDGET_MS` | p95 di pulse e lag con 50 giocatori collegati fermi | pulse 0,1 ms, lag ~1 ms | 50 ms |

Il job `perf` della CI (`.github/workflows/ci.yml`) li lancia a ogni push: sono stabili anche su un core condiviso, quindi su un runner
di GitHub.
