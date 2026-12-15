---
type: Module
title: Estensione expedition (spedizioni di clan)
description: "Spedizioni di clan in zone dimensionali con scalpi, comando expedition/spedizione; src/pachimud/extras/expedition/."
tags: [extra, expedition, clan]
status: stable
generated:
  by: claude-code/sonnet-5.5
  at: "2026-12-15T18:00:00Z"
sources:
  - id: src
    resource: /src/pachimud/extras/expedition
---
# Estensione expedition

Il Cerchio di Comando (livello sociale 1 o 2) lancia una spedizione in una zona dimensionale; i membri si uniscono con `join` entro `gather` secondi; ogni mob ucciso da un partecipante nelle stanze della spedizione vale uno scalpo (per giocatore e per spedizione). Richiede `clan` (`clan_by_tag`, `add_glory`, `diary_add`). Doc: `docs/spedizioni-di-clan.md`.[^src]

| file | ruolo |
|---|---|
| `schema.py` | `expedition*.yaml` di zona: `id`, `name`, `room`, `rooms`, `goal`, `gather`, `duration`, `glory_win`, `glory_scalp` |
| `check.py` | `expedition-duplicate`, `expedition-room-missing` |
| `service.py` | stato in memoria, scalpi (evento `kill`), fine per obiettivo, tempo o `expedition end`; rientro dei partecipanti; `update` (evento `second`), `rescue` (evento `login`) |
| `commands.py`, `setup.py` | comando `expedition [<id> | join | end]` (alias `spedizione`) |

- Obiettivo `guardiano_dimensionale`: contatore `expeditions_ended`, target 5; sale quando chi chiude ha almeno `MIN_SCALPS` = 5 scalpi suoi.
- Limiti: solo in memoria, nessun divieto di fuga, nessuna morte sicura, `expedition.yaml` di esempio in `examples/eventi/`.
- Il catalogo (`service.catalog`) legge i `expedition*.yaml` di TUTTE le zone al primo uso: le zone si caricano solo quando qualcuno ne visita una stanza, e `expedition <id>` va lanciato da qualunque posto.
- Test: `tests/test_extra_expedition.py`, `tests/test_example_eventi.py` (catalogo senza visitare la zona).

[^src]: letti `extras/expedition/*`, `docs/spedizioni-di-clan.md`.
