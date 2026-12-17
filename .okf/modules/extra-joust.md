---
type: Module
title: Struttura dell'estensione joust
description: "Codice delle giostre di clan (arene, squadre, death_save, GMCP Clan.Joust); src/pachimud/extras/joust/."
tags: [extra, joust, clan, struttura]
status: stable
generated:
  by: claude-code/sonnet-5.5
  at: "2026-12-15T12:00:00Z"
sources:
  - id: src
    resource: /src/pachimud/extras/joust
---
# Struttura dell'estensione joust

Funzionamento: `/features/joust.md`, `docs/giostre.md`. Qui la mappa del codice (`src/pachimud/extras/joust/`). Richiede `pachimud.extras.clan` (gloria e diario passano da `clan.service`); nessuna tabella: giostre solo in memoria.

## File chiave
| file | ruolo | simboli |
|---|---|---|
| `__init__.py` | `register()`: importa commands, chiama `setup()` | |
| `schema.py` | `joust*.yaml` | `Arena` (`id`, `name`, `room_a`, `room_b`, `max_size`=10, `offer`=60 s, `prepare`=30 s, `duration`=600 s, `glory_win`=10, `glory_loss`=5), `JoustFile` (`arenas`) |
| `service.py` | regole e stato | dataclass `Joust` (`arena`, `host`, `guest`, `size`, `until`, `stage`, `teams`, `origin`, `score`, `fallen`; `side`, `standing`), lista globale `JOUSTS`; `propose`, `answer`, `begin`, `eliminate`, `finish`, `update`, `rescue`, `stats_line`, `gmcp_info`; regole del nucleo: `saver`, `allows_pvp`, `no_quit`, `intercept` |
| `commands.py` | `@async_command("joust")` (alias in `definitions/commands/joust.yaml`): senza argomenti stato, `yes/si/no` risponde, `<n> <sigla>` sfida | `joust` |
| `setup.py` | agganci a `pachimud.api` | `zone_file("joust", JoustFile, check_arenas)`, `@zone_loader load_zone_arenas`, `pvp_allowed`, `death_save`, `quit_blocker`, `spell_blocker`, `command_interceptor`, `on_event("second", update)`, `on_event("login", rescue)`, `gmcp_package("Clan.Joust")` |
| `check.py` | `validate` | `check_arenas`; codici `arena-duplicate`, `arena-room-missing`, `arena-same-room` |

## Flussi e invarianti
- Fasi (`Joust.stage`): `offer` -> `prepare` -> `fight`; `update` (evento `second`) fa scadere offerte, passa a `fight` e chiama `finish` a tempo scaduto.
- Solo livello sociale <= `CIRCLE` (2, Cerchio di Comando) lancia/accetta. Un clan puo' stare in una sola giostra (`involved`); una arena per giostra (`free_arena`).
- `begin`: `size = min(richiesto, disponibili dei due clan)`; se 0 la giostra salta. Salva la stanza d'origine in `origin` e teletrasporta con `_send` (smette di combattere).
- Morte in giostra: `saver` (aggancio `death_save`, chiamato da `fight/nodeath.py::saved_by_room`) -> `eliminate`: PF pieni, torna all'origine; 1 punto solo in fase `fight` al responsabile della squadra avversaria (`objectives.add(who, "joust_points", arena_ok=True)`). Squadra a 0 in piedi -> `finish`.
- Vince chi ha piu' punti, a parita' chi ha perso meno; poi pareggio. `_reward` (task asincrono via `_spawn`) assegna gloria e nota di diario con `extras.clan.service.add_glory`/`diary_add`.
- Blocchi: `BLOCKED_COMMANDS` (`flee`, `portal`, `doorway`) in `intercept`; le magie con `escape: true` nel YAML in `no_escape` (`spell_blocker`, quindi anche da pergamene, pozioni e bacchette); `no_quit` blocca l'uscita dal gioco.
- `rescue` (login): chi rientra in una stanza d'arena senza giostra va in `srv.start_room`. Chi e' scollegato resta in gioco fino alla fine (shortcut dichiarato).
- Catalogo arene in `zone_manager.rooms.ext["joust"]`.

## Test
`tests/test_extra_joust.py` (GMCP Clan.Joust, schema, sfida, rifiuto/scadenza, accettazione, preparazione/PKILL, eliminazione, fine, tempo, blocchi, rescue, estensione spenta, `death_save`).

- Le arene (`service.arenas`) si leggono da TUTTE le zone al primo uso (le zone si caricano a richiesta): `joust` funziona anche se nessuno ha mai visitato la zona dell'arena. Test: `tests/test_example_eventi.py`.

## Collegamenti
`/features/joust.md`, `/features/gmcp-italian.md`, `/modules/fight.md`, `/modules/extra-clanwar.md`; `docs/giostre.md`.

[^src]: letti tutti i `.py` di `extras/joust/`.
