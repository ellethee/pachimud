---
type: Module
title: Estensione gather (materie prime)
description: "Raccolta di materie prime con giacimenti da gather*.yaml, comando gather/raccogli; src/pachimud/extras/gather/."
tags: [extra, gather]
status: stable
generated:
  by: claude-code/sonnet-5.5
  at: "2026-12-15T18:00:00Z"
sources:
  - id: src
    resource: /src/pachimud/extras/gather
---
# Estensione gather

Comando `gather` (alias `raccogli`, `waits=True`) che fa trovare una materia prima in una stanza o in un terreno con un giacimento. Doc: `docs/raccolta.md`.[^src]

| file | ruolo |
|---|---|
| `schema.py` | `gather*.yaml` di zona: giacimenti per `rooms` e/o `sectors`, con materie (peso), `chance`, `stock`, `respawn`, `wait`, `move` |
| `check.py` | controlli di `validate`: id duplicati, stanze e prototipi inesistenti (`deposit-duplicate`, `deposit-room-missing`, `deposit-object-missing`) |
| `service.py` | regole: scelta del giacimento (il primo del catalogo), scorta, rinascita calcolata al tentativo (`time.monotonic`) |
| `commands.py`, `setup.py` | comando; `zone_file("gather", ...)` e `zone_loader` |

- Scorte in memoria (un riavvio le riempie). Un tentativo a vuoto costa movimento e attesa ma non scorta.
- Obiettivo `mastro_ricercatore`: contatore `raw_gathered`, target 200.
- L'esempio (zone `raccolta` e `raccolta-materie`) sta in `examples/gather/zones/`, non nell'estensione, per non aggiungere zone al mondo.
- Test: `tests/test_extra_gather.py`.

[^src]: letti `extras/gather/*`, `docs/raccolta.md`.
