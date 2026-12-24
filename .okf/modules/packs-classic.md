---
type: Module
title: Pacchetto di contenuti classic
description: "Le altre classi e razze, 184 skill e magie, social e zone di prototipi (sopra il pacchetto base), fuori dal nucleo; src/pachimud/packs/classic/."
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
Comprende il [pacchetto base](packs-base.md) (4 razze, 4 classi, 50 skill essenziali): `definitions_path = [base.definitions_path, <propria>]`. Sotto, solo cio' che e' in piu'.
Il nucleo non lo importa (`tests/test_core_extras_boundary.py`).

| Cartella (`definitions/`) | Cosa porta |
|---|---|
| `skills/` | le altre 184 skill e magie (di 234 in tutto, 50 sono in base) con i testi per lingua; `kick.yaml` e' un `extends: kick` con il calcio di monaci e barbari |
| `classes/` | 6 classi (druid, monk, barbarian, sorcerer, paladin, ranger), con `races:`, `race_choices:` e `skills:` per le razze e le skill di base; `warrior` e' il seme del nucleo, `mage`/`cleric`/`thief` stanno in base |
| `zones/summons/`, `zones/survival/` | le zone di soli prototipi (mob evocati, oggetti di `find food/water`, `carve`) |
| `commands/fight.yaml`, `commands/aliases.it.yaml` | i comandi `type: skill` `berserk`, `springleap` (`bash` e `kick` sono in base) e gli alias dei social |
| `races/<id>.yaml` | 12 razze giocabili (`mob_only: false`) con le `class_skills` (`human`, `elf`, `dwarf`, `halfling` sono in base) |
| `tables/socials.yaml`, `socials.en.yaml` | i 112 social; `commands/aliases.it.yaml` ne ha i verbi italiani |
| `tables/equipment.yaml` | `skill_apply: {TRACK: hunt}` (le altre voci e `anti_classes` sono in base) |
| `tables/polymorph.yaml` | le forme di `polymorph self` (nel nucleo la lista e' vuota) |
| `tables/balance.yaml` | `blessing_steps` completo (sostituisce quello di base) e `+languages` |

**Nel nucleo restano**: le 29 razze dei mostri (`mob_only: true`) e il seme minimo `warrior` + `human` (solo guerrieri), con cui il server parte da solo su un mondo di `pachimud new world`, senza skill ne' social. Prossimi passi: gli handler Python delle magie e le costanti di gioco.

**Per i test** `tests/` aggiunge il pacchetto alle radici (`CLASSIC_DEFINITIONS`, `tests/conftest.py::_packaged_tables`, `skill_action_snapshot.py`);
gli snapshot `core` non hanno piu' i quattro comandi di skill. Una lista di radici si scrive `[PACKAGED, *CLASSIC_DEFINITIONS]` (`definitions_path` di classic e' una lista) e i file singoli si trovano con `tests/packfiles.py::pack_file`.

[^src]: letti `packs/classic/__init__.py`, le sue `definitions/`, `config/schema/pachimud.py::definition_roots`, `extensions.py::definitions_paths`.
