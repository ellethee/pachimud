---
type: Module
title: Estensione dragonlore (consapevolezza del drago)
description: "Consapevolezza del drago: studio presso un saggio, resistenza ai soffi; src/pachimud/extras/dragonlore/."
tags: [extra, dragonlore]
status: stable
generated:
  by: claude-code/sonnet-5.5
  at: "2026-12-15T18:00:00Z"
sources:
  - id: src
    resource: /src/pachimud/extras/dragonlore
---
# Estensione dragonlore

Comando `dragonlore` (alias `consapevolezza`): senza argomenti mostra lo stato, `study` acquisisce la consapevolezza presso un mob con la spec `saggio_dei_draghi`. Servono almeno 1 mob `race_id == "dragon"` ucciso (evento `kill`) e 5000 monete, una volta sola. Doc: `docs/dragonlore.md`.[^src]

- Effetto: i soffi fissi (fuoco, gelo, acido, gas, fulmine) fanno il 40% di danno in meno, tramite il nuovo punto di estensione `breath_resistance` (`fight/breath.py`, esportato da `pachimud.api`); `geyser` escluso.
- Persistenza: tabella `ext_dragonlore` (`slain`, `aware`).
- Obiettivo `alito_pesante`: `objectives.once` con contatore `dragon_awareness`, alla prima acquisizione.
- Costanti (costo, riduzione, draghi richiesti) in `service.py`, non da YAML; l'avviso dei soffi in arrivo e' la regola `warn` su `breath_warning` (`fight/breath.py`); saggio di esempio in `examples/eventi/`.
- Test: `tests/test_dragon_awareness.py`. Vedi `/modules/fight.md`.

[^src]: letti `extras/dragonlore/*`, `docs/dragonlore.md`.
