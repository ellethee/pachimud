---
type: Feature
title: Mercenari (estensione opzionale)
description: Assoldo, agenzia a rotazione con mercenari generati, comando mercenari
tags: [mercenari,estensione]
status: stable
generated:
  by: claude-code/sonnet-5.5
  at: "2026-12-14T16:00:00Z"
sources:
  - id: src
    resource: /docs/mercenari.md
---

# Mercenari

Estensione `pachimud.extras.mercenary`, da abilitare in `extensions`. Spenta, il campo `mercenary:` è una chiave sconosciuta (avviso di `validate`) e `hire`/`dismiss` non esistono. Lo stato dell'assoldo è in `Mob.ext`.[^src]

- `mercenari` (`mercenaries`): i propri mercenari (ore rimaste, costo) e, all'agenzia, i disponibili.
- Agenzia a rotazione: campo `agency:` dell'agente (`pool`, `slots`, `rotate_hours`, `cost_per_level`, `level_bonus`); a ogni rotazione i generati non assoldati sono sostituiti da mob nati dal `pool` con livello = media del giocatore più forte online + bonus e costo = livello × tariffa (`service.rotate`, evento `hour`). Senza giocatori online non ruota.

[^src]: docs/mercenari.md
