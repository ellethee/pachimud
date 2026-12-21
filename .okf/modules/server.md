---
type: Module
title: "Server di gioco: connessione, Player, Ticker"
description: "PachimudServer (stato globale, avvio/arresto, link dead), Player (una connessione), Login, Ticker a pulse, metriche, MSSP/MCCP/PROXY, colori; in src/pachimud/server/."
tags: [server, telnet, tick, player]
status: stable
generated:
  by: claude-code/sonnet-5.5
  at: "2026-12-15T12:00:00Z"
sources:
  - id: src
    resource: /src/pachimud/server/
---
# Server di gioco: connessione, Player, Ticker

## Scopo
Un solo processo asyncio: `telnetlib3` accetta le connessioni, ogni connessione diventa un `Player` che passa dal `Login` e poi legge comandi; un `Ticker` a impulsi (pulse) fa avanzare il mondo. Lo stato globale e' un unico `PachimudServer` (`server/instance.py::get_server`). Difese e GMCP: vedi `/modules/server-security.md` e `/modules/server-gmcp.md`.

## File chiave
| file | ruolo | simboli |
|---|---|---|
| `server/pachimud_server.py` | stato globale, caricamento di tutto, arresto, link dead | `PachimudServer` (`shell_callback`, `_session`, `make_linkdead`, `expire_linkdead`, `retire_linkdead`, `save_all`, `shutdown`, `send_weather`, `game_time`, `reload_locales`, `get_session`) |
| `server/instance.py` | singleton lazy con lock | `get_server(cfg_path=None)` (la prima chiamata vuole `cfg_path`) |
| `server/player.py` | una connessione telnet | `Player` (`do_login`, `start_listening`, `write`, `tell`, `t`, `ask`, `edit_text`, `take_over_by`, `close`, `throttled`, `send_gmcp`, `send_changed`, `show_room`) |
| `server/login.py` | account, scelta/creazione personaggio, menu | `Login` (`run`, `authenticate`, `create_account`, `create_character`, `select_character`, `menu`, `delete_character`), `Back` |
| `server/tick.py` | loop a pulse | `Ticker`, `Timing`, `BUDGET_MS`, `WINDOW`, `GMCP_PULSES` |
| `server/metrics.py` | contatori in memoria | `METRICS`, `Metrics.command_failed`, `snapshot`, `log_line`, `rss_mb` |
| `server/protocols.py` | MCCP2, PROXY v1/v2, MSSP | `TelnetServerMccp2`, `proxied_server`, `parse_proxy_header`, `mssp_variables`, `offer_mssp` |
| `server/colors.py` | tag colore `{r}`, `{123}`, `{orange}`, `$cSSTT` | `colorize`, `escape_colors`, `unescape_colors`, `is_color_tag` |
| `server/editor.py` | editor di testo a piu' righe (puro) | `TextEditor`, `FINISH` |
| `server/line_reader.py` | lettura riga con tetto | `readline_limited` |
| `server/announce.py` | avvisi a tutti/agli immortali | `announce(srv, key, immortals=False, **params)` |
| `server/save_alerts.py` | avvisi immortali sui salvataggi che falliscono | `SaveAlerts.report(kind, failed)` |
| `server/base_manager.py` | base dei manager (`srv`, `cfg`) | `BaseManager` |
| `server/livectl/` | canale di controllo per l'editor | vedi sotto |
| `server/player_helpers.py` | `strip_control_chars` | |

