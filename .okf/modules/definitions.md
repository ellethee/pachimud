---
type: Module
title: Struttura di definitions/
description: "Cartelle dei contenuti YAML del pacchetto (classi, razze, skill, tabelle, comandi, locales, zone, testi) e regole di strato: src/pachimud/definitions/"
tags: [definitions, yaml, i18n]
status: stable
generated:
  by: claude-code/sonnet-5.5
  at: "2026-12-15T12:00:00Z"
sources:
  - id: src
    resource: /src/pachimud/definitions
---
# Struttura di `definitions/`

## Scopo
Tutti i contenuti di serie (dati, non codice) in `src/pachimud/definitions/` (`config/paths.py::PACKAGED_DEFINITIONS`). Il caricatore li legge **a strati**: pacchetto,
poi `definitions_path` delle estensioni, `definition_path`, `extra_definition_paths` (`PachimudConfig.definition_roots`). Stessa struttura di cartelle in ogni strato.

## Cartelle
| cartella | contenuto (n. file di serie) | letto da |
|---|---|---|
| `classes/` | solo `warrior` (il seme); le altre 9 (mage, cleric, thief, druid, monk, barbarian, sorcerer, paladin, ranger) stanno in `packs/classic/definitions/classes/`; Necromante e Psionico nelle estensioni | `character/classes` via `config/layers.py::load_layered` |
| `races/` | 29 razze di mostri e animali (`mob_only: true`: bat, horse, wolf...); `human` (il seme) e le altre 15 giocabili nel pacchetto classic | `character/race` |
| `skills/` | ~260 file, uno per skill/magia: `messages:` per lingua (`skill:<id>.<key>`), `effects:`, `action:` per skill di combattimento semplici (`docs/abilita-yaml.md`) | `skill/manager.py` |
| `tables/` | cataloghi: `ability_scores`, `attacks`, `balance`, `calendar`, `equipment`, `flags`, `liquids`, `names`, `objectives`, `polymorph` (vuota), `poses`, `progression`, `specs` (i `socials` e `socials.en` sono nel pacchetto classic) | `config/tables.py` (`register`, `apply_tables`), `social/loader.py` |
| `commands/` | metadati/alias dei comandi per gruppo (`general.yaml`, `fight.yaml`, `wiz.yaml`...), `aliases.it.yaml` (verbi italiani), `shortcuts.yaml`; sovrascrivono il decoratore | `command/definitions.py`, `command/layers.py` |
| `locales/<it|en>/` | cataloghi di testi: `messages`, `fight`, `login`, `spells`, `affects`, `quest`, `objectives`, `trigger`..., `commands/<gruppo>/*.yaml`, `help/topics/*.yaml` | `i18n/translator.py` |
| `texts/` | testi liberi per lingua: `credits`, `info`, `news`, `wizlist` (`.it.txt`/`.en.txt`) | comandi `news`, `credits`, `info`, `wizlist`; `validate._check_texts` (`text-missing-language`) |
| `zones/` | nessuna nel nucleo: `summons/` (prototipi degli incantesimi di evocazione) e `survival/` (oggetti di `find food/water`, `carve`) stanno in `packs/classic/definitions/zones/` (`zone.yaml`, `mobs.yaml`, `objects.yaml`, `README.md`; `prototypes_only: true`, vnum riservati) | `zone/` |

## Regole di strato (`config/layers.py::deep_merge`, `config/tables.py`)
- Mappe: chiave nuova aggiunge in coda, esistente ridefinisce campo per campo, `-chiave: ~` la toglie. Liste: sostituite; `+lista: [...]` aggiunge, `-lista: [...]` toglie (anche `+aliases` in una voce).
- `extends: <id>` in un file di razza/classe/skill fonde sopra un elemento gia' letto (la copia prende il nuovo id); `extends` sconosciuto = errore.
- I file con un punto nel nome (`sneak.fr.yaml`) sono traduzioni di una skill, non elementi (`skip_dotted`).
- I cataloghi di `tables/` si installano alla registrazione (strato di serie), all'avvio e a `apply_tables` (ricarica), non a ogni uso; chi li ha importati vede i valori aggiornati sul posto.
- Il testo mostrato ai giocatori va nei cataloghi (it + en), mai in Python; il contenuto del **mondo** (stanze, mob) e' tradotto nel DB, non in YAML.
- `locales`: `validate` controlla `locale-missing`/`locale-extra`/`locale-placeholder`; `pachimud locale check` per l'insieme (`tests/test_locale_tools.py`).
- Schemi JSON: `pachimud json-schema` (da rifare se cambiano i modelli YAML).

## Flussi
`validate` (`/modules/content.md`) legge tutti gli strati; `reload` ricarica per categoria (`races, classes, skills, tables, socials, commands, locales`); il server carica all'avvio.
Una zona vera sta in `<strato>/zones/<id>/` con `zone.yaml`, `rooms*.yaml`, `mobs*.yaml`, `objects*.yaml`, `resets*.yaml`, piu' file di estensione (`invasion*.yaml`, `wild*.yaml`, `joust*.yaml`...) registrati con `hooks.zone_file`.

## Test
`tests/test_layers.py`, `test_tables.py`, `test_table_equivalence.py`, `test_command_definitions.py`, `test_command_equivalence.py`, `test_i18n.py`, `test_locale_tools.py`, `test_help_topics.py`, `test_content.py`, `test_summon_content.py`, `test_skill_actions.py`, `test_extended_texts.py`.

## Collegamenti
`/modules/content.md`, `/modules/extension-api.md`, `/modules/objectives.md`, `/modules/zone.md`; `docs/contenuti.md`, `docs/estendere.md`, `docs/abilita-yaml.md`.

[^src]: letti `ls` di `definitions/**`, `definitions/tables/objectives.yaml` (testa), `definitions/zones/survival/zone.yaml`, `config/layers.py`, `config/tables.py`, `config/schema/pachimud.py::definition_roots`.
