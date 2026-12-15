---
type: Module
title: "Estensione market"
description: "Mercato: ruoli, punti, raccolta, produzione, bancarella, inserzioni, licenza di Mercante; in src/pachimud/extras/market"
tags: [extras,market]
status: stable
generated:
  by: claude-code/sonnet-5.5
  at: "2026-12-15T12:00:00Z"
sources:
  - id: src
    resource: /src/pachimud/extras/market/__init__.py
---
# Estensione market

**Scopo.** Il mercato (manuale 8.5): dal livello 6 un personaggio ha un ruolo (1-8), raccoglie materie prime, le trasforma con ricette, tiene una bancarella, pubblica inserzioni e compravende con altri giocatori; il Mercante (ruolo 8) ha una licenza a tempo. Attivare con `extensions: [pachimud.extras.market]`; convenzioni: `/modules/extras-overview.md`.[^src]

## File chiave

| file | ruolo | simboli |
|---|---|---|
| `__init__.py` | `register()`: `character_state("market", MarketState)`, `model_module`, `setup()` | |
| `setup.py` | `object_field("market", MarketProto)` e `@take_refusal raw_material` | |
| `schema.py` | campo YAML `market:` di un oggetto (`proto.ext["market"]`) | `MarketProto`: `role` (1-8), `ingredients` {vnum: quantita'}, `points`; `extra="forbid"` |
| `rules.py` | regole pure su un dict (nessun DB/server) | `ROLES`, `MIN_LEVEL`=6, `MERCHANT`=8, `STALL_LIMIT`=25, `LICENCE_DAYS`=15, `LICENCE_TRANSACTIONS`=5, `KEEP_LIMIT`=5, `BOARD_HOURS`=4, `PRESTIGE`, `recipe`, `category`, `new_state`, `state_of`, `role_of`, `next_role`, `licence_suspended`, `refresh_licence`, `gain` |
| `service.py` | operazioni sul personaggio e bacheca | `market_of`, `role`, `stall`, `put_stall`, `make_object`, `access`, `collect`, `missing`, `produce`, `donate`, `keep`, `post`, `trade`, `board_of`; dataclass `Listing`, `Board` |
| `commands.py` | comando unico `market` (`mercato`, `async_command`) con tabella `ACTIONS` parola->azione e `ACTION_HANDLERS` | azioni: `collect`/`raccolgo`, `produce`/`produco`, `buy`/`compro`, `sell`/`vendo`, `accept`/`accetto`, `listings`/`inserzioni`, `donate`/`dono`, `keep`/`trattengo`, `stall`/`bancarella`, `who`/`chi`, `stats`/`statistiche`, `ranking`/`classifica` |
| `models.py` | `MarketState` (`ext_market`, colonna JSON `data`, default `rules.new_state()`) | |
| `definitions/locales/{it,en}/commands/market/market.yaml`, `.../actions/market_take.yaml` | testi; `take.player.market_raw` e' il rifiuto di `take` | |

## Flussi e invarianti
- **Stato**: `ch.ext["market"].data` = `{points, prestige, best, stall (lista oggetti JSON), traded, kept, licence (ISO), stats{collected,produced,bought,sold}}`; `rules.state_of` completa i campi mancanti.
- **Ruolo**: `role_of(level, points)` sulla tabella `ROLES` (livello minimo, punti mercato); sotto il livello 6 vale 0.
- **Luogo**: le azioni di `NEEDS_STALLS` (`produce`, `buy`, `sell`, `accept`, `listings`, `donate`, `keep`) si fanno solo in stanze col flag nucleo `MARKET_STALLS` (`_in_stalls`); `collect` raccoglie dal pavimento. `service.access` controlla ruolo/licenza (licenza scaduta senza 5 transazioni = sospesa, `licence_suspended`).
- **Raccolta**: dal livello 6 una materia prima a terra non si prende con `take` (`take_refusal` -> chiave `market_raw`): serve `mercato raccolgo`. Tipi oggetto del nucleo coinvolti: `RAW_MATERIAL`, `PROCESSED_MATERIAL`, `CRAFTED`, `MERCHANT`; un oggetto di altro tipo con campo `market:` e' un finito da mercante (`rules.category`).
- **Produzione**: `produce` consuma `ingredients` dalla bancarella (`missing` elenca cio' che manca) e `gain(..., "produce", points)`.
- **Inserzioni**: `Board` e' in memoria sul server (`srv.market_board`), si azzera ogni 4 ore reali (`Board.current`); `trade` e' la compravendita fra due connessi (entrambi salvati: i comandi usano `_save`).
- **Licenza** (`refresh_licence`): all'apertura del Mercante parte il periodo; alla scadenza con >=5 transazioni prestigio/traded/kept ripartono e `best` registra il massimo (albo d'oro).
- Valori di prestigio sono "nostri" (`shortcut:` in `rules.PRESTIGE`): una compravendita vale piu' di una produzione.

## Persistenza
`ext_market` (una riga per personaggio che ha usato il sistema). Nessuna tabella propria per le inserzioni (solo memoria).

## Test
`tests/test_extra_market.py`.

## Collegamenti
`/modules/extras-overview.md`, `/modules/object.md`, `/modules/character.md`, `docs/estensioni-opzionali.md`.

[^src]: extras/market/{__init__,setup,models,schema,rules,service,commands}.py e locali it
