---
type: Module
title: Struttura dell'estensione clanwar
description: "Codice delle guerre di clan (War, WARS, tabella clan_war, settings, death_save); src/pachimud/extras/clanwar/."
tags: [extra, clanwar, clan, struttura]
status: stable
generated:
  by: claude-code/sonnet-5.5
  at: "2026-12-15T12:00:00Z"
sources:
  - id: src
    resource: /src/pachimud/extras/clanwar
---
# Struttura dell'estensione clanwar

Funzionamento: `/features/clanwar.md`, `docs/guerre-di-clan.md`. Qui la mappa del codice (`src/pachimud/extras/clanwar/`). Richiede `pachimud.extras.clan`.

## File chiave
| file | ruolo | simboli |
|---|---|---|
| `__init__.py` | `register()`: importa commands, `setup()` | |
| `settings.py` | `extension_settings.clanwar` (Pydantic `extra="forbid"`) | `Settings` (`mode` pk/safe, `accept_hours`=24, `start_hours`=48, `start_tolerance`=4, `duration_hours`=24, `glory_win`=20, `glory_loss`=10, `cooldown_hours`=72), `load(srv)` |
| `models.py` | tabella | `ClanWar` (`clan_war`) |
| `service.py` | regole | dataclass `War` (`side`, `other`), `WARS`, `LIVE`, `CIRCLE=2`; `propose`/`answer` (async), `score`, `on_death`, `saver`, `allows_pvp`, `finish`, `update`, `remind`, `load_wars` (async), `recently_ended`, `_save`, `_reward`, `stats_line`, `gmcp_info` |
| `commands.py` | `@async_command("clanwar")` (alias in `definitions/commands/clanwar.yaml`): `<sigla> <ore>` dichiara, `yes/si/no` risponde, senza argomenti stato | `clanwar` |
| `setup.py` | agganci | `model_module(...)`, `pvp_allowed`, `death_save`, `on_event("startup", load_wars)`, `"death"`, `"second"`, `"login"`, `gmcp_package("Clan.War")` |

## Flussi e invarianti
- Stati: `offer` -> `scheduled` -> `active` -> `ended`; terminali alternativi `refused`, `expired`. `LIVE = (offer, scheduled, active)` e' cio' che `load_wars` ricarica all'avvio.
- `propose`: Cerchio di Guerra = `Character.clan_military` <= 2 (`in_circle`); ore valide se `|hours - start_hours| <= start_tolerance`; errori (chiavi `commands.clanwar.errors.*`): `level`, `self`, `hours`, `busy`, `cooldown`. Salva su DB prima di aggiungere a `WARS`.
- `update` (evento `second`): `offer` scade a `min(declared_at + accept_hours, start_at)`; `scheduled` -> `active` a `start_at`; `active` -> `finish` a `end_at`.
- Modalita' `pk`: `on_death` conta il punto (morte normale). Modalita' `safe`: `saver` (`death_save`) conta il punto, ripristina PF, porta a `srv.start_room`. `score` vale solo tra clan in guerra `active` (`active_between`) e per uccisione di un `Character` (responsabile via `fight.responsible`); aggiorna l'obiettivo `war_points`.
- `allows_pvp` (`pvp_allowed`): PKILL solo tra i due clan in guerra attiva.
- Scritture DB senza attendere: `_spawn` crea un task e registra l'errore. Gloria e diario via `extras.clan.service` (`clan_by_tag`, `add_glory`, `diary_add`).
- `War.kills` (uccisioni per giocatore, per `signore_della_guerra`) e' la colonna JSON `clan_war.kills`: si salva a ogni punto e si rilegge all'avvio.
- Le sigle dei clan sono testo senza FK (shortcut: un clan sciolto lascia la guerra).

## Persistenza
Tabella `clan_war` (`ClanWar`): `id`, `host`, `guest` (indicizzati), `state`, `declared_at`, `start_at`, `end_at`, `ended_at`, `score_host`, `score_guest` (`UTCDateTime`). Migrazione `src/pachimud/migrations/versions/e4b8c2d6f1a3_clan_war.py`.

## Test
`tests/test_extra_clanwar.py` (impostazioni, dichiarazione, pausa, rifiuto/scadenza, inizio/fine, pk/safe, gloria e pareggio, login, GMCP `Clan.War`, ricarica da DB, migrazione = modelli).

## Collegamenti
`/features/clanwar.md`, `/modules/extra-joust.md`, `/modules/config.md`, `/modules/fight.md`; `docs/guerre-di-clan.md`.

[^src]: letti tutti i `.py` di `extras/clanwar/`.
- `tables/clanwar.yaml`: `circle` e le soglie dell'obiettivo SIGNORE DELLA GUERRA (`warlord_total`, `warlord_single`), e `gmcp_states` (le parole di `Clan.War.stato`), lette da `balance`.
