---
type: Feature
title: Divinita' e favore divino
description: "Estensione favor: divinita' in deities*.yaml, favore per personaggio, altare, doni e condizioni dei trigger"
tags: [favor,trigger,estensione]
status: stable
generated:
  by: claude-code/sonnet-5.5
  at: "2026-12-14T23:00:00Z"
sources:
  - id: src
    resource: /docs/favori.md
---

# Divinita' e favore divino

Estensione `pachimud.extras.favor`: `schema.py` descrive le divinita' (`deities*.yaml`, `zone_file`), `service.py` ha le regole (favore -1000..1000, offerta `costo/100`, uccisioni, decadimento orario), `commands.py` i comandi `devote`, `tribute`, `invoke` all'altare (spec `altare`), `triggers.py` le condizioni `isfavorpc`/`isfavorprofile` e l'azione `mpfavor`.[^src]

- Stato per personaggio nella tabella `ext_favor` (`ch.ext["favor"]`: `deity`, `favor`, `offered_at`).
- `min_alignment`/`max_alignment` limitano la scelta (solo `devote`); `drift` sposta l'allineamento del giocatore a ogni uccisione che cambia il favore.
- Doni e maledizioni sono `apply_affect` a soglie di favore, applicati da `invoke`.
- `pray`, `offer` e `sacrifice` sono comandi di altri sistemi: per questo i nomi diversi.

[^src]: docs/favori.md
