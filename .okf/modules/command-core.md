---
type: Module
title: "Comandi: nucleo (registry, injection, YAML)"
description: "Registro dei comandi, parser, injection degli argomenti, definizioni YAML a strati, comandi dichiarati, help e pager; src/pachimud/command e definitions/commands."
tags: [command, registry, yaml, core]
status: stable
generated:
  by: claude-code/sonnet-5.5
  at: "2026-12-15T12:00:00Z"
sources:
  - id: src
    resource: /src/pachimud/command/
---
# Comandi: nucleo

**Scopo**: tutto cio' che un comando e' prima di fare qualcosa: registrazione (`@command`), parsing della riga, risoluzione degli argomenti, metadati da YAML a strati, comandi senza Python, aiuto e paginazione [^src]. I comandi veri stanno nei moduli per area: [world](/modules/command-world.md), [combat](/modules/command-combat.md), [social](/modules/command-social.md), [admin](/modules/command-admin.md). Il ciclo di lettura del giocatore sta in [server](/modules/server.md) (`server/player.py`).

## File chiave

| file | ruolo | simboli |
|---|---|---|
| `registry.py` | registro, decoratori, guardie | `COMMANDS`, `GROUPS`, `command`, `async_command`, `requires_level`, `not_while_fighting`, `cooldown`, `command_interceptor`, `intercepted`, `execute_command`, `unregister_command`, `set_meta`, `CommandWithInfos` |
| `injection.py` | DI degli argomenti | `Arg`, `RequirePlayer`, `inject` |
| `args.py` | alias di tipo pronti | `Critter`, `MaybeCritter`, `Door`, `Thing`, `MaybeThing`, `MultipleItem`, `MultipleCarried`, `MultiPutCarries`, `WithPlayer` |
| `parser.py` | riga -> (comando, argomenti) | `tokenize`, `parse(line, level)` |
| `definitions.py` | lettura/fusione dei YAML `commands/` | `CommandEntry` (Pydantic), `Meta`, `fold_meta`, `fold_list/names/langs/kind`, `read_entries`, `packaged_entries`, `declared_keys`, `clear_cache` |
| `layers.py` | applica gli strati al registro | `apply_command_definitions`, `apply_aliases`, `trial`, `SKIPPED`, `DECLARED`, `current_roots` |
| `declared.py` | comandi `type:` in YAML | `BUILDERS` (`toggle`, `move`, `position`, `text`, `skill`), `declare` |
| `exceptions.py` | errori | `CommandError`, `CommandSyntaxError` (con `key` di catalogo) |
| `catalog.py` | 13 categorie di `commands` | `CATEGORIES`, `category_of` (le categorie stanno in `tables/presentation.yaml`, `command_categories`), `command_names`, `columns` |
| `help.py` | `help`, `helpsearch` | `help_table`, `HelpEntry`, `topic_entries`, `command_entries`, `find_entry`, `search_entries` |
| `pager.py` | output a pagine | `paginate` (`PAGE_LINES=22`) |
| `__init__.py` | scoperta | `discover_commands` |

## Flussi e invarianti

