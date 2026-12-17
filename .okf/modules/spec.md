---
type: Module
title: "Spec proc: procedure speciali di mob, oggetti, stanze"
description: "Registro, catalogo YAML e smistamento degli eventi delle spec_proc (spec:); src/pachimud/spec/"
tags: [spec, mob, registry]
status: stable
generated:
  by: claude-code/sonnet-5.5
  at: "2026-12-15T12:00:00Z"
sources:
  - id: src
    resource: /src/pachimud/spec/
---
# Spec proc: procedure speciali

**Scopo.** Un mob, un oggetto (dal prototipo) o una stanza ha il campo `spec: <nome_snake_case>`; il nome si lega a una funzione Python registrata
`func(owner, event, **ctx) -> bool` (ritorna `False` se l'evento non le interessa). Il catalogo dei nomi validi e' YAML (`definitions/tables/specs.yaml`).

## File chiave

| file | ruolo | simboli |
|---|---|---|
| `spec/registry.py` | 3 Registry (`mob`, `object`, `room`), smistamento | `mob_special`, `object_special`, `room_special`, `run`, `room_event`, `pulse`, `handler`, `names`, `spec_of`, `unregister` |
| `spec/catalog.py` | catalogo dalla tabella `specs` | `SpecEntry`, `SpecsFile`, `SpecInfo`, `catalog`, `status`, `suggest`, `satisfied`, `catalog_dict`, `BREATH_ALIASES`, `tables.register("specs", ...)` |
| `definitions/tables/specs.yaml` | spec di serie dei mob | `velenoso` e `guardia_cittadina` sono `triggers:`; `spec.catalog.mob_triggers` li aggiunge a `Mob.triggers` (`Trigger.from_spec`: i tipi `_FIRST_ONLY` contano a parte) |
| `command/mounts.py::stable_sales` | stalliere | nessuna spec: `list`/`buy` si accendono dal campo `stable:` del mob |
| `spec/__init__.py` | importa mobs/stalls (le registra) e riesporta l'API | |

## Eventi (`event`)
- `pulse`: giro dei mob (mob libero, `mob/behavior.py` chiama `spec.run("mob", mob, "pulse")`), delle stanze e degli oggetti (`spec.pulse(srv)`, richiamato da `mob/behavior.py`).
- `fight`: giro di un mob che combatte (`mob/behavior.py`).
- `enter`: qualcuno entra nella stanza (`who`); `trigger/engine.py` chiama `spec.room_event(room, "enter", who=...)`.
- `command`: un giocatore scrive un comando nella stanza (`name`, `args`, `who`); `command/trigger_command.py` chiama `room_event(..., "command")`; ritornare `True` annulla il comando.
- `room_event` smista a stanza, mob liberi, oggetti a terra e (per `command`) oggetti di `who`; salta `who` stesso. Un'eccezione della spec e' loggata e vale `False` (`run`): non ferma il giro.

## Stato di una spec (`status`)
- `implemented`: funzione registrata (anche da un'estensione) o `implemented: true` nel catalogo;
- `alias`: il comportamento esiste in un campo del prototipo (`requires: [campo | flag:X | type:X]`, basta uno; `breath: <soffio>` equivale a `breath: [..]` del mob se manca: `mob/mob.py` legge `BREATH_ALIASES`); `validate` -> `spec-field-missing`;
- `inert`: nome riservato senza effetto; `validate --strict` -> `spec-inert`. Nome ignoto -> `spec-unknown` (con `suggest`); descrizione mancante -> `spec-description-missing`; `spec-requires-unknown`.
Gli strati successivi aggiungono, ridefiniscono o tolgono (`-nome: ~`) le voci; l'ancora YAML `&maestro` condivide i requisiti dei maestri.

## Punti di estensione
`@mob_special` / `@object_special` / `@room_special` (riesportati da `pachimud.api`, che espone anche `unregister_special`); le estensioni in `extras/*/specs.py` (bounty, mercenary) registrano quelle che fanno qualcosa, le spec che marcano soltanto sono `implemented: true` nel loro `tables/specs.yaml`, e `extras/*/commands.py` usano `spec_of` per riconoscere i PNG; nome nuovo anche in `specs.yaml` di un livello di contenuti.
`config/json_schema.py` genera `specs.json` (lista di scelta dell'editor) da `catalog_dict`.

## Test
`tests/test_spec.py`, `tests/test_spec_impl.py`, `tests/test_table_equivalence.py`.

## Collegamenti
[/modules/fight.md](/modules/fight.md) (soffi: alias `breath`), [/modules/skill.md](/modules/skill.md), [/features/mercenaries.md](/features/mercenaries.md), [/features/favor.md](/features/favor.md), [/features/invasions.md](/features/invasions.md), [/features/mounts.md](/features/mounts.md); `docs/contenuti.md` (Procedure speciali), `docs/estendere.md`, `docs/segnaposto-inerti.md`.

[^src]: letti `spec/{__init__,registry,catalog,mobs,stalls}.py`, `definitions/tables/specs.yaml` (testa), `content/validate.py` (sezione spec), grep dei chiamanti.
