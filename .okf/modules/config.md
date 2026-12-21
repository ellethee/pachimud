---
type: Module
title: Configurazione e strati di contenuti
description: "PachimudConfig (Pydantic), caricamento di pachimud.yaml, strati di definizioni a deep_merge, cataloghi tables/, logging, JSON Schema; in src/pachimud/config/."
tags: [config, yaml, layers]
status: stable
generated:
  by: claude-code/sonnet-5.5
  at: "2026-12-15T12:00:00Z"
sources:
  - id: src
    resource: /src/pachimud/config/
---
# Configurazione e strati di contenuti

## Scopo
Due cose distinte in `config/`: (1) la configurazione del processo (`pachimud.yaml` -> `PachimudConfig`); (2) il meccanismo degli **strati di contenuti** (cartelle `definitions` sovrapposte, fuse per id). La panoramica dei livelli e' in `/architecture/content-layers.md`.

## File chiave
| file | ruolo | simboli |
|---|---|---|
| `config/schema/pachimud.py` | modello della configurazione | `PachimudConfig` e sotto-modelli: `LivectlConfig`, `MobsConfig`, `MobSavingThrowsConfig`, `PerformanceConfig`, `TriggersConfig`, `InvasionsConfig`, `MountsConfig`, `SecurityConfig`, `MsspConfig`, `ProtocolsConfig`, `LlmConfig` |
| `config/loader.py` | lettura del file | `load_pachimud_config`, `read_raw_config`, `ConfigError`, `load_yaml`, `rebase_paths` |
| `config/layers.py` | strati di definizioni | `deep_merge`, `load_layered` |
| `config/tables.py` | cataloghi `definitions/tables/*.yaml` | `register`, `settings`, `apply_tables`, `read`, `parse`, `trial`, `current_roots`, `MODELS` |
| `config/balance.py` | numeri di bilanciamento del nucleo (`tables/balance.yaml`) | `Balance`, `balance` (istanza in vigore: carico, costo di movimento, commissioni, tiri salvezza degli oggetti, memorizzazione, `blessing`, golem e i numeri di gioco a gruppi `character`, `alignment`, `bank`, `mail`, `rent`, `movement`, `channels`, `skills`, `combat` (anche le mappe fisse dei danni: elementi, soffi, trappole; le soglie di posizione, i tetti di apprendimento, l'esperienza di gruppo, i soffi fissi), `mobs`, `mounts`, `objects`, `quest`, `shop`, `zone`, `admin`, `levels` (scala dei livelli: mortali e gradi degli immortali), `limits` (anche le tabelle: corpo per taglia, categorie, rigenerazione, lingue, colori, soglie di rottura, comandi rifiutati dal negoziante): si leggono a ogni uso, mai in un default all'import) |
| `config/gmcp.py` | parole e soglie del client italiano (`tables/gmcp.yaml`) | `GmcpProfile`, `profile` (istanza in vigore), `WearLoss.pick`; riusa `Ladder`; `validate` controlla ordine e nomi (`tablecheck._gmcp`); importato da `content/validate.py` e `config/json_schema.py` per registrare il catalogo |
| `config/presentation.py` | soglie di presentazione e categorie dei comandi (`tables/presentation.yaml`) | `Presentation`, `presentation` (istanza in vigore), `Ladder.pick(valore, operatore)`: scale di `consider`, `how_good`, `health`, `build` (altezza e corporatura), `reception` (rari), prompt, `command_categories`, `report`; `validate` controlla ordine e testi (`tablecheck._presentation`) |
| `config/yaml_loader.py` | lettore YAML sicuro | `YamlLoader` (chiave doppia = errore) |
| `config/paths.py` | primo strato | `PACKAGED_DEFINITIONS` |
| `config/json_schema.py` | JSON Schema degli YAML | `SCHEMAS`, `export_json_schemas`, `DEFAULT_OUT_DIR` |
| `config/logging.py` | logging | `LOGGING_CONFIG`, `apply_logging_config` |

## Caricamento (`load_pachimud_config`)
1. YAML con `YamlLoader` (`read_raw_config`); `rebase_paths` risolve `definition_path` ed `extra_definition_paths` relativi rispetto alla cartella del file (cosi' `--cfg-path` funziona da ovunque).
2. `TypeAdapter(PachimudConfig).validate_python`.
3. Chiavi sconosciute (`content.keycheck.unknown_keys`) = avviso con suggerimento "forse volevi", **non** errore (anche in `pachimud validate`, come `unknown-key`).
4. File mancante, YAML rotto o valori non validi = `ConfigError` (messaggio da una riga con percorso, riga e campo); `pachimud.cli()` lo stampa come `Errore: ...` con uscita 1, senza traceback.
- `database_url`: `${VAR}` espanso dall'ambiente (variabile mancante = errore, meglio che password vuota); con `+asyncpg` `sslmode=` diventa `ssl=`.
- `PachimudConfig.definition_roots` (property): ordine di applicazione = `PACKAGED_DEFINITIONS`, `definitions_path` delle estensioni, `definition_path`, `extra_definition_paths`; duplicati contati una volta. E' la lista usata da tabelle, classi, razze, skill, comandi, zone, locales.
- `content_validate` ha alias `validate`; `logging` e `exits_colors` hanno alias omonimo; `extension_settings` e' un dict per nome breve di estensione (ognuna lo valida col proprio modello).
- Sezioni principali: `host/port`, `idle_timeout`, `linkdead_timeout`, `pulse_ms/pulse_tick/pulse_save/pulse_violence/pulse_mobile/pulse_zone`, `secs_per_mud_hour`, `time_epoch`, `start_room` (obbligatoria, nessun valore di serie), `default_language`, `database_url`, `pvp`, `choose_attrs_priority`, `reports_dir`, `performance`, `security`, `protocols`, `livectl`, `llm`, `mobs`, `triggers`, `invasions`, `mounts`. Aggiungere un'impostazione di nucleo = campo con default nel modello giusto + riga in `pachimud.yaml.example` + `uv run pachimud json-schema`.

## Strati (`layers.py`)
- `load_layered(roots, subdir, id_key, pattern="*.yaml", skip_dotted, on_error, origins)`: legge `<root>/<subdir>/*.yaml` in ordine; stesso id = sostituzione; `extends: <id>` = fusione sopra quell'elemento (poi `extends` sparisce); `skip_dotted` ignora `nome.lingua.yaml`; `on_error` raccoglie invece di fermare (usato da `validate`); `origins` ricorda il file che ha definito l'id.
- `deep_merge(base, patch)`: dict fusi campo per campo, liste e scalari sostituiti; `+campo: [..]` aggiunge senza doppioni, `-campo: [..]` toglie, `-campo: ~` elimina il campo (o la voce di un catalogo).

## Cataloghi `tables/` (`tables.py`)
- Un modulo che usa un catalogo chiama `register(nome, ModelloPydantic, installa)`: legge subito gli strati correnti, valida e chiama `installa` (aggiorna dict/liste **sul posto**: chi li ha importati vede i valori nuovi).
- `apply_tables(roots)` (chiamata da `PachimudServer.__init__` e dalle ricariche) rilegge tutto: tutto-o-niente, se un file e' errato restano i valori di prima. `trial(roots, on_error)` applica per un blocco e ripristina (usato da `validate`). Letture in cache per (percorso, mtime).
- `settings(nome, Modello, cartella)` e' per i numeri di gioco: ritorna un'istanza aggiornata sul posto (estensioni: `extras/<e>/balance.py`; nucleo: `config/balance.py`).
- I cataloghi si controllano con `content/tablecheck.py`; gli schemi di tutti i `MODELS` finiscono in `table-<nome>.json`.

## JSON Schema (`json_schema.py`)
`SCHEMAS` mappa nome file -> modello (pachimud, character-class, race, zone, rooms, mobs, objects, quests, programs, transports, resets, skill); `export_json_schemas` aggiunge `commands`, `table-*`, i file di zona delle estensioni (`hooks.ZONE_FILES`), i campi mob/oggetto delle estensioni (`MOB_FIELDS`, `OBJECT_FIELDS`), `flags.json`, `specs.json`. Cartella di default `config/schema/json-schema/`. CLI: `pachimud json-schema [--cfg-path]` (`/modules/cli.md`).

## Logging (`logging.py`)
`LOGGING_CONFIG` (console INFO + file `app.log` rotante, handler file `delay=True`); `apply_logging_config(cfg.logging)` regola `level`, `file`, `max_bytes`, `backup_count`; `metrics_interval` e' letto da `run_server`.

## Trappole
- `config` importa `pachimud.extensions` e non deve importare `content` a livello di modulo (ciclo): `load_pachimud_config` importa `unknown_keys` in funzione; `validate:` e' un dict per lo stesso motivo.
- Il YAML duplicato (stessa chiave) e' un errore voluto, non un bug.

## Test
`tests/test_layers.py`, `test_tables.py`, `test_unknown_keys.py`, `test_docker.py`, `test_example_pack.py`, `test_content.py`.

## Collegamenti
`/architecture/content-layers.md`, `/modules/server.md`, `/modules/i18n.md`, `/modules/cli.md`, `/modules/content.md`; `docs/contenuti.md`, `docs/estendere.md`, `docs/gestione-server.md`.

[^src]: letti: tutto `config/` (`schema/pachimud.py`, `loader.py`, `layers.py`, `tables.py`, `yaml_loader.py`, `paths.py`, `json_schema.py`, `logging.py`).
