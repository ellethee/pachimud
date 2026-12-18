---
type: Module
title: Pacchetto di contenuti classic
description: "Classi, razze giocabili, 234 skill e magie, zone di prototipi e i dati che le nominano, fuori dal nucleo; src/pachimud/packs/classic/."
tags: [pacchetti, contenuti, skill, classi, razze]
status: stable
generated:
  by: claude-code/sonnet-5.5
  at: "2026-12-18T16:00:00Z"
sources:
  - id: src
    resource: /src/pachimud/packs/classic
---

# Pacchetto di contenuti classic

**Scopo.** `pachimud.packs.classic` e' il primo passo per un nucleo vuoto: i contenuti di serie che il motore non richiede per avviarsi stanno in
un pacchetto che si accende come un'estensione (`extensions: [pachimud.packs.classic]`; `definitions_path` e basta, nessun `register()`).[^src]
Il nucleo non lo importa (`tests/test_core_extras_boundary.py`).

| Cartella (`definitions/`) | Cosa porta |
|---|---|
| `skills/` | 234 skill e magie (71 + 163) con i testi per lingua |
| `classes/` | 9 classi di serie (mage, cleric, thief, druid, monk, barbarian, sorcerer, paladin, ranger); `warrior` e' il seme del nucleo |
| `zones/summons/`, `zones/survival/` | le zone di soli prototipi (mob evocati, oggetti di `find food/water`, `carve`) |
| `commands/fight.yaml`, `commands/aliases.it.yaml` | i comandi `type: skill` (`kick`, `bash`, `berserk`, `springleap`) e i verbi italiani `calcio`, `carico` |
| `races/<id>.yaml` | 15 razze giocabili (`mob_only: false`) con le `class_skills`; `human` e' un overlay (`extends: human`: le altre classi, `class_choices`, competenze del ladro) sul seme del nucleo |
| `tables/socials.yaml`, `socials.en.yaml` | i 112 social; `commands/aliases.it.yaml` ne ha i verbi italiani |
| `tables/equipment.yaml` | `skill_apply` (`APPLY_BACKSTAB`... -> skill) e `anti_classes` (`ANTI_FIGHTER` -> warrior) |
| `tables/polymorph.yaml` | le forme di `polymorph self` (nel nucleo la lista e' vuota) |
| `tables/balance.yaml` | `blessing_steps` (le magie che dona `blessing`) |

**Nel nucleo restano**: le 29 razze dei mostri (`mob_only: true`) e il seme minimo `warrior` + `human` (solo guerrieri), con cui il server parte da solo su un mondo di `pachimud new world`, senza skill ne' social. Prossimi passi: gli handler Python delle magie e le costanti di gioco.

**Per i test** `tests/` aggiunge il pacchetto alle radici (`CLASSIC_DEFINITIONS`, `tests/conftest.py::_packaged_tables`, `skill_action_snapshot.py`);
gli snapshot `core` non hanno piu' i quattro comandi di skill.

[^src]: letti `packs/classic/__init__.py`, le sue `definitions/`, `config/schema/pachimud.py::definition_roots`, `extensions.py::definitions_paths`.
