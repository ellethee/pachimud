---
type: Module
title: Classi e razze del personaggio
description: "BaseClass/BaseRace, manager a strati, capacita' di classe e overlay in character/classes e character/race"
tags: [character, classes, races, yaml]
status: stable
generated:
  by: claude-code/sonnet-5.5
  at: "2026-12-15T12:00:00Z"
sources:
  - id: src
    resource: /src/pachimud/character/classes/
---
# Classi e razze

**Scopo.** Le classi (`definitions/classes/*.yaml`: barbarian, cleric, druid, mage, monk, paladin, ranger, sorcerer, thief, warrior) e le razze
(`definitions/races/*.yaml`) sono dati YAML caricati a strati. I comandi controllano **capacita'** (`abilities:`) e non gli id di classe, cosi' una classe di un pacchetto
si comporta come quelle di serie. Estendere: `docs/contenuti.md`, `docs/estendere.md`; pagina razze `docs/razze.html`.

## File chiave

| file | ruolo | simboli |
|---|---|---|
| `character/classes/schema/loader_class.py` | schema Pydantic del YAML di classe | `LoaderClass`, `HpGain`, `StartHp`, `ClassMana`, `LevelLoss`, `ClassAttacks`, `ClassFaith`, `ClassTitle` |
| `character/classes/base_class.py` | dataclass della classe | `BaseClass` (`exp_per_level`, `titles`, `thac0`, `saving_throws`, `abilities`, `magic_order`, `cast_order`, `variant`, `start_alignment`, `affects`...) , `from_loader`, `exp_to_next_level` (negative past the threshold) |
| `character/classes/manager.py` | `ClassManager.load_classes` -> `srv.class_manager.classes` | una classe `disabled` rimuove quella gia' definita |
| `character/classes/abilities.py` | elenco e helper delle capacita' | `ABILITIES`, `has_ability`, `ability_level`, `only_ability`, `levels_with`, `best_magic_class`, `cast_rank`, `MEMORIZE_REFUSALS`, `OUTDOOR_SKILLS` |
| `character/classes/overlay.py` | fette che una classe porta a razze e skill | `load_class_overlays`, `apply_race_overlay`, `apply_skill_overlay` |
| `character/race/schema/loader_race.py` | schema YAML di razza | `LoaderRace`, `RaceBody`, `BodyRange`, `class_limit` |
| `character/race/base_race.py` | dataclass della razza | `BaseRace` (flag `affected_by`/`immunity`/`resistance`/`vulnerability`, `class_max_level`, `class_choices`, `class_skills`, `size`, `default_language`, `body`, `stat_modifiers`) |
| `character/race/manager.py` | `RaceManager.load_races` -> `srv.race_manager.races` | applica gli overlay delle classi prima di validare; una razza `disabled` toglie quella gia' definita; `fallback_id()` = `balance.character.fallback_race`; `start_room` ricade su `cfg.start_room` |
| `character/race/enums.py` | flag e taglie | `AffectedByFlags`, `ResistanceFlags`, `MobileFlags`, `FormFlags`, `PartFlags`, `SizeType` |
| `character/race/kinds.py` | nomi delle categorie di creature e `is_kind`; quali categorie ha una razza (e `rideable`, `dragon`, `aquatic`...) lo dice il suo YAML | |
| `character/schema/stats.py` | `Stats` (sei punteggi) usato da razze e `Character.current_stats` | |

## Flussi e invarianti
- **Strati**: `config.layers.load_layered(roots, "classes"|"races", chiave)` legge ogni cartella di `cfg.definition_roots`; l'ultima per id sostituisce/estende.
  `ClassManager`/`RaceManager` estendono `server/base_manager.py::BaseManager`.
- **Overlay**: una classe puo' dichiarare `races: {race_id|"*": livello_max}`, `race_choices` (combinazioni di classi ammesse) e `skills: {skill_id: livello}`; `apply_*_overlay`
  li iniettano nei dati grezzi di razza e skill *senza mai sostituire* cio' che il file della razza/skill dice gia' per quella classe. Una razza senza `class_max_level` (nessun limite) o senza `class_choices` non si tocca.
- **Limite livello**: `BaseRace.class_limit(class_id)` = voce della classe, poi `"*"`, poi 0 (non ammessa); senza tabella `balance.levels.low_immortal` (51).
- **Capacita' sconosciute**: `uv run pachimud validate` segnala `ability-unknown` per ogni voce di `abilities:` fuori da `ABILITIES`.
- `Creature.ensure_body` collega `race`, `player_class` e `class_defs`; `is_affected` considera `BaseClass.affects` (con `affects_min_alignment`) e `BaseRace.affected_by`.
- Creazione personaggio (`character/creation.py`): `class_allowed`, `class_options`, `assign_stats` (priorita' da `attrs_priority`), `start_hit_points`, `mana_limit`, `move_limit`, `starting_skills`, `class_title`.
- Salvezza: `saving_throws[tipo]` per classe (tipi `para`, `rod`, `petri`, `breath`, `spell`); ordine di scelta da `magic_order`.

## Punti di estensione
Aggiungere `classes/<id>.yaml` o `races/<id>.yaml` in `definition_path`/`extra_definition_paths` o in un pacchetto/estensione; `disabled: true` per togliere una classe.
`tests/class_rule_snapshot.py` fissa le regole di classe (test `test_class_rule_equivalence.py`).

## Test
`tests/test_creation.py`, `test_leveling.py`, `test_content.py`, `test_layers.py`, `test_class_rule_equivalence.py`, `test_example_pack.py`, `test_class_skills.py`, `test_table_equivalence.py`.

## Collegamenti
[/modules/character.md](/modules/character.md), [/modules/skill.md](/modules/skill.md), [/modules/config.md](/modules/config.md), [/modules/content.md](/modules/content.md).

[^src]: character/classes/{base_class,manager,abilities,overlay}.py, character/classes/schema/loader_class.py, character/race/{base_race,manager,kinds}.py, character/race/schema/loader_race.py, character/schema/stats.py, character/creation.py.
