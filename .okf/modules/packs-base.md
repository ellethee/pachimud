---
type: Module
title: Pacchetto di contenuti base
description: "Il minimo da giocare: 4 razze, 4 classi, 50 skill e magie essenziali, bash e kick; src/pachimud/packs/base/. Il pacchetto classic lo comprende."
tags: [pacchetti, contenuti, skill, classi, razze]
status: stable
generated:
  by: claude-code/sonnet-5.5
  at: "2026-12-24T12:00:00Z"
sources:
  - id: src
    resource: /src/pachimud/packs/base
---

# Pacchetto di contenuti base

**Scopo.** `pachimud.packs.base` e' il sottoinsieme piccolo di [classic](packs-classic.md): chi non vuole 10 classi e 16 razze mette
`extensions: [pachimud.packs.base]`. `definitions_path` e basta, nessun `register()`.[^src] `pachimud.packs.classic` ha
`definitions_path = [base.definitions_path, <propria>]`, quindi lo carica da se' e `extensions.definitions_paths` non ripete uno strato gia' trovato
(si possono elencare tutti e due, in qualunque ordine).

| Cartella (`definitions/`) | Cosa porta |
|---|---|
| `races/` | `human` (overlay sul seme del nucleo), `elf`, `dwarf`, `halfling`: `class_max_level` e `class_choices` solo con le classi di base |
| `classes/` | `cleric`, `mage`, `thief` (`warrior` e' il seme del nucleo) |
| `skills/` | 50 skill e magie: guerriero (`bash`, `kick`, `disarm`, `rescue`), ladro (`backstab`, `pick_lock`, `steal`, `hide`, `sneak`, `climb`, `remove_trap`), mago (`magic_missile`, `fireball`, `teleport`...), chierico (`bless`, `cure_*`, `heal`, `word_of_recall`...), `swim` e le lingue delle 4 razze; `levels:` solo con le classi di base |
| `commands/fight.yaml`, `commands/aliases.it.yaml` | i comandi `bash` e `kick` e i verbi `carico`, `calcio` |
| `tables/equipment.yaml`, `tables/balance.yaml` | `skill_apply` (senza `TRACK`), `anti_classes`; `blessing_steps` ridotto e le 4 lingue |

**Cosa classic aggiunge sopra.** I livelli delle altre classi non stanno nei file di base: le classi di classic li portano da sole (`races:`, `race_choices:`,
`skills:` in `classes/<id>.yaml`, applicati da `character/classes/overlay.py`). Un file di classic con lo stesso id **sostituisce** quello di base, quindi
dove serve estende: `skills/kick.yaml` di classic ha `extends: kick` e riscrive le liste `success`/`failure` con il calcio piu' forte di monaci e barbari
(le liste si sostituiscono, `deep_merge`). `tables/balance.yaml` di classic ha `+languages` e la lista completa `blessing_steps`; `tables/equipment.yaml` ha il solo `TRACK`.

**Provato.** `tests/test_packs_base.py`: la base da sola valida senza errori ne' avvisi e ha 4 razze e 4 classi; con classic il contenuto e' lo stesso di prima
della divisione (uno scatto delle classi, razze e skill a strati, prima e dopo, senza differenze).

[^src]: letti `packs/base/__init__.py`, `packs/classic/__init__.py`, `extensions.py::definitions_paths`, `character/classes/overlay.py`.
