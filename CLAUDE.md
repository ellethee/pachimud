# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

PachiMud — a MUD (multi-user dungeon) server in Python, in the DikuMUD tradition. **The reference behaviour is that of the
code and its tests** (Diku style): don't add features from other MUD families without deciding it first.

Game content (classes, races, skills/spells, zones, tables, locales) is data under `src/pachimud/definitions/` and can be
extended or overridden from other folders (`definition_path`, `extra_definition_paths`) and from Python extensions
(`extensions`, entry points `pachimud.extensions`).

## Webeditor

The web editor is a separate project in `/dati/luca/muds/pachimudeditor` (its own git repo, pachifast backend + Quasar
frontend). It uses this repo as a sibling checkout (`../pachimud`) only for equivalence tests (group `game`).

## Commands

- Install deps: `uv sync` (package manager is always `uv`; never pip/poetry). Python `>=3.12`.
- Run the server: `uv run pachimud serve [--cfg-path <file>]` (defaults to `pachimud.yaml` in the cwd; the real file is git-ignored,
  copy `pachimud.yaml.example`). CLI entry point `pachimud:cli` (Typer). SIGTERM/SIGINT and the in-game `shutdown` stop it cleanly (warn, save
  everyone, exit 0 within `performance.shutdown_timeout`, 1 if a character/room/objective wasn't saved, 75 after `shutdown reboot`:
  Docker `restart: on-failure` and systemd restart it; `docs/backup.md`).
- Database (alembic, PostgreSQL via `asyncpg` or SQLite): `uv run pachimud db init|upgrade|copy|backup|names|promote` (`db promote <name> <level>`: the first immortal). The working DB is
  PostgreSQL; for tests/live checks create a throwaway DB, never write test data into the real one. Persistence, crash losses,
  backup and restore: `docs/backup.md`.
- Running a server (install, config, first immortal, backup, upgrade, network security): `docs/gestione-server.md`. Release
  checklist: `docs/rilascio.md`; changes and versioning policy: `CHANGELOG.md` (version only in `pyproject.toml`).
- Docker: `cp .env.example .env && docker compose up -d --build` (PostgreSQL + game + editor; files in `docker/`, `Dockerfile`,
  `compose.yaml`, notes in `docs/docker.md`; the entrypoint renders `pachimud.yaml` from env vars, never edit it in the container).
- Content: `uv run pachimud validate [--json] [--strict]` checks every layer (schema, broken references, vnum collisions, missing translations) with file:line without starting the server; `uv run pachimud new zone|race|class|skill|object|mob|room|shop <id|vnum>` scaffolds templates and refuses used ids/vnums (`docs/contenuti.md`).
- Locales: `uv run pachimud locale check` (same keys and placeholders in every language), `locale new --locales <lang>`.
- JSON Schemas of the YAML files: `uv run pachimud json-schema`.
- Tests: `uv run pytest -q` (the suite must pass in any order; `tests/conftest.py` resets weather, command registry and
  logging between tests). Types: `uv run pyright` (must stay at 0 errors, tests included).
- Database tests: fixtures `db_url`/`empty_db` (marker `postgres`, helpers in `tests/testdb.py`) use SQLite, or PostgreSQL with
  `PACHIMUD_TEST_DATABASE_URL=postgresql+asyncpg://...pachimud_ci_<x>` (throwaway DB, emptied by every test): `uv run pytest -q -m postgres`.
  CI runs them on a PostgreSQL service (job `postgres`). Details and known migration errors: `docs/test.md`.
- Performance: `uv run pytest -q -m perf` (ceilings in `tests/test_perf_budget.py`, excluded by default), load test with simulated
  telnet clients `uv run python tools/load_test.py --clients 50,100 --workdir <dir on disk> [--db postgres]`; pulse timings live in
  `Ticker.timings`, read by livectl `perf.stats`. Measurements, bottlenecks and how the ceilings were chosen: `docs/prestazioni.md`.