- **Registrazione**: `discover_commands()` importa ogni modulo di `pachimud.command` (pkgutil), poi `general.move_to_tail()` e `apply_command_definitions()` (solo strato di serie). Il server la richiama con `cfg.definition_roots` dopo le estensioni (`server/pachimud_server.py`); `registries.py` chiama `discover_commands` come registro. `COMMANDS` e' un `_Commands(Registry)`: una voce per nome e per alias; `GROUPS[group] = (descrizione, [comandi])` guida `help`.
- **`@command(name, aliases, description, group, min_position, waits, internal)`**: i valori del decoratore sono i *default* (`Meta` in `.defaults`); lo strato di serie (`packaged_entries`) li sovrascrive subito, gli altri strati li applica `layers`. Gruppo = `GROUP` del modulo (e `GROUP_DESCRIPTION`). La funzione e' avvolta da `inject` (chiave catalogo `commands.<gruppo>.<nome>`) poi da `_guard(_allowed)`.
- **`_allowed`** (a ogni uso, legge gli attributi del comando): paralisi (`PARALYSIS`), `min_position` (messaggio `fight.denied.*` da `_DENIED`), `waits` (`character.wait_until`), `min_level` (`max_level`, se non lo guarda gia' `requires_level` via `level_cell`). Il livello del YAML aggiorna la cella.
- **`async_command`**: richiede `async def` (TypeError all'import). `_guard` mantiene sync i sync.
- **Intercettatori** (`@command_interceptor`, registro `INTERCEPTORS`): `fn(character, cmd, args) -> bool` vedono ogni comando prima che parta; vero = consumato; un'eccezione e' loggata e ignorata. Usati da shop (`keeper_intercepts`), boards, trigger_command, wiz (`frozen`).
- **Dispatch** (`server/player.py`): `expand_alias` -> `!` -> `parse(message, max_level(actor))` -> escape colori sugli argomenti (tranne `COLOR_COMMANDS`) -> se `waits` attende -> `intercepted` -> `func(actor, *args)` (await se coroutine). `CommandSyntaxError`/`CommandError`/altre eccezioni diventano `errors.syntax`/`errors.command_failed`; un comando che fallisce non butta fuori il giocatore. `execute_command` e' il percorso dei mob: scattano prima i trigger `command` della stanza.
- **Parser**: prima parola minuscola (`'`, `:`, `,`, `?` davanti si separano), argomenti con `"..."`/`'...'` solo se aprono/chiudono una parola (`l'amico` resta intero). Se il nome esatto manca vale il **primo** comando del registro che inizia cosi' e con `min_level <= level`, non `internal`. L'**ordine in `COMMANDS` conta** per le abbreviazioni: alias di lingua e nomi brevi vanno in coda.
- **Injection**: parametri `Annotated[T, Arg(resolve, not_found, optional, name_words)]`. `resolve(character, *parole)` prende tante parole quanti i suoi parametri (default = facoltative); `None` -> messaggio `not_found` e il comando non parte; parole obbligatorie mancanti -> `<chiave>.help.usage` (o default se `optional`). Parole in piu' vanno a `*rest`. `WithPlayer` per `character` blocca i mob. Trappola: i tipi dei parametri si risolvono a runtime (NameError esplicito se importati sotto `TYPE_CHECKING`).
- **YAML** (`definitions/commands/*.yaml`, forma `commands: {nome: {campi}}`, validata da `CommandEntry`): `aliases` (propri, sempre), `lang_aliases` (verbi italiani: mai rubano un nome o un'abbreviazione inglese -> `SKIPPED`), `shortcuts` (`o`, `f`: valgono anche come abbreviazione, ma non il nome intero di un comando), `min_level` 0-100, `min_position`, `waits`, `internal`, `description`, `group`, `group_description`; liste con `+campo`/`-campo`. L'ultima voce che nomina un campo vince, strato per strato. Con `type:` dichiara un comando senza Python (`before:` lo posiziona nel registro; se esiste gia' in Python resta quello). `on`/`off` YAML 1.1 sono corretti da `fix_entry`.
- **File di serie**: per gruppo (`movement`, `fight`, `misc`, `admin`, `channels`, `position`...), piu' `aliases.it.yaml` (verbi italiani), `shortcuts.yaml` (tastierino/pulsanti), `settings.yaml`. Tipi dichiarati: `toggle` (admin, channels, misc), `move` (movement), `position` (position), `text` (misc), `skill` (fight: esegue l'`action:` della skill via `skill/actions.py::perform`).
- **Ricarica**: `admin.reload_commands` ricarica i moduli (tranne `KEEP`: registry, definitions, layers, declared) e riapplica `layers.current_roots()`; se fallisce rimette il vecchio `COMMANDS`.
- **Help**: `commands.<gruppo>.<nome>.help.description|usage` nei cataloghi (fallback `commands.<gruppo>.help`, poi docstring); argomenti `help.topics.<id>.title|category|keywords|text`; la tabella e' in cache per lingua (`_help_tables`; non si invalida da sola).
- **Catalog**: `category_of` usa `command_categories.commands` poi `.groups` di `presentation`, default 13; alimenta `commands` in `misc.py`.

## Punti di estensione
`@command`/`@async_command` (anche da estensioni), `@command_interceptor`, YAML in `extra_definition_paths`/`definition_path` (`commands/*.yaml`), `Arg` personalizzati, chiavi catalogo `commands.*`. Vedi `docs/estendere.md`, `docs/contenuti.md` (sezione Comandi).

## Persistenza
Nessuna (le preferenze dei `toggle` stanno in `Character.preferences`, riassegnate per il dirty tracking).

## Test
`test_command_definitions.py`, `test_command_equivalence.py`, `test_command_injection_errors.py`, `test_injection.py`, `test_parser.py`, `test_italian_aliases.py`, `test_help_topics.py`, `test_inventory_and_decorators.py`, `test_general_commands.py`; snapshot `command_snapshot.py`, `command_behavior_snapshot.py`.

## Collegamenti
[command-world](/modules/command-world.md), [command-combat](/modules/command-combat.md), [command-social](/modules/command-social.md), [command-admin](/modules/command-admin.md), [server](/modules/server.md), [skill](/modules/skill.md), [triggers](/features/triggers.md).

[^src]: registry.py, injection.py, args.py, parser.py, definitions.py, layers.py, declared.py, exceptions.py, catalog.py, help.py, pager.py, __init__.py, general.py, admin.py, server/player.py, definitions/commands/*.yaml.
