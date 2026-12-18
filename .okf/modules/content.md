---
type: Module
title: Validazione e strumenti sui contenuti
description: "pachimud validate, ricarica a caldo (reload), scaffold (pachimud new), cataloghi di flag e lint di stile: src/pachimud/content/"
tags: [content, validate, yaml]
status: stable
generated:
  by: claude-code/sonnet-5.5
  at: "2026-12-15T12:00:00Z"
sources:
  - id: src
    resource: /src/pachimud/content/validate.py
---
# Validazione e strumenti sui contenuti

## Scopo
`src/pachimud/content/` e' la logica di `pachimud validate`, `pachimud new` e della ricarica a caldo dei contenuti YAML. Sta qui (non nella CLI) perche'
la riusano i test, `livectl` e l'editor. Non avvia il server e non tocca il DB: usa gli stessi loader/modelli Pydantic del gioco ma un file errato non ferma la lettura.
Non c'e' import/export di zone qui: l'import dei contenuti sta altrove (vedi `/architecture/` e `docs/contenuti.md`).

## File chiave
| file | ruolo | simboli |
|---|---|---|
| `report.py` | modulo foglia: il rapporto condiviso da `validate.py`, dai `*check.py` e dai controlli delle estensioni (nessun import locale per rompere cicli; esportato anche da `pachimud.api`) | `Issue`, `Index`, `Report`, `ERROR`/`WARNING`, `yaml_line` |
| `triggercheck.py` | controlli di trigger e programmi: azioni, condizioni, funzioni MUDProg, comandi `mp*` | `check_programs`, `check_all_triggers`, `check_actions`, `check_triggers` |
| `validate.py` (~540 righe) | orchestratore e controlli su locale, tabelle, razze, classi, skill, vnum richiesti, testi | `validate_content`, `_validate`, `roots_from_config`, `EFFECT_TYPES` |
| `worldcheck.py` | file di zona: `zone.yaml`, prototipi di stanze/mob/oggetti, reset, flag, `affects` degli oggetti, spec, valori, negozi; chiama gli altri `*check.py` sul mondo | `check_zones`, `in_prototype_zone`, `check_flags`, `check_specs`, `load_model`, `VirtualRooms` |
| `commandcheck.py` | `definitions/commands/*.yaml` (alias, `type:` dichiarati) | `check_commands` |
| `tablecheck.py` | cataloghi di `tables/` (flag, objectives, specs, equipment, attacks) | `check_tables`, `Where` |
| `zonecheck.py` | uscite, porte, raggiungibilita', mob/oggetti mai caricati, limiti reset | `check_exits`, `check_reachability`, `check_loaded`, `check_reset_limits` |
| `questcheck.py`, `transportcheck.py`, `stablecheck.py` | quest di zona, trasporti, stalle | `check_quests`, `check_transports`, `check_stables` |
| `keycheck.py` | chiavi YAML sconosciute (`unknown-key`) con suggerimento | `unknown_keys` (considera `MOB_FIELDS`/`OBJECT_FIELDS` delle estensioni) |
| `style.py`, `options.py` | lint `style-*` e sezione `validate:` di `pachimud.yaml` | `check_style`, `StyleOptions`, `ValidateOptions` (`ignore`, `known_keys`, `style`), `TIME_WORDS` |
| `flags.py` | catalogo flag di stanze/mob/oggetti/uscite da `tables/flags.yaml` | `catalog`, `lookup`, `normalize`, `suggest`, `catalog_dict`, `FlagsFile` |
| `summary.py` | riepilogo per zona (`validate --report`) | `build_summary`, `format_summary` |
| `reload.py` | ricarica a caldo tutto-o-niente | `reload_content`, `ReloadError`, `zone_issues`, `KINDS`, `FOLDERS` |
| `scaffold.py` | `pachimud new` (mondo di partenza, zona, razza, classe, skill, oggetto, mob, stanza, comando) | `plan_new`, `apply_plan`, `Plan`, `ScaffoldError`, `commented_fields` |

## Flussi e invarianti
- **Pipeline di `_validate`**: `discover_commands()` -> `load_extensions(extensions)` (errore = issue `extension-load`) -> dentro `tables.trial(roots)`:
  `_check_locales` -> `_check_tables` -> `_check_definitions` (razze/classi/skill) -> `tablecheck.check_tables` -> `worldcheck.check_zones` -> `_check_required`
  -> `_check_texts` -> `commandcheck.check_commands`; poi `start-room-missing`. I log dei loader sono spenti (`logging.disable`) e diventano issue.
- `tables.trial` applica gli strati da validare e poi ripristina quelli precedenti (cataloghi globali).
- **Livelli**: `ERROR` (il contenuto non funziona) e `WARNING` (con `--strict` falliscono; `inert=True` aggiunge `flag-inert`, `spec-inert`, `exit-target-out-of-zone`).
  L'elenco completo dei codici e' nella docstring di `validate.py`: aggiornarla quando ne nasce uno. `validate.ignore` filtra per codice a fine corsa.
- `Report.index` (`Index`) raccoglie id e vnum definiti: lo usa `scaffold` per rifiutare id/vnum gia' presi in qualunque strato.
- **Estensioni**: un'estensione registra i suoi file di zona con `hooks.zone_file(prefix, model, check, provides_rooms=...)`; `validate` li legge via
  `ZONE_FILES` e chiama `check`; `provides_rooms` (la wild) va prima dei controlli sulle stanze e puo' mettere un predicato in `VirtualRooms` (`worldcheck.py`).
  Le chiavi YAML delle estensioni non note al nucleo: `validate.known_keys` evita `unknown-key`.
- **Reload** (`KINDS`: races, classes, skills, tables, socials, commands, locales, extensions; `all` = tutte tranne `extensions`): si leggono nuovi manager/oggetti,
  solo a lettura riuscita si sostituiscono i registri del server (`srv.race_manager.races`, ecc.); su errore `ReloadError` con issue `{file, line}` (da `validate_content` filtrato per cartella,
  altrimenti `load-failed`). `extensions` -> `extensions.reload_extensions` + riapplica comandi/tabelle. Non tocca giocatori, mondo, DB (`shortcut` documentato nel codice).
- Chiamanti: CLI `src/pachimud/__init__.py` (`validate`, `new`), `server/livectl/commands.py` (`reload_content`, `validate_content`, `zone_issues`).
- Trappola: `content/__init__.py` esporta solo `Index, Issue, Report` (da `report.py`), `roots_from_config, validate_content`; `scaffold` e `reload` si importano dal sottomodulo.

## Punti di estensione
`hooks.zone_file`, `known_keys`/`ignore`/`style` in `pachimud.yaml` (`validate:`), `triggers:` (tetti `mpgiveexp`/`mpgivemoney`, `trigger-give-capped`), `MOB_FIELDS`/`OBJECT_FIELDS`.

## Persistenza
Nessuna (solo lettura di YAML).

## Test
`tests/test_content.py`, `test_unknown_keys.py`, `test_zonecheck.py`, `test_flags.py`, `test_tables.py`, `test_table_equivalence.py`, `test_layers.py`, `test_command_definitions.py`, `test_livectl.py`, `test_locale_tools.py`.

## Collegamenti
`/modules/definitions.md`, `/modules/extension-api.md`, `/modules/objectives.md`, `/features/triggers.md`, `/features/quests.md`; `docs/contenuti.md`, `docs/estendere.md`, `docs/livectl-pachimud.md`.

[^src]: letti `content/*.py`, `config/tables.py`, `config/layers.py`, `server/livectl/commands.py` (solo import), `__init__.py` (solo uso).
