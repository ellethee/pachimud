---
type: Module
title: Estensione runes (rune e oggetti runati)
description: "Rune come punti merito, oggetti runati personali, sacrifice, runemount; src/pachimud/extras/runes/."
tags: [extra, runes, oggetti]
status: stable
generated:
  by: claude-code/sonnet-5.5
  at: "2026-12-15T12:00:00Z"
sources:
  - id: src
    resource: /src/pachimud/extras/runes
---
# Estensione runes (rune e oggetti runati)

**Scopo.** Le rune sono punti di merito assegnati dagli Immortali; si spendono per runare oggetti (resi personali: solo il proprietario li usa) e per potenziare la cavalcatura personale. Il listino rune e' online e non nel manuale: gli Immortali assegnano e runano a mano. Si attiva con `extensions: [pachimud.extras.runes]`; spenta i comandi non esistono. Non implementati: `modifico` (colori), indistruttibilita' dal Fato, `recupero corpo`.

## File chiave (`src/pachimud/extras/runes/`)
| file | ruolo | simboli |
|---|---|---|
| `__init__.py` | `register()`: commands + `character_state("runes", RunesState)` + `model_module` | `register`, `definitions_path` |
| `service.py` | regole | `all_objects` (inventario, equip, `safe_box`, contenitori ricorsivi), `runed_objects` (`is_runed` e `owner == nome`), `rune_block` (chiave d'errore), `rune_object` (imposta `state.runed`, `state.owner`) |
| `commands.py` | comandi | `runes` (`rune`), `runed` (`runati`), `sacrifice` (`sacrifico`), `giverunes` (async, `min_level: 59` in `commands/runes.yaml`), `runeobject` (`min_level: 59`), `runemount` (`runacavalcatura`, async) |
| `models.py` | persistenza | `RunesState` |
| `definitions/locales/{it,en}/commands/runes/runes.yaml` | testi `commands.runes.*` | |

## Flussi e invarianti
- `rune_block` restituisce: `no_runes` (extra `NO_RUNES`), `rare` (`proto.rarity != "common"`), `runed`, `reforged`, `clan` (`CLAN_ONLY` o `proto.clan_id`), `reward` (`state["reward"]`); `None` se runabile. I messaggi sono `commands.runes.errors.<chiave>`.
- Resta nel nucleo il segno `state["runed"]`/`state["owner"]` (`Object.is_runed`, `character/equipment.py`: `owner_refuses`, `clan_refuses`; i mob non raccolgono oggetti runati).
- `sacrifice`: cerca in inventario poi a terra (`common.helpers.target.find_item`), rifiuta se `owner_refuses`/`clan_refuses`, o `no_drop` se non immortale; rimuove l'oggetto.
- `giverunes`: somma con `character.character.cap_counter` (colonna 32 bit), poi `target.save_instance()`.
- `runemount`: consuma 1 rune e aggiorna il record in `pachimud.mount.personal` (`active_record`, `stable_of`, `apply_bonuses`); campi `runes`, `rune_hp`, `rune_mv` del record, tetto `max_runes` della scheda di stalla. Vedi `/features/mounts.md`.

## Persistenza
Tabella `ext_runes` (`RunesState`): colonna `runes` int (default 0); riga solo per chi ne ha mai avute; accesso `ext_of(ch, "runes")` / `ch.ext["runes"]`.

## Test
`tests/test_extra_runes.py` (regole runabilita', proprietario, comandi, sacrificio, giverunes, spenta, runemount).

## Collegamenti
`/features/mounts.md`, `/modules/character.md`, `/modules/object.md`; `docs/estensioni-opzionali.md`.

[^src]: letti `extras/runes/{__init__,service,commands,models}.py`, locale it.
