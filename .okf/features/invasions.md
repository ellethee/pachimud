---
type: Feature
title: Invasioni di zona (estensione opzionale)
description: Calendario giornaliero, invasori, scalpi, assedio, mastro fabbro (premi, riparazioni, Occhio)
tags: [invasioni,estensione]
status: stable
generated:
  by: claude-code/sonnet-5.5
  at: "2026-12-14T18:00:00Z"
sources:
  - id: src
    resource: /docs/invasioni.md
---

# Invasioni di zona

Estensione `pachimud.extras.invasion` (da abilitare in `extensions`). Calendario del giorno (da 1 a `per_day` invasioni), invasori da `invasion*.yaml`, scalpi in frazioni divise nel gruppo.[^src]

- **Assedio**: `siege_rooms` e `siege_threshold`; gli invasori restano nella zona (`STAY_ZONE`) e marciano sulle stanze d'assedio (`service.march`); se bastano insieme l'invasione è persa.
- **Mastro fabbro** (`spec: fabbro`, `smith.py`): `invasioni lista|compro` (premi in scalpi), `ripara` (armature: CA al massimo meno `decay_percent` a riparazione; armi: `state["wear"]`), `occhio` (effetto `SMITH_EYE`: gli oggetti riforgiati si riconoscono a vista).
- Lo scalpo è un contatore, non un oggetto.

[^src]: docs/invasioni.md
