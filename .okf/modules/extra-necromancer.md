---
type: Module
title: Estensione necromancer (anime e magie)
description: "Classe Necromante, anime immagazzinate, magie di necromanzia in YAML+Python; src/pachimud/extras/necromancer/."
tags: [extra, necromancer, magie, classi]
status: stable
generated:
  by: claude-code/sonnet-5.5
  at: "2026-12-15T12:00:00Z"
sources:
  - id: src
    resource: /src/pachimud/extras/necromancer
---
# Estensione necromancer (anime e magie)

**Scopo.** Aggiunge la classe Necromante (indice 11, abbreviazione `Ne`) e le sue anime: si prelevano dai cadaveri, non si rigenerano col riposo e si spendono in magie di necromanzia. Si attiva con `extensions: [pachimud.extras.necromancer]`; spenta classe, magie e prompt `%z` non esistono. Il nucleo non nomina la classe: razze e livelli delle magie di serie vengono da "fette" nel file di classe (`character/classes/overlay.py`).

## File chiave (`src/pachimud/extras/necromancer/`)
| file | ruolo | simboli |
|---|---|---|
| `__init__.py` | `register()` e `definitions_path` (cartella `definitions/`) | |
| `souls.py` | logica anime | `CLASS_ID`, `BASE_MAX=5`, `souls_max` (`5 + livello // 2`, 0 senza classe), `souls_of`, `gain_souls`, `spend_souls`, `vitals` |
| `spells.py` | handler magie | `@object_handler`: `extract_soul`, `inviolate_rest`; `@spell_handler`: `extract_soul_major`, `absorb_souls`, `absorb_souls_major`, `black_feast`; helper `has_soul`, `_take_soul`, `_absorb`; costanti `MAJOR_EXTRACT_CORPSES=4`, `ABSORB_COST=2`, `ABSORB_MAJOR_COST=8`, `REST_MIN_SOULS=6` |
| `setup.py` | agganci | `prompt_token("z")(souls_of)`, `prompt_token("Z")(souls_max)`, `vitals_field(vitals)` (campi `an`/`an_max` di `Char.Vitals`) |
| `models.py` | persistenza | `NecromancerState` |
| `definitions/classes/necromancer.yaml` | classe | tiri, titoli, `abilities: [memorize]`, `races`/`race_choices` (dark_dwarf, drow, half_elf, human), `skills:` livelli delle magie di serie |
| `definitions/skills/*.yaml` | magie | vedi tabella |
| `definitions/locales/{it,en}/necromancer.yaml` | nome classe/descrizione | |

## Magie (`definitions/skills/`, `levels.necromancer`)
| skill_id | liv | tipo / handler |
|---|---|---|
| `cold_missile` | 1 | danno YAML, `element: cold`, `dice(level//2+1,4)+level//2+1` |
| `bone_shield` | 4 | effetto `affect` BONE_SHIELD, `ac: -20`, 24 tick |
| `appraise_undead` | 9 | handler `appraise` (nucleo) |
| `extract_soul` | 11 | `object_handler` (cadavere a terra, +1 anima) |
| `absorb_souls` | 13 | `spell_handler`, costa 2 anime, cura `5d6 + anime/2` |
| `appraise_infernals` | 16 | handler `appraise` |
| `foul_cloud` | 24 | danno YAML ad area, `element: poison`, `save: spell`, `dice(level,6)` |
| `extract_soul_major` | 30 | fino a 4 cadaveri della stanza |
| `absorb_souls_major` | 31 | costa 8 anime, cura `3*5d6 + anime/2` |
| `black_feast` | 36 | 1 anima per ospite (gruppo non morto/infernale): ripristina movimento, fame e sete |
| `inviolate_rest` | 45 | `object_handler`: min 6 anime (le spende tutte), `+anime//3` a `state["decay"]` del cadavere PC |
Testi per lingua in `messages:` di ogni file (`skill:<id>.<chiave>`). Le magie di serie assegnate dalla classe: `animate_dead`, `colour_spray`, `curse`, `detect_evil`, `detect_invisible`, `dispel_magic`, `energy_drain`, `faerie_fire`, `fear`, `fly` (altre eventuali nel file).

## Flussi e invarianti
- `has_soul(corpse)`: cadavere, senza `state["soul_taken"]`, razza non in `KINDS["undead"|"demon"]` (`character.race.kinds`); `_take_soul` imposta `soul_taken`.
- Il valore `souls` dei cadaveri resta nel nucleo; le anime del personaggio sono solo in `ext["necromancer"].souls`. I mob hanno 0 anime (`ext_of` restituisce `None`).
- Prompt: `%z` anime, `%Z` massimo.

## Persistenza
Tabella `ext_necromancer` (`NecromancerState.souls`, int default 0).

## Test
`tests/test_extra_necromancer.py` (max/gain/spend, extract, absorb, inviolate rest, prompt/GMCP/migrazione, spenta), `tests/test_necromancer.py` (classe, equivalenza razze, fette, validate).

## Collegamenti
`/modules/skill.md`, `/modules/character.md`, `/features/gmcp-italian.md`; `docs/abilita-yaml.md`, `docs/estensioni-opzionali.md`.

[^src]: letti `extras/necromancer/{__init__,souls,spells,setup,models}.py`, `definitions/classes/necromancer.yaml`, intestazioni dei `skills/*.yaml`.
