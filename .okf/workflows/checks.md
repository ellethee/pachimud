---
type: Runbook
title: Verifiche prima di un commit
description: Comandi di test, tipi, validazione, locali, documentazione
tags: [test,qualità]
status: stable
generated:
  by: claude-code/sonnet-5.5
  at: "2026-12-14T12:30:00Z"
sources:
  - id: src
    resource: /CLAUDE.md
---

# Verifiche

| Controllo | Comando |
|---|---|
| Test (~3 min) | `uv run pytest -q` |
| Tipi (0 errori) | `uv run pyright` |
| Contenuti | `uv run pachimud validate --strict` |
| Traduzioni | `uv run pachimud locale check --cfg-path pachimud.yaml.example` |
| Documentazione | `uv run --group docs mkdocs build --strict` |
| JSON Schema | `uv run pachimud json-schema` (i file vanno nel commit) |

Gestione server, backup e rilascio: `docs/gestione-server.md`, `docs/backup.md`, `docs/rilascio.md`.[^src]

[^src]: CLAUDE.md
