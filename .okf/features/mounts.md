---
type: Feature
title: Cavalcature personali e stalle
description: Stalliere, finimenti, assicurazione, affitto, cibo, rune, combattimento a cavallo
tags: [cavalcature]
status: stable
generated:
  by: claude-code/sonnet-5.5
  at: "2026-12-14T12:30:00Z"
sources:
  - id: src
    resource: /docs/cavalcature.md
---

# Cavalcature

Codice in `mount/` (schema, `personal.py`) e `command/mounts.py`; prezzi e percentuali li scrive chi costruisce in YAML.[^src]

- Lo stalliere (mob con `stable:`) vende, assicura, affitta, dà il nome e il colore.
- Finimenti, cibo (`MOUNT_FOOD`, ore di effetto) e rune (`runemount`) danno bonus.
- Alla morte l'assicurazione rimborsa una percentuale; sotto il 25% di PF la cavalcatura fugge.
- Combattere a cavallo usa la skill `mounted_combat`.

[^src]: docs/cavalcature.md
