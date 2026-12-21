---
type: Module
title: "Comandi: combattimento e abilita'"
description: "Comandi di combattimento, abilita' di classe, psionici, ladri, campo, armi da lancio, oggetti magici, memorize, order; src/pachimud/command."
tags: [command, combat, skills, magic]
status: stable
generated:
  by: claude-code/sonnet-5.5
  at: "2026-12-15T12:00:00Z"
sources:
  - id: src
    resource: /src/pachimud/command/
---
# Comandi: combattimento e abilita'

**Scopo**: la superficie-comando di combattimento, abilita' e magia [^src]. Le regole vere (danni, round, effetti, lancio) stanno in `fight/` e `skill/` ([fight](/modules/fight.md), [skill](/modules/skill.md)); qui solo parsing, controlli e messaggi. Meccanismo comune in [command-core](/modules/command-core.md).

## File chiave

| file (GROUP) | ruolo | simboli |
|---|---|---|
| `fight.py` (fight) | base del combattimento e gruppi | `attack`, `flee_cmd`, `wimpy_cmd`, `group_cmd`, `gname_cmd` |
| `fight_skills.py` (fight) | abilita' base | `backstab` (solo ladri, fuori combattimento), `rescue`, `assist` (l'attesa colpisce l'aiutato), `too_big` |
| `class_skills.py` (fight) | abilita' attive di classe | `disarm`, `doorbash`, `feign`, `bellow`, `quivering`; paladini: `heroic`, `blessing`, `layhands`, `warcry`; i numeri di bilanciamento sono nel `params:` del YAML dell'abilita' (`skill_param` in `fight_skills.py`) |
| (estensione `psionic`, `extras/psionic/commands.py`) | poteri psionici (testi in YAML della skill, chiave `skill:<id>.<chiave>`; vedi `/modules/extra-psionic.md`) | `doorway portal summon canibalize flame aura great blast hypnotize scry psinvis adrenalize meditate shield esp` |
| `thief_skills.py` (skills) | ladri | `sneak hide steal` |
| `field_skills.py` (skills) | abilita' di campo | `swim sign carve tan disguise` |
| `explore_skills.py` (skills) | vedi [command-world](/modules/command-world.md) | `scan first find spy` |
| `skills.py` (skills) | gilda e magia | `practice` (dal maestro), `skills`, `cast` (-> `skill.casting.cast`), `allspells`, `how_good` |
| `memorize.py` (skills) | libro incantesimi | `memorize` (studio per tick), `recall` (lancia senza mana, la copia si perde); `interrupt_study`/`stop_learning` in `skill/memorize.py`; `stop` e' in `general.py` |
| `magic_items.py` (actions) | oggetti magici | `quaff` (pozioni), `recite` (pergamene), `use` (bastone: tutti nella stanza; bacchetta: bersaglio) |
| `ranged.py` (fight) | armi da lancio | `load` (`notch`), `fire`, `shoot` (solo in piedi, non in combattimento), `throw` (flag `THROW`) |
| `order.py` (fight) | seguaci affascinati | `order <chi|followers> <comando>` |
| `shapes.py` (fight) | forme e soffi | `return` (dopo `polymorph self`, o da `switch`), `breath` |
| `consider.py`, `track.py` | valutazione e caccia | `consider_cmd` (+ `mob_level_bonus`, `get_approx`), `track_cmd` (abilita' `hunt`, `hunt_multiplier` per classe) |

## Flussi e invarianti

- **Skill in YAML**: `kick`, `bash`, `berserk`, `springleap` e i comandi `type: skill` di `definitions/commands/fight.yaml` non hanno funzione Python: `declared._skill` chiama `skill.actions.perform(character, skill_id, target)` con l'`action:` del YAML della skill. Il target e' `MaybeCritter` (o chi combatte con te). Istantanea in `tests/skill_action_snapshot.py`; doc `docs/abilita-yaml.md`.
- **Guardie**: la posizione minima, `waits` (attesa dopo azione, `character.wait_until`; il dispatcher attende invece di rifiutare) e il livello vengono dal YAML/decoratore (core). Decoratori locali: `requires_level`, `not_while_fighting`, `cooldown`.
- **Limiti per classe/tempo**: `quivering` una volta alla settimana, `blessing` ogni tre giorni, `layhands` al giorno, `disguise`/`pray` al giorno: il controllo e' nel comando (messaggio `skill:<id>.errors.once`), non nel decoratore `cooldown`.
- I messaggi delle skill psioniche e di classe sono chiavi `skill:<id>.<chiave>` nel YAML della skill (it + en).
- `order`: solo seguaci affascinati obbediscono; esegue via `registry.execute_command`.
- Shortcut dichiarati nei docstring dei moduli (limiti noti): niente memoria odio/paura dei mob (`class_skills`, `field_skills`), niente piani astrali (`extras/psionic/commands.py`), pergamene che insegnano assenti e bastone senza scelta del bersaglio per magia (`magic_items`).

## Punti di estensione
`@command` nelle estensioni, `action:` e `messages:` nei YAML delle skill (`definitions/skills/`), `definitions/commands/fight.yaml` e `skills.yaml` per alias/livelli, classe `abilities` per gli accessi (`character/classes/abilities.py`).

## Persistenza
Nessuna diretta: percentuali delle abilita', libro incantesimi e cooldown sono sul personaggio (`character/`).

## Test
`test_combat.py`, `test_class_skills.py`, `test_psi.py`, `test_psi_skills.py`, `test_ranged.py`, `test_memorize.py`, `test_track.py`, `test_skills.py`, `test_passive_skills.py`, `test_skill_actions.py`, `test_object_spells.py`, `test_explore_skills.py`, `test_hatred_tan.py`.

## Collegamenti
[command-core](/modules/command-core.md), [fight](/modules/fight.md), [skill](/modules/skill.md), [character](/modules/character.md), [mercenaries](/features/mercenaries.md), [joust](/features/joust.md).

[^src]: fight.py, fight_skills.py, class_skills.py, thief_skills.py, field_skills.py, explore_skills.py, skills.py, memorize.py, magic_items.py, ranged.py, order.py, shapes.py, consider.py, track.py, declared.py, definitions/commands/fight.yaml.
