---
type: Feature
title: Guerre di clan
description: "Estensione clanwar: dichiarazione del Cerchio di Guerra, 48 ore di attesa, 24 ore di guerra a punti, modalita pk o safe da extension_settings"
tags: [clanwar,clan,estensione]
status: stable
generated:
  by: claude-code/sonnet-5.5
  at: "2026-12-14T23:59:00Z"
sources:
  - id: src
    resource: /docs/guerre-di-clan.md
---

# Guerre di clan

Estensione `pachimud.extras.clanwar` (richiede `pachimud.extras.clan`): `settings.py` valida `extension_settings.clanwar`, `models.py` ha la tabella `clan_war` (migrazione `e4b8c2d6f1a3`), `service.py` le regole (dichiarazione, risposta, inizio, punti, fine), `commands.py` il comando `clanwar` (`clguerra`), `setup.py` gli agganci.[^src]

- Le guerre vive stanno in memoria (`WARS`) e a ogni cambio si scrivono sul DB; all'avvio si ricaricano (evento `startup`): sopravvivono al riavvio.
- Modalita' `pk` (morte normale, PKILL solo tra i due clan, punto all'evento `death`) o `safe` (aggancio `death_save`: torna alla stanza iniziale a PF pieni).
- Nel nucleo: `Character.clan_military` (da `clan.service.sync_online`) e la sezione generica `extension_settings` di `PachimudConfig`.
- Il contatore `war_points` alimenta l'obiettivo `flagello_dei_clan` (100 punti); gloria e diario passano da `clan.service`.

[^src]: docs/guerre-di-clan.md
