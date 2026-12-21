---
type: Module
title: "GMCP: router, supports, pacchetti"
description: "Struttura del GMCP: GMCPRouter, route Core.* e *.Get, Core.Supports, payload e sync del client italiano; in server/gmcp/."
tags: [server, gmcp]
status: stable
generated:
  by: claude-code/sonnet-5.5
  at: "2026-12-15T12:00:00Z"
sources:
  - id: src
    resource: /src/pachimud/server/gmcp/
---
# GMCP: router, supports, pacchetti

## Scopo
Parte tecnica del GMCP (telnet). Il comportamento del client italiano (pacchetti, campi, eventi) e' in `/features/gmcp-italian.md` e `docs/gmcp.md`: qui solo la struttura del codice.

## File chiave
| file | ruolo | simboli |
|---|---|---|
| `server/gmcp/router.py` | registrazione e dispatch | `GMCPRouter.route(command, model)`, `dispatch(package, data, player)` |
| `server/gmcp/dispatcher.py` | istanza unica condivisa | `gmcp_router` |
| `server/gmcp/__init__.py` | importa le route (effetto collaterale) | `core_routes`, `italian_routes`, esporta `gmcp_router` |
| `server/gmcp/schemas.py` | modelli Pydantic in ingresso/uscita | `GMCPBaseModel` (chiavi in minuscolo), `CoreHello`, `CoreSupports` (RootModel di liste), `CharVitals`, `CharStatus`, `RoomInfo` |
| `server/gmcp/core_routes.py` | `Core.Hello`, `Core.Supports.Set/Add/Remove` | `handle_core_*`, `_detect_italian` |
| `server/gmcp/supports.py` | cosa si puo' inviare | `package_supported`, `SUPPORT_PACKAGES` |
| `server/gmcp/payloads.py` | payload base per ogni client (nomi IRE per `Room.Info`: `num`, `area`, `environment`, `details`, `exits`, `doors`; `Char.Status` esteso) | `room_info`, `char_vitals`, `char_status`, `hit_bonus`, `damage_bonus`, `SHORT_DIRECTIONS` |
| `server/gmcp/generic_routes.py` | `Char.Vitals.Get`, `Char.Status.Get`, `Room.Info.Get`: rimandano lo stato senza accendere il client italiano | `_reply` |
| `server/gmcp/italian.py` | pacchetti del client italiano (parole e soglie in `config/gmcp.py`, `tables/gmcp.yaml`) | `sync(player)`, `char_base`, `char_inv`, `char_stats`, `room_chars`, `room_objs`, `shop_objs`, `eq_at/eq_event`, `affect_events`, `char_groups`, `char_dpm`, `record_damage`, `layout_payload`, `emit`, `look_event`, `world_time`, `world_weather`, `char_sri` |
| `server/gmcp/italian_routes.py` | richieste `*.Get` e `Config.Layout.Set` | `EqSlot`, `LayoutSet`, `_resend` |

## Flussi e invarianti
- **In ingresso**: `Player.on_gmcp` (limitato: raffica 20, 5/s, 4096 caratteri) -> `spawn(gmcp_router.dispatch(...))`. `dispatch`: nome in minuscolo; payload solo oggetto/lista/`None` (None = `{}`); validazione Pydantic (errore = log + `False`); handler sync o async; un'eccezione nell'handler e' loggata, mai propagata.
- **Registrare una route**: `@gmcp_router.route("Nome.Pacchetto", ModelloPydantic)` nel modulo `*_routes.py`; il modulo deve essere importato da `gmcp/__init__.py`, altrimenti la route non esiste. Usare sempre `gmcp_router` di `dispatcher.py`, non crearne un altro.
- **In uscita**: `Player.send_gmcp(package, data, force=False)` invia solo se `package_supported` (`Core.*` sempre; altrimenti il client deve aver chiesto il pacchetto o un genitore: chi supporta `char` riceve `Char.Vitals`, non `Room.Info`); `force=True` salta il controllo; accetta anche modelli Pydantic.
- **Stato inviato**: `Player.send_changed(package, data)` rimanda solo se il valore e' cambiato (`Player.gmcp_sent`). `Player.gmcp_eq`, `gmcp_affects`, `gmcp_warned`, `gmcp_damage` tengono lo stato degli eventi (equipaggiamento, effetti, danno del gruppo).
- **Riconoscere il client italiano**: un pacchetto in `SUPPORT_PACKAGES` in `Core.Supports.*`, o un `*.Get`, accende `Player.gmcp_italian`. Da quel momento `Ticker.gmcp` chiama `italian.sync(player)` (a scaglioni, `performance.gmcp_slices`; ogni `Player.gmcp_slot` assegnato a rotazione) e dopo ogni `*.Get` `_resend` azzera la memoria (`gmcp_sent`, `gmcp_eq`...) e rimanda tutto.
- `sync` manda: `Char.Base`, `Char.Vitals`, `Char.Status`, `Room.Info`, i pacchetti delle estensioni (`pachimud.hooks.GMCP_PACKAGES`, decoratore `gmcp_package`), `World.Time`, `World.Weather`, `Char.Sri`, `Char.Inv`, `Char.Stats`, liste di stanza, `Config.Layout`, `Char.Groups`, `Char.Dpm`, eventi `Char.Eq` e `Char.Affects`. `Config.Layout.Set` salva in `character.layout`.
- `VITALS_FIELDS` (`pachimud.hooks`, decoratore `vitals_field`) permette alle estensioni di aggiungere campi a `Char.Vitals`.
- Dopo `Player.set_character` / movimenti: `send_room_info`, `send_char_vitals`, `send_char_status`, `send_char_death`; prima di chiudere (quit, rent, disconnect, purge, arresto) `Player.goodbye(reason)` manda `Core.Goodbye`.

## Punti di estensione
`@gmcp_router.route(...)`, `gmcp_package` e `VITALS_FIELDS` in `hooks.py`, `SUPPORT_PACKAGES`.

## Test
`tests/test_gmcp.py` (anche porte segrete in `Room.Info`, `.Get`, `Core.Goodbye`); `tests/test_mudlet_package.py` (pacchetto Mudlet).

## Collegamenti
`/features/gmcp-italian.md`, `/modules/server.md`, `/modules/server-security.md`; `docs/gmcp.md`; client Mudlet di esempio: `tools/mudlet/pachimudlet/` (usa solo `Char.Vitals`, `Char.Status`, `Room.Info`).

[^src]: letti: `server/gmcp/*.py` (router, dispatcher, supports, core_routes, schemas, payloads, italian_routes, struttura di italian.py), `server/player.py`, `server/tick.py`.
