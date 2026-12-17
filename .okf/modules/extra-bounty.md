---
type: Module
title: Estensione bounty (taglie e cacciatori)
description: "Taglie su uccisione di mob PROTECTED, cacciatori di taglie, comandi ransom/hunters; src/pachimud/extras/bounty/."
tags: [extra, bounty, taglie]
status: stable
generated:
  by: claude-code/sonnet-5.5
  at: "2026-12-15T12:00:00Z"
sources:
  - id: src
    resource: /src/pachimud/extras/bounty
---
# Estensione bounty (taglie e cacciatori)

**Scopo.** Chi uccide un mob con flag `PROTECTED` finisce in lista nera: gli viene assegnato un cacciatore (mob con spec `cacciatore_di_taglie`, il prototipo col livello piu' vicino alla vittima) e una taglia pende sul personaggio. Il cacciatore lo cerca finche' non lo trova. Si attiva con `extensions: [pachimud.extras.bounty]`; spenta non esistono comandi, spec ne' agganci. Il mondo di serie non contiene cacciatori (`docs/estensioni-opzionali.md`).

## File chiave (`src/pachimud/extras/bounty/`)
| file | ruolo | simboli |
|---|---|---|
| `__init__.py` | `register()`: importa commands/specs, registra lo stato e chiama `setup()`; `definitions_path` (locali it/en) | `register`, `definitions_path` |
| `service.py` | regole e costanti | `state`, `total`, `add_bounty`, `spawn_hunter`, `hunters_of`, `clear`, `pay`, `respawn_hunters`, `has_entry`, `on_kill`, `on_death`; costanti `HUNTER_SPEC`, `BOUNTY_PER_LEVEL=1000`, `SEARCH_DEPTH=3000`, `HUNTERS_FEE=100`, `REVENGE_LEVEL=20` |
| `specs.py` | spec_proc | `@mob_special("cacciatore_di_taglie")` (pulse: attacca o fa un passo verso il ricercato via `zone.pathfinding.find_path`); la stanza `guarnigione` e' solo un marcatore in `definitions/tables/specs.yaml` |
| `commands.py` | comandi | `ransom` (alias `riscatto`), `hunters` (alias `cacciatori`), helper `_at_garrison`; `GROUP="bounty"` |
| `setup.py` | agganci a `pachimud.api` | `on_event("kill", on_kill)`, `on_event("death", on_death)`, `on_event("login", respawn_hunters)` |
| `models.py` | persistenza | `BountyState` |
| `definitions/locales/{it,en}/` | `bounty.yaml` e `commands/bounty/bounty.yaml` (testi comandi) | chiavi `commands.bounty.*`, `fight.bounty.assigned` |

## Flussi e invarianti
- Uccisione: `on_kill(killer, victim)` risolve il responsabile con `fight.responsible.responsible` (un mercenario/seguace fa ricadere la taglia sul padrone). Se la vittima e' `PROTECTED` -> `add_bounty(level = max dei livelli della vittima)`; importo `max(level,1) * BOUNTY_PER_LEVEL`.
- Se la vittima e' un cacciatore (`spec == cacciatore_di_taglie`): se era il SUO cacciatore (`ext["bounty_target"] == nome`) e l'ha ucciso di persona (non un seguace) -> `clear(by_kill=True)` e conta `cleared`; altrimenti attira un nuovo cacciatore con livello `max(victim.level, REVENGE_LEVEL)`.
- Morte del ricercato per mano del suo cacciatore: `on_death` toglie solo quella taglia; gli altri cacciatori continuano.
- Il cacciatore e' un mob con `mob.ext["bounty_target"]` (nome) e `mob.ext["bounty_id"]` (id voce); i mob non si salvano: `respawn_hunters` (evento `login`) li rimette in campo da `state["hunters"]`. Appaiono in `srv.start_room` con `silent_move`.
- Spec `cacciatore_di_taglie` su `pulse`: se la taglia non c'e' piu' (`has_entry` falso) fa `vanish`; in stanza `PEACEFUL` aspetta; stessa stanza -> `combat.hit`; altrimenti `command.movement.move` lungo `find_path`.
- `ransom`/`hunters` funzionano solo se la stanza ha spec `guarnigione` (`spec.registry.spec_of("room", ...)`). `pay` scala `ch.gold` e fa `clear` di tutte le voci; `hunters` costa `HUNTERS_FEE`.
- `clear` incrementa l'obiettivo `bounties_cleared` (`pachimud.objectives`, MANIGOLDO SERIALE).

## Persistenza
Tabella `ext_bounty` (`BountyState(CharacterExt, Base)`), colonna JSON `data` = `{"hunters": [{"id","vnum","amount","victim"}], "cleared": n}`; accesso `ch.ext["bounty"].data`, registrata con `character_state("bounty", BountyState)` e `model_module(...)`.

## Test
`tests/test_extra_bounty.py` (assegnazione, padrone/seguace, uccisione del proprio cacciatore, colleghi, morte, guarnigione, spec, tabella creata da init, estensione spenta).

## Collegamenti
`/modules/fight.md`, `/modules/mob.md`, `/features/mercenaries.md`; `docs/estensioni-opzionali.md`.

[^src]: letti `extras/bounty/{__init__,service,specs,commands,setup,models}.py`, locales `bounty/`.
