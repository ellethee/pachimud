---
type: Architecture
title: Contenuti a strati e estensioni
description: Definizioni YAML a strati sovrascrivibili, estensioni Python, tabelle dati
tags: [contenuti,estensioni]
status: stable
generated:
  by: claude-code/sonnet-5.5
  at: "2026-12-14T12:30:00Z"
sources:
  - id: src
    resource: /docs/contenuti.md
---

# Contenuti a strati

Classi, razze, abilità, zone, tabelle e locali sono dati in `src/pachimud/definitions/`, estendibili o sovrascrivibili da `definition_path`, `extra_definition_paths` e da estensioni Python (`extensions`, entry point `pachimud.extensions`).[^src]

- Comandi semplici, alias e livelli: `definitions/commands/*.yaml` (il YAML vince sul decorator).
- Abilità e incantesimi: `packs/classic/definitions/skills/` (pacchetto di contenuti `pachimud.packs.classic`, il nucleo non ne ha), messaggi per lingua nello stesso file. Vedi [/modules/packs-classic.md](/modules/packs-classic.md).
- Tabelle (flag, obiettivi, spec, equipaggiamento, attacchi, nomi): `definitions/tables/`, controllate da `content/tablecheck.py`.
- Strumenti: `pachimud validate [--strict]`, `pachimud new world|zone|race|class|skill|object|mob|room|shop`, `pachimud json-schema`, `pachimud locale check`.

Le funzionalità opzionali vivono come estensioni (es. [mercenari](/features/mercenaries.md)).

[^src]: docs/contenuti.md, docs/estendere.md
