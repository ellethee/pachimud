---
type: Module
title: "Estensione clan"
description: "Clan: fondazione, livelli sociale e militare, diario, gloria, elezione Capiclan, canali; in src/pachimud/extras/clan"
tags: [extras,clan]
status: stable
generated:
  by: claude-code/sonnet-5.5
  at: "2026-12-15T12:00:00Z"
sources:
  - id: src
    resource: /src/pachimud/extras/clan/__init__.py
---
# Estensione clan

**Scopo.** Sistema dei clan (manuale 8.4): fondazione/scioglimento da parte degli Immortali, appartenenza con livello sociale (1 piu' alto .. 10 aspirante) e militare, titoli, diario, gloria, elezione del Capoclan, urlo e canale di clan, mercenari di clan, condizioni dei trigger. Attivare con `extensions: [pachimud.extras.clan]`. E' la base di `clanwar` e `joust` (`/features/clanwar.md`, `/features/joust.md`). Convenzioni comuni: `/modules/extras-overview.md`.[^src]

## File chiave

| file | ruolo | simboli |
|---|---|---|
| `__init__.py` | `register()`: importa `commands`, `triggers`, chiama `setup()` | `definitions_path` |
| `setup.py` | `model_module`, `on_event("enter")`, `on_event("startup")` | `on_enter`, `maintenance`, `delete_membership` (`@character_deleter`), `setup` |
| `models.py` | tabelle | `Clan`, `ClanMember`, `ClanDiary` |
| `rules.py` | costanti pure | `MAX_MEMBERS`=30, `MAX_ASPIRANTS`=5, `MAX_CIRCLE`=6, `MAX_COMMANDERS`=3, `ASPIRANT`=10, `MERCENARY_SOCIAL`=9, `MERCENARY_MILITARY`=2, `GLORY_FOR_CHANNEL`=30, `GLORY_FOR_DISCOUNT`=400, `in_circle` |
| `service.py` | tutta la logica async su DB; ritorna `str \| None` = chiave d'errore | `clan_by_tag`, `membership`, `all_clans`, `members`, `found`, `disband`, `add_member`, `remove_member`, `set_level`, `set_title`, `set_shout`, `set_vote`, `mark_diary_read`, `add_glory`, `run_election`, `startup_maintenance`, `sync_online`, `diary`, `diary_add` |
| `rewards.py` | gloria e diario di fine evento, in comune a `joust`, `clanwar`, `expedition` (import del servizio pigro: i clan possono essere spenti) | `award`, `spawn` |
| `commands.py` | comandi (tutti `async_command`) | vedi sotto |
| `triggers.py` | condizioni trigger | `clan`, `clanlevel`, `milclanlevel` (`@trigger_condition`) |
| `definitions/locales/{it,en}/commands/clan/clan.yaml` | testi | `commands.clan.*` (anche `commands.clan.diary.unread`, `diary.captain`) |

## Comandi (alias italiano)
`clanlist` (`cllista`), `claninfo` (`clinfo`), `clanleave` (`clesci`), `clanadd` (`claggiungi`), `clanmerc` (`clmercenario`), `clanremove` (`cltogli`), `clanlevel` (`clcambia`), `clantitle` (`cltitolo`), `clanvote` (`clvoto`), `clanshout` (`clurlo`), `clansay` (`cldico`), `noclan`, `clandiary` (`cldiario`). Solo `IMPLEMENTOR` (`@requires_level`): `clanfound`, `clandisband`, `clanglory`. Helper interni: `_ctx(ch, max_level)` risolve `(ClanMember, Clan)` e controlla il livello sociale richiesto; `_fail` traduce la chiave d'errore del service.

## Flussi e invarianti
- **Stato a runtime sul personaggio** (resta nel nucleo, `character/character.py`): `clan_id` (la sigla), `clan_social`, `clan_military`, `clan_title`, `clan_captain`. Lo riallinea `service.sync_online(srv, name)`: va richiamato dopo ogni modifica a membro/livello/titolo del connesso (i comandi lo fanno; l'evento `enter` lo fa all'ingresso in gioco e avvisa delle note di diario non lette, `ClanMember.diary_read`).
- **Una sola appartenenza per personaggio** (`ClanMember.name_key` unico); le chiavi sono nomi in minuscolo (`_key`). Il nome non e' una FK a `player_character`: la pulizia e' manuale (`delete_membership` alla cancellazione; `startup_maintenance` toglie anche le appartenenze senza personaggio, create con estensione spenta).
- **Limiti** in `rules.py` (30 membri, 5 aspiranti, 6 nei cerchi 1-2, 3 comandanti); i controlli sono in `add_member`/`set_level`. I mercenari di clan (`mercenary=True`, social 9, militare 2) spariscono a ogni riavvio (`startup_maintenance` all'evento `startup`).
- **Elezione**: ogni sabato (`today.weekday() == 5`) al riavvio `run_election` conta i `ClanMember.vote` e assegna `is_captain`; la nota nel diario usa `commands.clan.diary.captain`.
- **Gloria**: `add_glory` (mai negativa, aggiorna `glory_record`); `clanshout`/`clansay` richiedono `GLORY_FOR_CHANNEL`. `GLORY_FOR_DISCOUNT` e `Clan.xp_bank` sono previsti ma "ancora senza sedi/comandi".
- Il diario e' una lista per `clan_id`; il numero mostrato da `cldiario <n>` e' la posizione, non l'id.
- Il nucleo conserva: `CLAN_ONLY` con `clan_id` sugli oggetti, campo `clan` dei mob (`same_clan`), riga del `chi` del Capoclan.

## Punti di estensione
Usato da altre estensioni tramite `service.membership/add_glory/diary_add` (e `rewards.award`) e dai campi `clan_*` del personaggio (`clanwar/service.py`, `joust/service.py`). Condizioni trigger `clan: sigla|none|[lista]`, `clanlevel: ">= 2"`, `milclanlevel`.

## Persistenza
| tabella | colonne principali |
|---|---|
| `clan` | `id`, `tag` (unico, minuscolo), `name`, `glory`, `glory_record`, `xp_bank`, `shout`, `titles` (JSON `{"social": {"2": ...}, "military": {...}}`), `created_at` |
| `clan_member` | `clan_id` (FK CASCADE), `name_key` (unico), `name`, `account_id`, `social_level`=10, `military_level`=10, `is_captain`, `mercenary`, `vote`, `diary_read`, `joined_at` |
| `clan_diary` | `clan_id` (FK CASCADE), `text`, `created_at` |

Nessun `extension_settings`.

## Test
`tests/test_extra_clan.py`, `tests/test_extra_clan_commands.py`, `tests/test_trigger_extras.py`.

## Collegamenti
`/modules/extras-overview.md`, `/features/clanwar.md`, `/features/joust.md`, `/features/mercenaries.md`, `/features/triggers.md`, `/modules/character.md`, `docs/estensioni-opzionali.md`, `docs/guerre-di-clan.md`.

[^src]: extras/clan/{__init__,setup,models,rules,triggers,service,commands}.py
