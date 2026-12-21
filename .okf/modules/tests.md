---
type: Module
title: Mappa dei test
description: "Organizzazione di tests/: file di supporto, fixture, snapshot di equivalenza (tests/data/*.json.gz), marker e convenzioni"
tags: [tests, pytest, snapshot]
status: stable
generated:
  by: claude-code/sonnet-5.5
  at: "2026-12-15T12:00:00Z"
sources:
  - id: src
    resource: /src/pachimud/../../tests
---
# Mappa dei test

## Scopo e regole
`tests/` (pytest, `asyncio_mode = "auto"`, `testpaths = ["tests"]`): ~156 file `test_*.py` + `integration/`. Prima di un commit: `uv run pytest -q` (in qualunque ordine), `uv run pyright` (test compresi).
`addopts = "-m 'not perf'"`: i test di prestazione girano solo con `-m perf`.

## Marker (pyproject)
| marker | significato |
|---|---|
| `integration` | applicato in automatico a `tests/integration/*` (`integration/conftest.py`): server vero telnet su porta effimera |
| `postgres` | applicato a ogni test che usa `empty_db`/`db_url` (`conftest.py::pytest_collection_modifyitems`); con `PACHIMUD_TEST_DATABASE_URL` gira su PostgreSQL (`pytest -m postgres`) |
| `perf` | tetti di prestazione (`test_perf_budget.py`); esclusi di serie |

## File di supporto (non sono test)
| file | ruolo |
|---|---|
| `conftest.py` | fixture autouse `_no_global_weather`, `_packaged_tables` (rimette i cataloghi di serie), `_isolated_global_state` (salva/ripristina `COMMANDS`, `GROUPS`, namespace dei moduli `pachimud.command*`, logging), `_real_classes_for_stub_characters`; fixture `make_object`, `fake_world`, `stock_classes`, `make_cfg`/`cfg_path`, `empty_db`, `db_url`; `free_port()`; `pytest_configure` rifiuta un `PACHIMUD_TEST_DATABASE_URL` non sicuro |
| `testdb.py` | DB dei test: SQLite temporaneo o PostgreSQL con nome che inizia per `pachimud_ci` (`SAFE_PREFIX`, `url_problem`); `empty_database`, `run_on_db`, `rows`, `insert_row`, `old_character(url, revision)`, `schema`, `pg_restore`, `columns` |
| `trap_helpers.py` | `_take_setup`, `_as_player`, `_trap` per i test di injection e trappole |
| `integration/harness.py` | `write_zone` (zona `itest`, vnum 770000+), `Client` telnet scriptato, `Game`, `start_game`, `init_db`; `integration/conftest.py`: `itest_cfg`, `game` |
| `integration/test_*.py` | `session`, `persistence`, `shutdown`, `save_failures`, `transfer_atomic`, `ext_state`, `mccp`, `observability`, `reload_commands` |

## Snapshot di equivalenza
Script che si lanciano a parte (processo separato: importare le estensioni e' irreversibile) e producono JSON; i file in `tests/data/*.json.gz` sono la fotografia **di riferimento**, il test confronta.
| script | dati | test | note |
|---|---|---|---|
| `registry_snapshot.py core\|all` | `registries_core.json.gz`, `registries_all.json.gz` | `test_registry_equivalence.py` | stato di ogni registro + `snapshot/restore/unregister_module/isolated`; `all` = estensioni di `pachimud.yaml.example`; usa un'estensione finta `regfake` |
| `command_snapshot.py core\|all` | `commands_core.json.gz`, `commands_all.json.gz` | `test_command_equivalence.py` | alias, ordine, `parse`, gruppi, alias saltati |
| `command_behavior_snapshot.py` | `command_behavior.json.gz` | `test_command_equivalence.py` | toggle, direzioni, posizioni, testi in `en/it/fr` |
| `table_snapshot.py` | `tables.json.gz` | `test_table_equivalence.py` | flag, objectives, specs, equipment, attacks, classes |
| `class_rule_snapshot.py` | `class_rules.json.gz` | `test_class_rule_equivalence.py` | regole di classe per singole/multi-classi |
| `skill_action_snapshot.py` | `skill_actions.json.gz` | `test_command_equivalence.py` (da verificare) | `kick`, `bash`, `springleap`, `berserk`; `randint` forzato a un valore |
| (golden) | `mp_parse_golden.json.gz` | `test_mp_parse_characterization.py` | parser dei programmi dei mob |
Rigenerare una fotografia = scelta consapevole: `python -I tests/<script>.py [core|all] | gzip -9n > tests/data/<file>.json.gz`; cambiare un registro/alias/skill di proposito la invalida.

## Mappa per area (grep dei nomi)
| area | test |
|---|---|
| contenuti/validate | `test_content`, `test_unknown_keys`, `test_zonecheck`, `test_layers`, `test_tables`, `test_flags`, `test_example_pack`, `test_locale_tools` |
| database/migrazioni | `test_db_migrations`, `test_ext_migrations`, `test_database`, `test_core_extras_boundary`, `test_mounts_db` |
| estensioni/registri | `test_extensions`, `test_registries`, `test_registry_equivalence` |
| server/rete/sicurezza | `test_login`, `test_flow`, `test_tick`, `test_security`, `test_proxy_protocol`, `test_gmcp`, `test_gmcp_items`, `test_gmcp_effects_skills`, `test_gmcp_room_group_combat`, `test_metrics`, `test_docker`, `test_livectl`, `test_hardening_f114` |
| combattimento/skill | `test_combat`, `test_casting`, `test_skills`, `test_skill_*`, `test_spells_*`, `test_advanced_spells`, `test_breath_drain_poly`, `test_psi*`, `test_necromancer` |
| comandi | `test_*_commands`, `test_parser`, `test_command_*`, `test_italian_aliases`, `test_help_topics` |
| mondo/oggetti/trigger | `test_movement`, `test_doors`, `test_exits`, `test_object*`, `test_equipment`, `test_shop`, `test_trigger*`, `test_spec*`, `test_quest_*`, `test_transport`, `test_weather`, `test_repop`, `test_reset_*` |
| estensioni di serie | `test_extra_<nome>.py` (bounty, challenge, clan, clan_commands, clanwar, favor, invasion, joust, market, maze, mercenary, necromancer, runes, wild) |
| prestazioni | `test_perf_budget` (marker perf), `test_performance_f113*`, `test_load_test` |
| nomi `audit_f11*`, `hardening_f114` | regressioni di fasi passate (F11.x) |

## Convenzioni
- Un test che tocca stato globale (comandi, cataloghi, registri, logging) e' protetto dalle fixture autouse; per registrare nei test usare `pachimud.api.isolated_registries()` / `registries.isolated`.
- DB: mai quello vero; SQLite temporaneo o `pachimud_ci_<x>` su PostgreSQL. Test di migrazione: `old_character(url, revision)` crea uno schema a una revisione data.
- Docstring in italiano, identificatori inglesi; type hints anche nei test (pyright include `tests`).

## Collegamenti
`/modules/extension-api.md`, `/modules/migrations.md`, `/modules/content.md`, `/modules/definitions.md`; `docs/test.md`, `docs/test-agenti.md`.

[^src]: letti `tests/conftest.py`, `testdb.py`, `trap_helpers.py`, `*_snapshot.py` (docstring), `integration/{conftest,harness}.py`, `pyproject.toml` (pytest), elenco `tests/` e `tests/data/`.
