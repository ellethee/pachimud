---
type: Feature
title: GMCP del client grafico italiano
description: "Pacchetti con nomi italiani inviati solo al client che li chiede: stato, stanza, negozio, look, eventi dei trigger, configurazione e clan"
tags: [gmcp,client,estensione]
status: stable
generated:
  by: claude-code/sonnet-5.5
  at: "2026-12-15T12:00:00Z"
sources:
  - id: src
    resource: /docs/gmcp.md
---

# GMCP del client grafico italiano

Il client si riconosce da `Core.Supports.*` con un pacchetto solo suo o da un `*.Get` (`Player.gmcp_italian`); `server/gmcp/italian.py` costruisce i payload e `Ticker.gmcp` (ogni secondo, a scaglioni) manda solo cio' che cambia (`Player.send_changed`).[^src]

- Stato: `Char.Vitals/Status/Base/Stats/Inv/Eq/Groups/Dpm/Sri/Affects`, `World.Time/Weather`, `Room.Info`, `Wild.Info`, `Invasion.Info`.
- Stanza e negozio: `Room.Chars` e `Room.Objs` (prima del testo, in `Player.show_room`), `Shop.Objs` (in `shopping_list`); `Char.Look` (`look_at`) e `MP.Event` (`engine.fire`, trigger `speech`, `listen`, `tell`) sono eventi, non stati.
- `Config.Layout`: il client la manda con `Config.Layout.Set`, il server la salva nella colonna `layout` del personaggio.
- `Clan.War` e `Clan.Joust` sono registrati dalle estensioni `clanwar` e `joust` con `@gmcp_package` (il nucleo non le importa).
- `Char.Eq`: `usura`/`danneggiamento` dalla perdita dell'oggetto (`state["wear"]`, CA scesa), `runato`/`riforgiato`/`trattato` dai flag; `Char.Inv.posizione` e' lo slot dove si indossa.

[^src]: docs/gmcp.md
