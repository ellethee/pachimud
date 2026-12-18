# CLAUDE.md

PachiMud: MUD server in Python, DikuMUD tradition. **Reference behaviour is the code and its tests**; don't add features from
other MUD families without deciding it first. Content (classes, races, skills, zones, tables, locales) is YAML data under
`src/pachimud/definitions/`, overridable via `definition_path`, `extra_definition_paths` and Python extensions (`pachimud.extensions`).
Details live in `docs/` (start from `docs/contenuti.md`, `docs/estendere.md`); don't repeat them here.
Feature, architecture and code-structure notes: start from `.okf/index.md` (OKF bundle); `.okf/modules/` has one concept per package (key files, flows, extension points, tests). Read the matching concept BEFORE opening code, open only what you need; update it when the code it describes changes.

The web editor is a separate repo, `/dati/luca/muds/pachimudeditor`; it uses `../pachimud` only for equivalence tests.

## Commands

- Package manager is always `uv` (never pip/poetry), Python `>=3.12`. `uv run pachimud serve [--cfg-path <file>]`; the real
  `pachimud.yaml` is git-ignored (copy `pachimud.yaml.example`). All CLI commands: `uv run pachimud --help`.
- The working DB is PostgreSQL: for tests/live checks use a throwaway DB (SQLite or `PACHIMUD_TEST_DATABASE_URL=...pachimud_ci_<x>`),
  never write test data into the real one (`docs/test.md`, `docs/backup.md`).
- Before a commit: `uv run pytest -q` (must pass in any order), `uv run pyright` (0 errors, tests and `examples/` included), `uv run ruff check src tests`,
  `uv run pachimud validate --strict`, `uv run pachimud locale check`, and `uv run pachimud json-schema` if YAML schemas changed.
- Server management, Docker, release, versioning: `docs/gestione-server.md`, `docs/docker.md`, `docs/rilascio.md`, `CHANGELOG.md`
  (version only in `pyproject.toml`). Performance and observability: `docs/prestazioni.md`, `docs/osservabilita.md`
  (counters in `server/metrics.py`: reuse `Ticker.timings`, no duplicates).

## Architecture

- **Config**: `config/schema/pachimud.py::PachimudConfig` (Pydantic), `config/loader.py`; `${VAR}` in `database_url`.
- **Server**: `server/pachimud_server.py` (telnetlib3), one `server/player.py::Player` per connection, `server/tick.py::Ticker`
  pulses; GMCP in `server/gmcp/`; defences in `server/security.py`.
- **Characters**: `character/creature.py::Creature` is the base of `Character` (persisted, `character/models.py`) and `mob/mob.py::Mob`.
- **Registries**: every extension point (`@command`, `@spell_handler`, specs, hooks, events...) is a `common/registry.py::Registry`
  enrolled in `REGISTRIES`; `registries.py` loops over them, so a new registry needs no change there.
- **Commands**: `command/registry.py`, one module per area, args injected by `command/injection.py`. Aliases, levels, waits and
  simple commands are YAML in `definitions/commands/*.yaml`; the YAML overrides the decorator (only the default).
- **Skills/spells**: YAML in `packs/classic/definitions/skills/` (the stock content pack, `extensions: [pachimud.packs.classic]`, which also holds 9 classes, 15 playable races, the socials and the `summons`/`survival` zones; the core keeps only the seed `warrior` + `human` and names no skill; `messages:` per language, key `skill:<id>.<key>`); Python in `skill/`,
  simple combat skills are an `action:` in YAML (`docs/abilita-yaml.md`; `tests/skill_action_snapshot.py` pins them).
- **Data catalogs**: flags, objectives, specs, equipment, attacks, names are YAML in `definitions/tables/`
  (`config/tables.py`, checked by `content/tablecheck.py`); Python keeps only loaders and logic.
- **World**: `zone/`, `object/`, `mob/`, `weather/`, `shop/`. `packs/classic/definitions/zones/summons` holds only spell prototypes.
- **i18n**: catalogs in `definitions/locales/<lang>/` (`it`, `en`); world content is translated in the DB, not in YAML.

## Conventions

- Docstrings and some comments in Italian, identifiers in English; type hints and docstrings on every function.
- A command sending several lines builds a `lines` list and calls `character.tell(*lines)` once (see `command/stats.py`).
- Texts shown to players go in the locale catalogs (it + en), never in Python.
- Commit only your own work when others' changes are in the tree; never commit `pachimud.yaml` or secrets.
