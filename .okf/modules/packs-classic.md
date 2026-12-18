---
type: Module
title: Pacchetto di contenuti classic
description: "Le 234 skill e magie di serie e i dati che le nominano, fuori dal nucleo; src/pachimud/packs/classic/."
tags: [pacchetti, contenuti, skill]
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
| `commands/fight.yaml`, `commands/aliases.it.yaml` | i comandi `type: skill` (`kick`, `bash`, `berserk`, `springleap`) e i verbi italiani `calcio`, `carico` |
| `races/<id>.yaml` | `extends: <id>` con le sole `class_skills` (competenze di partenza del ladro) di 15 razze |
| `tables/equipment.yaml` | `skill_apply` (`APPLY_BACKSTAB`... -> skill) |
| `tables/balance.yaml` | `blessing_steps` (le magie che dona `blessing`) |

**Nel nucleo restano** (prossimi passi): classi, razze, social, la zona `summons` e `tables/polymorph.yaml`, gli handler Python delle magie.

**Per i test** `tests/` aggiunge il pacchetto alle radici (`CLASSIC_DEFINITIONS`, `tests/conftest.py::_packaged_tables`, `skill_action_snapshot.py`);
gli snapshot `core` non hanno piu' i quattro comandi di skill.

[^src]: letti `packs/classic/__init__.py`, le sue `definitions/`, `config/schema/pachimud.py::definition_roots`, `extensions.py::definitions_paths`.
