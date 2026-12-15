---
type: Module
title: Obiettivi di profilo
description: "Catalogo (tables/objectives.yaml) e avanzamento degli obiettivi sull'account: src/pachimud/objectives/"
tags: [objectives, account]
status: stable
generated:
  by: claude-code/sonnet-5.5
  at: "2026-12-15T12:00:00Z"
sources:
  - id: src
    resource: /src/pachimud/objectives/service.py
---
# Obiettivi di profilo

## Scopo
Contatori e traguardi per **account** (non per personaggio): ogni azione di qualunque personaggio del profilo fa avanzare un `counter`. Il catalogo e' dati
(`definitions/tables/objectives.yaml`, a strati), l'avanzamento e' in `objectives/service.py`. Comando giocatore: `command/objectives.py` (+ `definitions/commands/objectives.yaml`).

## File chiave
| file | ruolo | simboli |
|---|---|---|
| `objectives/catalog.py` | modello e indici del catalogo, registrato con `tables.register("objectives", ...)` | `Objective`, `ObjectiveEntry`, `ObjectivesFile`, `OBJECTIVES`, `BY_ID`, `BY_COUNTER`, `_install` |
| `objectives/service.py` | avanzamento e salvataggio | `add`, `once`, `flush`, `tracked`, `level`, `value`, `data`, `account_of`, `DIRTY` |
| `objectives/__init__.py` | export | `BY_ID, OBJECTIVES, Objective, add, flush, once` |
| `definitions/tables/objectives.yaml` | 49 obiettivi: `id: {counter, target, distinct}` | |

## Flussi e invarianti
- `Objective(id, counter, target, distinct)`: senza `counter` l'obiettivo non si misura ancora (molti sono `{}`); senza `target` conta ma non si completa. `target` ha `ge=1`.
- `add(ch, counter, amount=1, *, arena_ok=False)`: incrementa `Account.objectives["counters"][counter]`; **non conta in stanze `ARENA`** (salvo `arena_ok`, usato dalla vittoria in sfida);
  `account_of(ch)` e' `ch.player.account`, `None` per mob/test (no-op).
- `once(ch, counter, key=None)`: conta una sola volta per chiave (default nome del personaggio) usando `data["seen"][counter]`; chiama `add(..., arena_ok=True)`. Per gli obiettivi `distinct`.
- `_check`: a traguardo raggiunto scrive `data["done"][id] = data` (YYYY-MM-DD) e avvisa con `objectives.completed` + `objectives.items.<id>.name`. 
- `level()` ritorna 5 se raggiunto il target, altrimenti 0 (livelli intermedi non noti).
- Struttura di `Account.objectives` (JSON): `{"counters": {}, "seen": {}, "done": {}}`.
- **Salvataggio**: `add`/`once` marcano `DIRTY[account.id]`; `flush()` (chiamata da `server/tick.py` nel giro di salvataggio e da `server/pachimud_server.py` all'arresto, dopo i personaggi) fa `UPDATE account SET objectives`; in errore rimette in `DIRTY` e ritorna i nomi falliti; su `BaseException` (arresto) rimette tutto.
- Chi produce contatori (grep `objectives.add`/`once`): `fight/combat.py`, `command/quests.py`, `quest/missions.py`, `quest/state.py`, `mount/personal.py`, `command/bank.py`, `command/tavern.py`, `extras/{bounty,clanwar,invasion,joust,wild}`; le estensioni aggiungono obiettivi con id nuovi nel loro `definitions_path`.
- **Ricompense**: `reward: {gold, quest_points, practices}` (modello `RewardEntry`, `extra=forbid`) per obiettivo; `_reward` le dà al personaggio che completa, una volta sola per profilo (`done`), e avvisa con `objectives.reward`. Tre fasce nel YAML: A (1000 oro, 1 pq), B (5000, 3 pq, 1 pratica), C (20000, 10 pq, 3 pratiche).
- Ogni obiettivo con contatore ha `target` e `reward`. Contatori nuovi: `dragon_kills`, `adept_undead_kills`, `adept_demon_kills`, `mob_corpse_gold`, `adept_skinned`, `adept_desperate_flees`, `adept_group_rescues`, `group_healed_in_combat`, `group_exp`, `adept_disarms`, `adept_coin_thefts`, `adept_backstabs`, `traps_disarmed`, `sanctuary_dispels` (combattimento, adepto = livello 41+); `login_days` (`once` con la data), `mastered_skills`, `adept_survivors` (usa `trigger_vars["deaths"]`), `runed_objects`, `teleports` (conta per chi lancia), `rarities_identified`; `mercenary_hires`, `market_products`, `souls_taken`, `wars_finished` (estensioni).
- Ogni obiettivo del catalogo ha un contatore. Sistemi nuovi: `rejuvenated` (incantesimo `rejuvenate`, `Character.rejuvenated_seconds`), `pure_fifties` (`trigger_vars["hasted"]`) e `combos_completed` (`objectives/combos.py`, tabella `objective_combos.yaml`, `gain_level`), `oggetti_riforgiati` (comando `riforgia` di `invasion`), `raw_gathered` (`/modules/extra-gather.md`), `jackpots` (`/modules/extra-casino.md`), `expeditions_ended` (`/modules/extra-expedition.md`), `dragon_awareness` (`/modules/extra-dragonlore.md`).
- Contatori noti (da YAML): `adept_characters`, `zone_quests`, `legend`, `experience`, `adept_kills`, `missions`, `bounties_cleared`, `joust_points`, `war_points`, `duel_wins`, `mounts_bought`, `mount_kinds`.

## Punti di estensione
Strato YAML `tables/objectives.yaml` (aggiunge id, ridefinisce campi, `-id: ~` toglie); testi in `objectives.items.<id>.name`/`.desc` dei cataloghi (`locales/<lang>/objectives.yaml`).
`tablecheck._objectives` segnala `catalog-missing` se mancano nome/descrizione in una lingua.

## Persistenza
`account.objectives` JSON (migrazione `e3d0c1a5b413`), vedi `/modules/migrations.md`.

## Test
`tests/test_objectives.py`, `tests/test_table_equivalence.py` (sezione `objectives`), `tests/table_snapshot.py`.

## Collegamenti
`/modules/content.md`, `/modules/definitions.md`, `/features/clanwar.md`, `/features/joust.md`, `/features/invasions.md`.

[^src]: letti `objectives/catalog.py`, `objectives/service.py`, `objectives/__init__.py`, `definitions/tables/objectives.yaml`.
