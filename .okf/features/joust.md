---
type: Feature
title: Giostre di clan
description: "Estensione joust: arene in joust*.yaml, squadre N contro N di due clan, eliminazione senza perdite, gloria e diario"
tags: [joust,clan,estensione]
status: stable
generated:
  by: claude-code/sonnet-5.5
  at: "2026-12-14T23:30:00Z"
sources:
  - id: src
    resource: /docs/giostre.md
---

# Giostre di clan

Estensione `pachimud.extras.joust` (richiede `pachimud.extras.clan`): `schema.py` descrive le arene (`joust*.yaml`, `zone_file`), `service.py` ha le regole (sfida, squadre, punti, fine), `commands.py` il comando `joust` (`clgiostra`), `setup.py` gli agganci.[^src]

- Senza tabelle: le giostre sono in memoria; lo storico sono note di diario dei due clan e la gloria passa da `clan.service`.
- Usa `pvp_allowed`, `quit_blocker`, `command_interceptor` e il nuovo aggancio del nucleo `death_save` (in `hooks.py`, chiamato da `fight/nodeath.py::saved_by_room`): la morte in giostra e' un'eliminazione.
- Il contatore `joust_points` del profilo alimenta l'obiettivo `signore_delle_giostre` (200 punti).

[^src]: docs/giostre.md