- Observability: in-memory counters in `server/metrics.py` (one `+= 1` where things happen; reuse `Ticker.timings`, no duplicates), read
  by `world` (immortals), livectl `perf.stats` (`metrics`) and the periodic `Metriche:` log line (`logging.metrics_interval`); command
  exceptions go through `METRICS.command_failed` (traceback, never the arguments, `Sysmess:` at most once a minute). `docs/osservabilita.md`.

## Architecture

- **Config**: `config/schema/pachimud.py::PachimudConfig` (Pydantic) loaded from `pachimud.yaml` by `config/loader.py`;
  `${VAR}` in `database_url` is expanded from the environment, so passwords never live in the file.
- **Server**: `server/pachimud_server.py::PachimudServer` (telnetlib3), one `server/player.py::Player` per connection,
  `server/tick.py::Ticker` runs pulse handlers (violence, mobiles, tick, zone, save, mud hour). GMCP in `server/gmcp/`. Login/connection/command-rate defences are in `server/security.py` (`security:` in `pachimud.yaml`), MSSP in `server/protocols.py` (`docs/sicurezza.md`).
- **Characters**: `character/creature.py::Creature` is the shared base of `Character` (players, persisted in
  `character/models.py`) and `mob/mob.py::Mob`; equipment, light, speech, riding, polymorph, etc. live in `character/`.
- **Registries**: every extension point (`@command`, `@spell_handler`, specs, `hooks.py` rules, fields, events...) is a
  `common/registry.py::Registry` that enrols itself in `REGISTRIES`; `registries.py` (`snapshot`/`restore`/`unregister_module`/`isolated`)
  loops over them, so a new registry needs no change there (special semantics go in a subclass, e.g. commands, events).
- **Commands**: `command/registry.py` (`@command`, decorators like `requires_level`, `not_while_fighting`), one module per
  area (`fight.py`, `equipment.py`, `explore.py`, `psi_skills.py`...), arguments injected by `command/injection.py`. Aliases,
  `min_level`/`min_position`/`waits` and simple commands (`type: toggle|move|position|text`) are YAML in `definitions/commands/*.yaml`
  (layered like all definitions; the YAML overrides the decorator, which is only the default): `command/definitions.py` reads it,
  `command/layers.py` applies it, `command/declared.py` builds the declared commands (`docs/contenuti.md`).
- **Skills and spells**: YAML in `definitions/skills/` (`messages:` per language, key `skill:<id>.<key>`); effects in
  `skill/effects.py`, casting in `skill/casting.py`, Python hooks with `@spell_handler`. Mob breath weapons in `fight/breath.py`.
  Simple combat skills (`kick`, `bash`) are an `action:` in their YAML run by a `type: skill` command (`skill/actions.py`; which skills
  stay Python and why: `docs/abilita-yaml.md`); `tests/skill_action_snapshot.py` pins their behaviour.
- **Fight**: `fight/combat.py` (`PULSE_VIOLENCE`), immunities in `fight/immunity.py`.
- **Data catalogs**: flags, profile objectives, spec_proc catalog, equipment tables and attack types are YAML in `definitions/tables/`
  (`flags|objectives|specs|equipment|attacks|names.yaml`), layered like every definition (`config/tables.py`: `register` at import, `apply_tables`
  at startup/reload, containers updated in place); checked by `content/tablecheck.py`. Python keeps only loaders, indexes and logic.
- **World**: zones/rooms/objects/mobs in `zone/`, `object/`, `mob/`; weather, day/night and calendar in `weather/`;
  shops in `shop/` (a mob with a `shop:` field; commands `buy|sell|list|value` in `command/shop.py`). The default
  zone `definitions/zones/summons` holds only prototypes (mobs/objects the spells summon; see its README).
- **i18n**: `i18n/` + catalogs under `definitions/locales/<lang>/` (YAML per area; `it` and `en`). World content is
  translated in the DB, not in YAML.

## Conventions

- Docstrings and some comments are in Italian, identifiers in English; type hints and docstrings on every function.
- A command that sends several lines builds a `lines` list and calls `character.tell(*lines)` once (see `command/stats.py`).
- Texts shown to players go in the locale catalogs (it + en), never hardcoded in Python.
- Commit only your own work when someone else's changes are in the working tree; never commit `pachimud.yaml` or secrets.
