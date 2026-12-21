---
type: Module
title: Trasporti pubblici (carrozze e battelli)
description: "Linee di mezzi che vanno avanti e indietro tra fermate, in YAML transport*.yaml; stato in memoria, un giro al secondo; in src/pachimud/transport/"
tags: [transport, world, tick]
status: stable
generated:
  by: claude-code/sonnet-5.5
  at: "2026-12-15T12:00:00Z"
sources:
  - id: src
    resource: /src/pachimud/transport/service.py
---
# Trasporti pubblici

**Scopo**: il mezzo e' una **stanza** con flag `TRANSPORT` (non un'uscita); chi sale ci resta, la linea sposta il mezzo di fermata in fermata. Si sale con `enter <parola>`, si scende con `leave`, `route` mostra la linea.[^src]

## File chiave
| file | ruolo | simboli |
|---|---|---|
| `transport/schema.py` | schema YAML `transport*.yaml` (cartella di zona) | `LoaderTransport`, `LoaderTransportsFile`, `ServiceHours` (`covers`), `KEYWORDS` |
| `transport/service.py` | stato e regole | `Line` (dataclass di stato), `load_lines`, `get_lines`, `invalidate`, `tick`, `board`, `alight`, `line_here`, `line_of_vehicle`, `in_service`, `route_lines` |

Chiamanti: `command/movement.py` (`enter` -> `board`), `command/misc.py` (`leave` -> `alight`), `command/transport.py` (`route`), `server/tick.py::Ticker.transports` (un giro al secondo, eccezioni loggate), `ZoneManager.reload_zone` (-> `invalidate`), controllo `content/transportcheck.py` (`validate`: `transport-vehicle-flag`, `transport-vehicle-shared`).

## Campi di una linea (`LoaderTransport`)
`id` (`^\w+$`, unico nel mondo), `name`, `kind` (`coach|ferry`; le parole predefinite stanno in `words.transport.<tipo>` dei cataloghi, unite fra le lingue), `vehicle_room` (non puo' essere una fermata), `stops` (>=2 vnum; andata e ritorno), `stop_seconds` (default 10), `fare` (oro), `keywords`, `travel` (secondi fra due fermate, 0 = arrivo immediato) o `legs` (uno per tratta, len = stops-1, vale al posto di `travel`), `hours` (`open`/`close` in ore di gioco, passa la mezzanotte; assente = sempre).

## Flussi e invarianti
- **Stato**: `srv.transport_lines` (dict id -> `Line`) letto una volta da tutte le cartelle di zona (`get_lines`; se le zone non sono caricate chiama `load_zones`). Un file errato e' loggato e saltato. Lo stato non si salva: al riavvio le linee ripartono dalla prima fermata.
- **`Line`**: `index`/`step` (verso), `wait` (secondi di sosta), `transit` (secondi di viaggio che restano; >0 = in viaggio, non si sale ne' si scende), `parked` (fermo al capolinea fuori orario).
- **`tick`** (1 s): se `transit` conta alla rovescia e arriva (`_arrive` = `advance` + echo `arrives` alla fermata e `stopped` nel mezzo); altrimenti, se e' a un capolinea fuori orario (`in_service` con `srv.game_time().hours`) resta parcheggiato (echo `service_over` una volta, e la sosta si ricarica); altrimenti conta `wait` e alla scadenza echo `departs`/`moving` e parte (`transit = leg_seconds`; se 0 arriva subito).
- **`board`**: ritorna `False` se la parola non e' un mezzo fermo qui (il comando `enter` prosegue); fuori orario messaggio `closed`; senza soldi `no_fare`; i seguaci in piedi nella stanza salgono insieme. **`alight`**: `False` se non si e' in un mezzo; in viaggio `travelling`; sceglie `line.stop`, seguaci compresi.
- Messaggi: chiavi i18n con prefisso `transport.*` (`P = "transport"`).

## Punti di estensione
Solo dati: nuovi `transport*.yaml` in una zona (anche in strati `extends_zone`); flag stanza `TRANSPORT` in `definitions/tables/flags.yaml`.

## Persistenza
Nessuna.

## Test
`tests/test_transport.py`.

## Collegamenti
`/modules/zone.md` (reload, `invalidate`), `/modules/weather.md` (ora di gioco), `/modules/server.md` (Ticker), `/modules/command-core.md`; `docs/trasporti.md`.

[^src]: transport/schema.py, transport/service.py, server/tick.py, command/transport.py, content/transportcheck.py (intestazione)