## Flussi e invarianti
- **Avvio** (`pachimud.__init__::run_server`, `/modules/cli.md`): `get_server(cfg)` -> `room_store.load()` -> evento `startup` -> carica la zona di `start_room` (errore subito se manca) -> `gc.freeze()` se `performance.gc_freeze` -> `telnetlib3.create_server(shell=shell_callback, force_binary=True, compression=protocols.mccp, protocol_factory=...)` -> `Ticker` + task -> `LivectlServer` se attivo -> attende `stop_event`.
- **Costruttore `PachimudServer`**: ordine fisso: config, `Security`, engine/session factory, `discover_commands()`, `load_extensions`, `apply_command_definitions`, `apply_tables`, razze, classi, tabelle (abilita', liquidi, progressione), social (`register_socials` dopo i comandi: i social si cercano per ultimi), skill, manager di oggetti/mob/zone, `RoomObjectStore`, `Dialogue`, `Weather`, `Translator`. Razze o classi vuote -> `RuntimeError`.
- **Connessione**: `shell_callback` -> `offer_mssp` -> `Security.connect(ip)` (rifiuta `locked`/`crowded`) -> `_session` -> `Player.do_login` (`Login.run`; se il personaggio e' gia' in gioco `take_over_by` chiude la vecchia connessione, se e' link dead lo riprende) -> ingresso in stanza (salvata o `start_room`, `hometown` = stanza d'ingresso, evento `login`) -> `Player.start_listening`.
- **Ciclo comando** (`start_listening`): prompt -> `ask` -> `throttled()` (secchio `RateBucket`, immortali esenti; `flood_disconnect` chiude) -> `expand_alias` -> `!` ripete -> `command.parser.parse` -> escape colori sugli argomenti se non immortale (tranne `COLOR_COMMANDS={"prompt"}`) -> attesa `waits` -> `intercepted` -> chiamata (sync o awaitable). Errori: `CommandSyntaxError`/`CommandError` -> messaggio; ogni altra eccezione -> `METRICS.command_failed` (log, contatore, avviso immortali al massimo ogni `ALERT_EVERY`=60 s). Un comando che fallisce non butta fuori il giocatore.
- **`Player.write`**: normalizza `\n` in `\r\n`, passa da `colorize`, chiude il client se il buffer supera `MAX_OUTPUT_BUFFER` (1 MB); se `at_prompt` rimanda il prompt (`_reprompt`) una volta per raffica; inoltra allo snoop (`snoop_by`). `tell(*lines)` = riga vuota + righe (con preferenza `compact` toglie le vuote in coda).
- **`Player.t(key)`**: traduce nella lingua dell'account; `skill:<id>.<chiave>` legge `messages:` del YAML della skill (`/modules/i18n.md`).
- **Fine connessione**: `_session` in `finally`: se `shutting_down` non salva (lo fa `shutdown`); se `replaced` chiude e basta; altrimenti salva e, se il salvataggio riesce ed e' `quit`, `player.close()`, altrimenti `make_linkdead`. Link dead: il personaggio resta nella stanza senza `player`, scade dopo `linkdead_timeout` (`Ticker` ogni `pulse_tick` chiama `expire_linkdead`, con `rent=True`); se il salvataggio fallisce resta link dead e si riprova.
- **Arresto** (`shutdown`): `shutting_down=True`, ferma il Ticker, annulla il conto alla rovescia, avvisa (`server.reboot`/`server.shutdown`), `tcp.close()`, `save_all` (`performance.save_concurrency` alla volta, `save_timeout` ciascuno), `room_store.save`, `objectives.flush`, tutto entro `performance.shutdown_timeout`. Ritorna `False` se qualcosa non e' salvato. Codici d'uscita: 0, 1, `REBOOT_EXIT_CODE`=75 (`shutdown reboot`). Watchdog `threading.Timer` forza `os._exit(1)` dopo `shutdown_timeout + FORCED_EXIT_GRACE`(5 s).
- **Flag globali** su `PachimudServer`: `wizlock`, `silence`, `nokill`, `noportal`, `noastral`, `nosummon`, `reboot`, `shutting_down`; registri pigri (`board_store`, `quest_book`, `trigger_programs`, `transport_lines`) riempiti al primo uso dai rispettivi moduli.

## Ticker (`server/tick.py`)
- Pulse ogni `pulse_ms` (250); il tempo si ricalcola dall'avvio (nessuna deriva). Handler registrati con `on_pulse(every, handler)`; un handler che solleva e' loggato e non ferma gli altri.
| handler | cadenza | cosa fa |
|---|---|---|
| `tick_characters` | `pulse_tick` (240) | rigenerazione, fame/sete, veleno, decadimento oggetti, scadenza missioni, vitali GMCP |
| `save_characters` | `pulse_save` (1200) | task a parte (`_save_all_characters`), un giro alla volta, `save_if_dirty`, poi `objectives.flush` |
| `save_rooms` | `pulse_save` | `room_store.save` (stanze `SAVE_ROOM`) |
| `update_zones` | `pulse_zone` | `zone_manager.update_steps()` con `await asyncio.sleep(0)` fra i reset |
| `violence` / `mobiles` | `pulse_violence` (16) / `pulse_mobile` (30) | round di combattimento / mob aggressivi (`fight.combat`) |
| `flow`, `second`, `transports` | 1 / 1 s / 1 s | correnti e teletrasporti, evento `second`, trasporti |
| `gmcp` | `gmcp_every` | `gmcp.sync.sync` a scaglioni (`performance.gmcp_slices`) per chi ha chiesto pacchetti |
| `expire_linkdead` | `pulse_tick` | scadenza link dead |
| `mud_hour` | `secs_per_mud_hour` | meteo, `trigger.engine.world_hour`, evento `hour` |
| `log_metrics` | `logging.metrics_interval` | riga `Metriche:` (registrato da `run_server`) |
- `Ticker.timings` (`Timing`: `count/mean/p95/max/over_budget`, finestra `WINDOW`=4096) misura per handler, `pulse`, `lag`, `save_round`, `gc`: **riusare, non duplicare**. Letto da livectl `perf.stats` e `snapshot`.

## Metriche (`server/metrics.py`)
`METRICS` (singleton): `commands`, `command_errors`, `logins`, `login_failures`, `saves`, `save_failures`, `last_save`, `peak_players`. `snapshot(srv)` unisce contatori + `Ticker.timings` + `/proc` (`rss_mb`); lo leggono comando `world`, livectl `perf.stats`, riga log. Vedi `docs/osservabilita.md`.

## Protocolli (`server/protocols.py`)
MCCP2 si, MCCP3 no (`_WriterNoMccp3`: il client di telnetlib3 fino a 5.0.3 manda in chiaro dopo `SB MCCP3`). `proxied_server(trusted)`: dagli IP fidati legge l'intestazione PROXY v1/v2 e usa l'IP dichiarato, senza intestazione valida chiude; da altri la ignora. MSSP: campi automatici + `protocols.mssp` (+ `variables`; valore vuoto toglie il campo); `PLAYERS` = `player_count`, senza gli immortali con `invisible`.

## livectl (`server/livectl/`)
Socket Unix (umask 0o177), nello stesso loop del gioco; attivo solo con `livectl.enabled` e `LIVECTL_TOKEN` (>=32 caratteri, letto e tolto dall'ambiente). Protocollo v1 (`protocol.py`: `parse_request`, `Err`, `check_keys`, `get_int/get_bool/get_str`; riga max 4096, risposta max 65536, hello entro 5 s, idle 300 s, 20 richieste/s). `commands.py::Commands.table` mappa nome -> (classe `read`/`write`, funzione, campi): `ping`, `info`, `perf.stats`, `who`, `player.get`, `zone.list`, `instances.list`, `content.validate`, `board.list` (read); `zone.reset`, `zone.reload`, `content.reload`, `board.delete`, `board.clear` (write, solo con `livectl.allow_write`). Ogni comando e' scritto in un file di audit (`audit_path`, default `livectl.audit` accanto al socket). Doc: `docs/livectl-pachimud.md`.

## Punti di estensione
- Eventi `startup`, `login`, `enter`, `second`, `hour` (`pachimud.weather.events.emit/emit_async`).
- `Ticker.on_pulse` per lavoro periodico; `announce` per avvisi.
- Config: `host`, `port`, `idle_timeout`, `linkdead_timeout`, `pulse_*`, `performance.*`, `protocols.*`, `livectl.*` (`/modules/config.md`).

## Persistenza
Salvataggio personaggi via `Character.save_to_db/save_if_dirty` (`/modules/character.md`); `PachimudServer.get_session()` da' una `AsyncSession` per unita' di lavoro (chi chiama fa `commit`).

## Test
`tests/test_tick.py`, `test_performance_f113_tick.py`, `test_metrics.py`, `test_login.py`, `test_proxy_protocol.py`, `test_colors.py`, `test_editor.py`, `test_livectl.py`, `test_wiz_commands.py` (shutdown).

## Anomalie note
- `player.py::Player`: dopo `gmcp_client` c'e' una docstring orfana sul campo `language` (il campo `language` e' dichiarato piu' su, la docstring e' fuori posto).
- `PachimudServer._session` suggerisce `pachimud db upgrade` per un DB non aggiornato.

## Collegamenti
`/modules/server-security.md`, `/modules/server-gmcp.md`, `/modules/config.md`, `/modules/database.md`, `/modules/i18n.md`, `/modules/common.md`, `/modules/cli.md`, `/modules/character.md`, `/modules/command-core.md`, `/modules/fight.md`; `docs/gestione-server.md`, `docs/osservabilita.md`, `docs/prestazioni.md`, `docs/livectl-pachimud.md`.

[^src]: letti: `server/pachimud_server.py`, `instance.py`, `player.py`, `login.py` (struttura), `tick.py`, `metrics.py`, `protocols.py`, `colors.py`, `editor.py`, `line_reader.py`, `announce.py`, `save_alerts.py`, `base_manager.py`, `livectl/{server,commands,protocol}.py`, `__init__.py`.
