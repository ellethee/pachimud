---
type: Module
title: "GMCP: router, supports, pacchetti"
description: "Struttura del GMCP: GMCPRouter, route Core.* e *.Get, Core.Supports, payload e giro periodico; in server/gmcp/."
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
Parte tecnica del GMCP (telnet). Pacchetti e campi sono in `docs/gmcp.md`: qui solo la struttura del codice.

## File chiave
| file | ruolo | simboli |
|---|---|---|
| `server/gmcp/router.py` | registrazione e dispatch | `GMCPRouter.route(command, model)`, `dispatch(package, data, player)` |
| `server/gmcp/dispatcher.py` | istanza unica condivisa | `gmcp_router` |
| `server/gmcp/__init__.py` | importa le route (effetto collaterale) | `core_routes`, `generic_routes`, esporta `gmcp_router` |
| `server/gmcp/schemas.py` | modelli Pydantic in ingresso/uscita | `GMCPBaseModel` (chiavi in minuscolo), `CoreHello`, `CoreSupports` (RootModel di liste), `CharVitals`, `CharStatus`, `RoomInfo` |
| `server/gmcp/core_routes.py` | `Core.Hello`, `Core.Supports.Set/Add/Remove` | `handle_core_*` |
| `server/gmcp/supports.py` | cosa si puo' inviare | `package_supported`, `SUPPORT_PACKAGES` |
| `server/gmcp/payloads.py` | payload base per ogni client (nomi IRE per `Room.Info`: `num`, `area`, `environment`, `details`, `exits`, `doors`; `Char.Status` esteso) | `room_info`, `char_vitals`, `char_status`, `hit_bonus`, `damage_bonus`, `SHORT_DIRECTIONS` |
| `server/gmcp/generic_routes.py` | `Char.Vitals.Get`, `Char.Status.Get`, `Room.Info.Get` e `reply_to_get` (usato anche da `api.gmcp_package`): rimandano lo stato su richiesta | `reply_to_get` |
| `server/gmcp/state.py` | i pacchetti di stato: nome -> `fn(player)` (`STATE_PACKAGES`: `Char.Name/Info/Vitals/Status/Attributes/Resistances`, `Room.Info`, `World.Clock/Sky`, `Comm.Channel.List`) | `STATE_PACKAGES` |
| `server/gmcp/comm.py` | `Comm.Channel.Text` (`send_text`, chiamato da canali, `say`, `tell`), `Comm.Channel.List` (con `enabled`), `Comm.Channel.Enable`/`Disable` (`switch`; `LISTEN_FLAGS`: canale -> preferenza che lo spegne) e `Comm.Channel.Players` | `send_text`, `channel_list`, `switch`, `channel_players` |
| `server/gmcp/keyed.py` | le liste con differenze: `diff(old, new)` e `send_list` (`List` la prima volta o su richiesta, poi `Add`/`Update`/`Remove`; con `ire=` la forma IRE: lista nuda, niente `Update`, `Remove` con i nomi; l'ultimo elenco sta in `Player.gmcp_sent[chiave]`) | `diff`, `send_list` |
| `server/gmcp/items.py` | gli oggetti: payload (`item_payload`: `id`, `name`, `attrib` IRE, `vnum`, `type`, `wear`, `weight`, `flags`, `condition?`), `id` numerico assegnato a richiesta (`item_id`: `instance_id` vale 0 per gli oggetti creati dal gioco), `Char.Items` (`inv`, `room`, `rep<id>`), `Char.Equipment`, `Shop.List`, giro periodico delle liste (si iscrivono a `keyed.LISTS`, `keyed.sync_lists`); le richieste `Char.Items.Inv/Room/Contents`, `Char.Equipment.Get` sono in `generic_routes.py` | `item_payload`, `send_inventory`, `send_room`, `send_contents`, `send_equipment`, `shop_list`, `sync` |
| `server/gmcp/ids.py` | `thing_id`: un numero per ogni cosa (oggetto, creatura, giocatore) assegnato alla prima volta e valido finche' esiste; lo stesso in `Char.Items`, `Group.List`, `Combat.Status` | `thing_id` |
| `server/gmcp/people.py` | `Room.Players` (`Room.AddPlayer`, `Room.RemovePlayer`); i mostri sono righe di `Char.Items` room (`items.mob_payload`) | `send_players` |
| `server/gmcp/group.py`, `combat.py` | `Group.List`; `Combat.Status`, `Combat.Share` (`record_damage` da `fight.combat.damage`, `end_round` azzera `Player.gmcp_damage` a combattimento finito) | `group_list`, `combat_status`, `combat_share`, `record_damage` |
| `server/gmcp/effects.py` | `Char.Effects` (righe `{id, name, expiring}`), `Char.Defences`, `Char.Afflictions` (forma IRE: lista nuda `{name, desc}`, `Remove` con i nomi, `ire_rows`) per effetto di `character.affects`; difesa/malanno = la magia che lo mette (`SkillManager.affect_skill`, memorizzato) e' non violenta/violenta | `send_effects`, `send_defences`, `send_afflictions` |
| `server/gmcp/skills.py` | `Char.Skills.Get` -> `Groups`/`List`/`Info` delle voci conosciute (`SkillManager.known`) | `reply` |
| `server/gmcp/sync.py` | il giro periodico (`Ticker.gmcp`): manda i pacchetti cambiati a chi li ha chiesti | `sync(player)` |

## Flussi e invarianti
- **In ingresso**: `Player.on_gmcp` (limitato: raffica 20, 5/s, 4096 caratteri) -> `spawn(gmcp_router.dispatch(...))`. `dispatch`: nome in minuscolo; payload solo oggetto/lista/`None` (None = `{}`); validazione Pydantic (errore = log + `False`); handler sync o async; un'eccezione nell'handler e' loggata, mai propagata.
- **Registrare una route**: `@gmcp_router.route("Nome.Pacchetto", ModelloPydantic)` nel modulo `*_routes.py`; il modulo deve essere importato da `gmcp/__init__.py`, altrimenti la route non esiste. Usare sempre `gmcp_router` di `dispatcher.py`, non crearne un altro.
- **In uscita**: `Player.send_gmcp(package, data, force=False)` invia solo se `package_supported` (`Core.*` sempre; altrimenti il client deve aver chiesto il pacchetto o un genitore: chi supporta `char` riceve `Char.Vitals`, non `Room.Info`); `force=True` salta il controllo; accetta anche modelli Pydantic.
- **Stato inviato**: `Player.send_changed(package, data)` rimanda solo se il valore e' cambiato (`Player.gmcp_sent`). `Player.gmcp_eq`, `gmcp_affects`, `gmcp_warned`, `gmcp_damage` tengono lo stato degli eventi (equipaggiamento, effetti, danno del gruppo).
- **Giro periodico**: `Ticker.gmcp` (a scaglioni, `performance.gmcp_slices`; `Player.gmcp_slot` assegnato a rotazione) chiama `sync.sync(player)` per ogni giocatore con `gmcp_supports` non vuoto: i pacchetti di `STATE_PACKAGES` e quelli delle estensioni (`GMCP_PACKAGES`), ciascuno solo se il client lo vuole (`Player.wants` = `supports.package_wanted`: gli `AUTO_PACKAGES` anche con il genitore, gli altri nominati o con un genitore di due segmenti) e se e' cambiato (`send_changed`, memoria in `gmcp_sent`). `.Get` risponde sempre e aggiorna `gmcp_sent`.
- `VITALS_FIELDS` (`pachimud.hooks`, decoratore `vitals_field`) permette alle estensioni di aggiungere campi a `Char.Vitals`.
- Dopo `Player.set_character` / movimenti: `send_room_info`, `send_char_vitals`, `send_char_status`, `send_char_died` (alla morte); prima di chiudere (quit, rent, disconnect, purge, arresto) `Player.goodbye(reason)` manda `Core.Goodbye`.

## Punti di estensione
`@gmcp_router.route(...)`, `gmcp_package` e `VITALS_FIELDS` in `hooks.py`, `SUPPORT_PACKAGES`.

## Test
`tests/test_gmcp.py` (anche porte segrete in `Room.Info`, `.Get`, `Core.Goodbye`); `tests/test_gmcp_items.py` (liste, differenze, contenitori, equipaggiamento; helper `tests/gmcp_helpers.py`); `tests/test_gmcp_effects_skills.py`; `tests/test_gmcp_comm.py`; `tests/test_gmcp_room_group_combat.py`; `tests/test_mudlet_package.py` (pacchetto Mudlet).

## Collegamenti
`/modules/server.md`, `/modules/server-security.md`; `docs/gmcp.md`; client Mudlet di esempio: `tools/mudlet/pachimudlet/` (barre e mappa da `Char.Vitals`, `Char.Status`, `Room.Info`; pannello con orario/cielo, `Room.Players`, `Combat.*`, `Group.List`, `Char.Effects`, `Char.Skills`, `Char.Equipment`, `Char.Items` (e contenuto dei contenitori); chat; `lua/15-lists.lua` applica `List/Add/Update/Remove`, `lua/35-window.lua` apre le finestre (MiniConsole in contenitore spostabile), `lua/40-panel.lua` chiede i pacchetti con `Core.Supports.Add` e li ripete a `gmcp.Char.Name`, `lua/50-chat.lua`).

[^src]: letti: `server/gmcp/*.py` (router, dispatcher, supports, core_routes, schemas, payloads, generic_routes, sync), `server/player.py`, `server/tick.py`.
