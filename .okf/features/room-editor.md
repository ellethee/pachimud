---
type: Feature
title: Editor delle stanze in gioco
description: redit scrive nei rooms*.yaml della zona e ricarica; ingressowild per le coordinate wild
tags: [editor,stanze,wild]
status: stable
generated:
  by: claude-code/sonnet-5.5
  at: "2026-12-14T19:00:00Z"
sources:
  - id: src
    resource: /docs/editor-stanze.md
---

# Editor delle stanze in gioco

Nucleo: `command/redit.py` e `zone/editor.py`. Il YAML della zona resta la fonte di verità: ogni modifica è controllata con `RoomProto`, scritta con ruamel (commenti conservati, `.bak`) e seguita da `reload_zone`.[^src]

- Sottocomandi: `nome`, `desc`, `desc+`, `settore`, `flag`, `uscita`, `scava`, `extra`, `crea`; livello 53 da `definitions/commands/admin.yaml`.
- Wild: `wildlink` (estensione wild) imposta l'ingresso di una cella nel `wild*.yaml`.
- Non copre mob, oggetti e reset.

[^src]: docs/editor-stanze.md
