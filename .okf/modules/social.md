---
type: Module
title: Social
description: "Emote predefiniti da YAML (tables/socials*.yaml), caricamento e registrazione come comandi in social/"
tags: [social, commands, i18n, yaml]
status: stable
generated:
  by: claude-code/sonnet-5.5
  at: "2026-12-15T12:00:00Z"
sources:
  - id: src
    resource: /src/pachimud/social/
---
# Social

**Scopo.** I social (`smile`, `bow`...) sono dati: `tables/socials.yaml` (testi base) e `socials.<lingua>.yaml` (traduzioni, es. `socials.en.yaml`); quelli di serie stanno nel pacchetto `pachimud.packs.classic` (`packs/classic/definitions/tables/`), il nucleo non ne ha.
Ognuno diventa un comando del gruppo `social_actions` che mostra testi diversi a chi agisce, al bersaglio e alla stanza.

## File chiave

| file | ruolo | simboli |
|---|---|---|
| `social/loader.py` | schema e lettura a strati | `Social` (Pydantic: `aliases`, `position`, `victim_min_position`, `hide`, `messages: {lingua: {chiave: testo}}`, `.text(key, lang, default)`), `load_socials(roots)`, `KEYS` |
| `social/actions.py` | esecuzione e registrazione | `run_social`, `register_socials`, `GROUP="social_actions"` |
| `social/__init__.py` | riesporta | `Social`, `load_socials`, `register_socials`, `run_social` |

## Flussi e invarianti
- **Chiavi dei testi** (`KEYS`): `no_arg`, `others_no_arg`, `found`, `others_found`, `victim_found`, `not_found`, `auto`, `others_auto`. `$n` = chi agisce, `$N` = bersaglio, sostituiti con `room.seen_as` (come li vede chi legge).
- **Lingua**: `Social.text` prova la lingua del lettore, poi `cfg.default_language`, poi una qualsiasi disponibile. `load_socials` legge da ogni cartella di `definition_roots`: un social con lo stesso nome sostituisce, le traduzioni (`socials.<lingua>.yaml`) si *aggiungono* a quelle gia' presenti.
- **Esecuzione** (`run_social`): senza parole o senza testo `found` -> solo `no_arg`/`others_no_arg`; con bersaglio (`get_character_target`) -> `found` a chi agisce, `victim_found` al bersaglio, `others_found` agli altri;
  bersaglio assente -> `not_found`; se stesso -> `auto`/`others_auto`; bersaglio sotto `victim_min_position` -> chiave `commands.social_actions.bad_position`.
  `hide: true`: chi non vede chi agisce (`can_see`) non riceve il testo. I mob con `triggers` ricevono i testi (trigger `act`).
- **Registrazione** (`register_socials`): un nome (o alias) gia' presente in `COMMANDS` non si tocca (un comando vero vince sempre); posizione minima = `Position[social.position.upper()]` (sconosciuta: warning e social saltato);
  poi `command.layers.apply_aliases()` per gli alias di lingua (italiani). **Va chiamata dopo `discover_commands` e le estensioni**: i social si cercano per ultimi nelle abbreviazioni.
  Chiamata da `server/pachimud_server.py` (`self.socials`) e da `i18n/cli.py` (comandi `locale`, per l'help).
- I social non hanno un `cooldown` ne' costi: sono solo testo.

## Punti di estensione
Aggiungere `tables/socials.yaml`/`socials.<lingua>.yaml` in `definition_path`, `extra_definition_paths` o in un pacchetto; nessun codice. Alias italiani: `definitions/commands/*.yaml` (`docs/estendere.md`).

## Test
`tests/test_socials.py` (>= 100 social registrati nel gruppo `social_actions`), `test_italian_aliases.py`, `test_command_definitions.py`, `test_i18n.py`, `tests/command_snapshot.py`, `registry_snapshot.py`.

## Collegamenti
[/modules/command-core.md](/modules/command-core.md), [/modules/i18n.md](/modules/i18n.md), [/modules/character.md](/modules/character.md). Docs: `docs/contenuti.md`.

[^src]: social/loader.py, social/actions.py, social/__init__.py; server/pachimud_server.py e i18n/cli.py (chiamanti); command/layers.py.
