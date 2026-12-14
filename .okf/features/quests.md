---
type: Feature
title: Quest, missioni e leggende
description: Quest di zona, missioni degli Adepti con mob generato, quest divine, tag
tags: [quest]
status: stable
generated:
  by: claude-code/sonnet-5.5
  at: "2026-12-14T12:30:00Z"
sources:
  - id: src
    resource: /docs/quest.md
---

# Quest

Dati in YAML; logica in `quest/` e `command/quests.py`.[^src]

- **Quest divine**: un immortale usa `quest assegna <giocatore> <testo>` (vale per il gruppo presente), `quest chiudi` assegna i premi.
- **Missioni per Adepti**: `generated` nel `mission_giver` crea un mob su misura (livello 41+, PF e livello crescono con il gruppo); sparisce a scadenza, rifiuto o completamento.
- **Tag**: `[OBIETTIVO]` sul mob bersaglio, `[LEGGENDA]` in `chi`.
- **Premi**: oggetto `personal`, `runes: N` (richiede l'estensione `runes`).
- Non esiste il premio «cambio nome»: il nome è chiave di oggetti personali, cavalcature, clan e posta.

[^src]: docs/quest.md
