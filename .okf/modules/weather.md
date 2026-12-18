---
type: Module
title: Orologio di gioco, meteo, luce ed eventi
description: "Tempo mud dall'orologio reale, meteo a pressione, luce globale, bus di eventi (hour, kill, death...) per mob ed estensioni; in src/pachimud/weather/"
tags: [weather, time, events, extensions]
status: stable
generated:
  by: claude-code/sonnet-5.5
  at: "2026-12-15T12:00:00Z"
sources:
  - id: src
    resource: /src/pachimud/weather/state.py
---
# Orologio di gioco, meteo, luce ed eventi

**Scopo**: tre cose piccole nello stesso pacchetto: l'ora mud calcolata dall'orologio reale (`clock.py`), lo stato del cielo e della luce (`state.py`) e il **bus di eventi** a cui si iscrivono estensioni e logica di gioco (`events.py`). `weather/__init__.py` riesporta `Event`, `GameTime`, `Weather`, `get_weather`, `mud_time_passed`, `emit`, `set_weather`, `subscribe`.[^src]

## File chiave
| file | ruolo | simboli |
|---|---|---|
| `weather/calendar.py` | il calendario dai dati (`tables/calendar.yaml`): ore, giorni, mesi, settimana, stagioni, alba/tramonto per mese, mesi caldi e di bassa pressione, luna (`moon`: ciclo, ore, fasi), soglie della pressione (`pressure`) e ore di buio all'avvio (`night`); il modello rifiuta un calendario incoerente | `Calendar`, `calendar` (istanza in vigore), `secs_per_year`, `sun_hours`, `season_signal` |
| `weather/clock.py` | l'ora mud dal calendario | `GameTime` (frozen; `weekday`), `mud_time_passed(now, epoch, secs_per_hour=75)` |
| `weather/state.py` | cielo, pressione, sole/luna, stagioni | `Weather` (`start`, `update`, `season`, `change_weather`, `set_eclipse`), `Event`, `get_weather`/`set_weather`, `SKY_*` |
| `weather/events.py` | iscrizioni e emissione | `EVENTS`, `subscribe`, `emit`, `emit_async`, `_Listeners` (Registry con `snapshot/restore/unregister_module/revert`) |

## Flussi e invarianti
- **Ora**: `PachimudServer.game_time()` = `mud_time_passed(time.time(), cfg.time_epoch, cfg.secs_per_mud_hour)` (default 75 s reali per ora mud). Un `now` prima dell'epoca vale come l'epoca (shortcut documentato).
- **Avvio**: `PachimudServer` crea `Weather.start(game_time())` e lo pubblica con `set_weather` (singleton di modulo). `get_weather()` e' `None` finche' il server non parte: la luce globale vale allora come giorno. Lo leggono `command/weather.py` e gli incantesimi (`skill/object_spells.py`, `builtin_handlers.py`, `advanced_spells.py`).
- **Ogni ora mud** (`Ticker.mud_hour`): `weather.update(game_time)` ritorna una lista di `Event` (chiavi i18n `weather.*`) -> `PachimudServer.send_weather` li manda ai giocatori all'aperto (`is_outside`), filtrando per `scope` (`outdoor` a tutti, `desert`/`arctic`/`other` in base a `Room.effective_climate` o settore `DESERT`); poi i `signals` di calendario accumulati in `Weather.signals` (`week`, `month`, `spring`, `summer`, `fall`, `winter`) sono emessi con `emit(nome, server)`; poi `engine.world_hour` (trigger) e `emit("hour", server)`.
- **`Weather.update`** recupera anche piu' ore se il server era fermo: per ogni ora `_hour_events` (alba/tramonto da `season`, luna con fasi da `moontype`, mezzogiorno, `light_level` 0-4) e `_weather_change` (pressione e soglie da `calendar.pressure`, cielo cloudless -> cloudy -> raining -> lightning). Il cambio di mese emette `weather.month.N` solo per `calendar.month_messages`.
- **Eclissi**: `set_eclipse(True)` azzera la luce e blocca alba/giorno (comando di intervento).
- **Eventi** (`EVENTS`): tempo `startup` (via `emit_async`), `second` (`Ticker`, ogni secondo), `hour`, `week`, `month`, `spring`, `summer`, `fall`, `winter`; gioco `kill(killer, victim)`, `death(victim, killer)`, `login(character)`, `enter(character)` (emesso con `emit_async` da `server/player.py`), `zone_reload(server)` (da `ZoneManager.reload_zone`).
- `subscribe(event, cb)` sostituisce un ascoltatore con lo stesso `key_of` (ricaricare un'estensione non duplica); un errore in un ascoltatore e' loggato e non ferma gli altri. `_Listeners.unregister_module(prefix)` toglie quelli di un modulo (ricarica estensioni), `revert` e' usato da `isolated` (test).
- Trappola: `emit` sincrono non attende le coroutine; per ascoltatori `async` usare `emit_async` (solo `startup`, `login`, `enter` lo fanno).

## Punti di estensione
`subscribe`/decorator d'evento in `pachimud.api` (da verificare il nome esatto del decorator in `hooks.py`), eventi sopra; `Event.key` e' una chiave di locale (`definitions/locales/<lingua>/`, `weather.*`, `weather.moon.*`).

## Persistenza
Nessuna: il meteo riparte da `Weather.start` ad ogni avvio; l'ora deriva dall'epoca di config.

## Test
`tests/test_weather.py` (altri indiretti: `test_tick.py`).

## Collegamenti
`/modules/server.md` (Ticker, `send_weather`), `/modules/zone.md` (`effective_climate`, `zone_reload`), `/modules/trigger.md` (`world_hour`), `/modules/skill.md`; `docs/estendere.md`.

[^src]: weather/__init__.py, clock.py, state.py, events.py; server/tick.py::mud_hour, server/pachimud_server.py::send_weather/game_time
