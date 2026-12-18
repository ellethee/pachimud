---
type: Module
title: "Estensioni opzionali, convenzioni ed elenco"
description: "Struttura comune di pachimud.extras.* (register, setup, models, api, tabelle ext_*, extension_settings) e una riga per ogni estensione"
tags: [extras,estensioni,convenzioni]
status: stable
generated:
  by: claude-code/sonnet-5.5
  at: "2026-12-15T12:00:00Z"
sources:
  - id: src
    resource: /src/pachimud/extras/__init__.py
---
# Estensioni opzionali: convenzioni e elenco

**Scopo.** Ogni sistema opzionale vive in `src/pachimud/extras/<nome>/` e si accende con `extensions: [pachimud.extras.<nome>]` in `pachimud.yaml`; spenta, il gioco non ha comandi, tabelle attive, spec o campi YAML del sistema. Il nucleo non importa mai `pachimud.extras` (`tests/test_core_extras_boundary.py`). Il caricatore e' `extensions.py::load_extensions` (importa il modulo, poi chiama `register()` se c'e'; aggiunge `definitions_path` agli strati di contenuti dopo quelli di serie e prima di `definition_path`).[^src]

## Struttura di un pacchetto

| file | ruolo |
|---|---|
| `__init__.py` | docstring con cosa sparisce a estensione spenta; `definitions_path = Path(__file__).parent / "definitions"`; `register()` che importa i moduli (i decoratori registrano) e chiama `setup()` |
| `setup.py` | `setup()` idempotente (richiamabile dalla ricarica a caldo): registra con `pachimud.api` eventi, hook, `zone_file`, `gmcp_package`, `object_field`... |
| `models.py` | tabelle proprie su `pachimud.database.base.Base`; dichiarate con `model_module("pachimud.extras.<nome>.models")` |
| `service.py` | logica (di solito pura o con `srv` passato); `commands.py` i comandi; `schema.py` i modelli Pydantic dei YAML; `check.py` i controlli di `validate`; `specs.py` le `mob_special` che fanno qualcosa (una spec che marca soltanto e' in `definitions/tables/specs.yaml`) |
| `definitions/` | stessa struttura del nucleo: `locales/<it|en>/<nome>.yaml` e `locales/<lang>/commands/<gruppo>/*.yaml`, `commands/*.yaml`, `skills/`, contenuti |

## Regole comuni

- **Numeri di gioco in YAML**: prezzi, limiti e durate stanno in `definitions/tables/<nome>.yaml` dell'estensione, letti da `balance.py` con `api.game_settings`; in Python restano solo le costanti tecniche.
- **Solo `pachimud.api`** (`api.py`): `command`/`async_command`, `on_event` (`startup`, `second`, `hour`, `week`, `kill`, `enter`...), `zone_file`, `zone_loader`, `gmcp_package`, `object_field`, `mob_field`, `mob_special`, `trigger_condition`/`trigger_action`, `take_refusal`, `room_view`, `area_info`, `aggression_spare`, `pvp_allowed`, `death_rule`, `death_save`, `quit_blocker`, `spell_blocker`, `prompt_token`, `vitals_field`, `character_state`, `model_module`, `character_deleter`. Eccezioni oggi presenti: import diretti di moduli interni dai service (es. `pachimud.character.character`, `pachimud.fight.responsible`).
- **Stato per personaggio**: `character_state("<nome>", Modello)` con `Modello(CharacterExt, Base)` e `__tablename__ = "ext_<nome>"`; si usa come `ch.ext["<nome>"]` (mai `None`; riga creata ai default, scritta solo se cambia; `ON DELETE CASCADE`). Colonne JSON `data` con `rules.new_state()` per i sistemi complessi (market, challenge).
- **Tabelle non per personaggio** (clan, clanwar) con `model_module` + `character_deleter` per pulire alla cancellazione. `db init|upgrade|copy` vedono solo le estensioni accese.
- **Impostazioni**: `extension_settings: {<nome>: {...}}` (`config/schema/pachimud.py::PachimudConfig.extension_settings`), validate con un `Settings` Pydantic nell'estensione (oggi solo `clanwar/settings.py::load`). Le invasioni invece hanno la sezione core `invasions:` (`InvasionsConfig`).
- **Testi** solo nei cataloghi it+en dell'estensione (`locale check` li vede se accesa). Messaggi a piu' righe: `lines` e un solo `tell`.
- **Test**: `tests/test_extra_<nome>.py` (+ `test_extra_clan_commands.py`); il test "spenta" fa prima `registries.unregister_module("pachimud.extras.<nome>")`.
- **Schema completo e passi per estrarre un sistema**: `docs/estensioni-opzionali.md`; estendere da fuori: `docs/estendere.md`.

## Elenco delle estensioni

| estensione | in una riga | concetto |
|---|---|---|
| `bounty` | taglie e cacciatori di taglie: comandi `ransom`/`hunters`, spec `cacciatore_di_taglie`/`guarnigione`, tabella `ext_bounty` | `/modules/extra-bounty.md` |
| `challenge` | sfide 1 contro 1 con oggetto in palio (`challenge`/`sfida`), PKILL ammesso durante la sfida | `/modules/extra-challenge.md` |
| `clan` | clan: livelli sociale/militare, diario, gloria, elezione dei Capiclan, canali; tabelle `clan*` | `/modules/extra-clan.md` |
| `clanwar` | guerre fra clan (richiede `clan`), tabella `clan_war`, `extension_settings.clanwar` | `/features/clanwar.md` |
| `favor` | divinita' e favore divino (`devote`/`tribute`/`invoke`), spec `altare`, tabella `ext_favor` | `/features/favor.md` |
| `invasion` | invasioni di zona giornaliere, scalpi, mastro fabbro, GMCP `Invasion.Info` | `/modules/extra-invasion.md`, `/features/invasions.md` |
| `casino` | casa da gioco: slot machine e jackpot, spec di stanza `casa_da_gioco` | `/modules/extra-casino.md` |
| `dragonlore` | consapevolezza del drago, resistenza ai soffi, tabella `ext_dragonlore` | `/modules/extra-dragonlore.md` |
| `expedition` | spedizioni di clan con scalpi (richiede `clan`) | `/modules/extra-expedition.md` |
| `gather` | raccolta di materie prime da `gather*.yaml` | `/modules/extra-gather.md` |
| `joust` | giostre di clan N contro N in arena (richiede `clan`), nessuna tabella | `/features/joust.md` |
| `market` | mercato: ruoli, raccolta, produzione, bancarella, inserzioni, licenza di Mercante | `/modules/extra-market.md` |
| `maze` | labirinti generati a runtime da `mazes*.yaml`, azioni trigger `mpgenerate`/`mpdestroy`/`mpclean`, niente tabelle | `/features/mazes.md` |
| `mercenary` | mercenari assoldabili (`hire`/`dismiss`), spec `agente_mercenari`, stato in `Mob.ext` | `/features/mercenaries.md` |
| `psionic` | classe Psionico, poteri mentali (`mind`) e abilita' | `/modules/extra-psionic.md` |
| `necromancer` | classe Necromante e anime (`ext_necromancer`, prompt `%z`, GMCP `an`/`an_max`) | `/modules/extra-necromancer.md` |
| `runes` | rune e oggetti runati (`runes`, `runed`, `sacrifice`, `giverunes`, `runeobject`), `ext_runes` | `/modules/extra-runes.md` |
| `wild` | wilderness a celle su richiesta (`wild*.yaml`), comandi `location`/`surroundings`, GMCP `Wild.Info` | `/modules/extra-wild.md` |

## Anomalie note
- Il docstring di `challenge/__init__.py` dice che lo stato e' "nella colonna `duel` della tabella dei personaggi (nessuna tabella propria)", ma `register()` usa `ext_challenge`: e' il codice a valere.

[^src]: extras/__init__.py, extensions.py, api.py, database/ext_state.py, docs/estensioni-opzionali.md, `__init__.py` di tutte le estensioni, clanwar/settings.py
