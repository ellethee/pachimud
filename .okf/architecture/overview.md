---
type: Architecture
title: Panoramica di PachiMud
description: "Server MUD Python in stile Diku - config, server, personaggi, registri, comandi, mondo, i18n"
tags: [architettura]
status: stable
generated:
  by: claude-code/sonnet-5.5
  at: "2026-12-14T12:30:00Z"
sources:
  - id: src
    resource: /CLAUDE.md
---

# Panoramica

PachiMud è un server MUD in Python nella tradizione DikuMUD. Il comportamento di riferimento è quello del codice e dei suoi test.[^src]

| Area | Dove | Note |
|---|---|---|
| Config | `config/schema/pachimud.py` | `PachimudConfig` (Pydantic), caricato da `pachimud.yaml` |
| Server | `server/pachimud_server.py`, `server/tick.py` | telnetlib3, un `Player` per connessione, `Ticker` con gli impulsi |
| Personaggi | `character/creature.py` | base comune di `Character` e `Mob` |
| Registri | `common/registry.py` | ogni punto di estensione è un `Registry` ([contenuti](/architecture/content-layers.md)) |
| Comandi | `command/` | un modulo per area, decorator `@command` |
| Mondo | `zone/`, `object/`, `mob/`, `weather/`, `shop/` | contenuto YAML, stato nel DB |
| i18n | `i18n/`, `definitions/locales/<lang>/` | `it` ed `en`; testi mai nel codice |

# Persistenza

Database PostgreSQL (asyncpg) o SQLite, migrazioni alembic. Il contenuto del mondo è YAML (seed), lo stato dei giocatori è nel DB.

[^src]: CLAUDE.md del repository.
