---
type: Module
title: Negozi e negozianti
description: "Un mob con shop: nel YAML e' un negoziante; prezzi col Carisma, orari in ora mud, scorte, handler Python; in src/pachimud/shop/"
tags: [shop, economy, mob]
status: stable
generated:
  by: claude-code/sonnet-5.5
  at: "2026-12-15T12:00:00Z"
sources:
  - id: src
    resource: /src/pachimud/shop/keeper.py
---
# Negozi e negozianti

**Scopo**: logica di compravendita (`list`, `value`, `buy`, `sell`) dei mob con il campo `shop:`. I comandi veri stanno in `command/shop.py` (e `command/tavern.py` per le locande), che chiamano le funzioni di questo pacchetto.[^src]

## File chiave
| file | ruolo | simboli |
|---|---|---|
| `shop/schema.py` | campo `shop:` del mob (Pydantic) | `ShopProto`, `MESSAGE_KEYS`, `span_minutes` |
| `shop/keeper.py` | logica del negoziante | `shop_of`, `keeper_in_room`, `buy_price`, `sell_price`, `ensure_stock`, `closed_reason`, `is_ok`, `trade_with`, `producing`, `find_item`, `parse_bunch`, `shopping_list/value/buy/sell` (`list` manda anche `Shop.List` via `server/gmcp/items.py`), `text/say/tell`, `react_no_money`, `balance.shop.max_bunch` (9) |
| `shop/handlers.py` | hook Python per negozi speciali | `@shop_handler(name)`, `unregister_shop_handler`, `resolve_handler(ref)` |
| `shop/__init__.py` | riesporta `ShopProto`, `resolve_handler`, `shop_handler` e contiene un esempio YAML nella docstring | |

## `ShopProto` (campi)
`produces` (vnum sempre disponibili, max 5), `trades` (tipi `ObjectType` che compra, validati con `validate_enum_name`, max 5), `profit_buy`, `profit_sell`, `room`, orari `open1/close1/open2/close2` (28 = sempre aperto) oppure `hours: ["hh:mm-hh:mm", ...]` (max 2 fasce, passano la mezzanotte; se presenti sostituiscono i quattro numeri), `inventory_closed`, `no_money_reaction` (`puke|grin|none`), `attacked_reaction` (`warn|insult|none`), `messages` (per chiave di `MESSAGE_KEYS` e lingua, con `{player}`, `{coins}`), `handler`.

## Flussi e invarianti
- **Chi e' negoziante**: `Mob.shop` (copia profonda del prototipo, `Mob.from_proto`); `shop_id` e' un campo a parte del prototipo. `keeper_in_room(ch, in_shop_room=True)`: il primo mob con `shop` nella stanza; se `shop.room` e' impostata conta solo in quella stanza (`False` per `value` ecc. che non la richiedono).
- **Prezzi**: `buy_price = num * (cost*profit_buy - reaction)`, `sell_price = cost*profit_sell + reaction`, con `reaction = tables(ch).shop_reaction(charisma)*cost/100` (troncata verso zero come in C). Tabella nel catalogo (`config/tables.py`).
- **Scorte**: `ensure_stock` aggiunge all'inventario del negoziante un pezzo per ogni `produces` mancante, prima di ogni `buy`/`list`; un acquisto di un `producing` crea un'istanza nuova (`object_manager.get_new_instance`), altrimenti toglie il pezzo dall'inventario. Cio' che i giocatori vendono resta nell'inventario del mob finche' vive, non e' salvato.
- **Apertura**: `is_ok` = `closed_reason(shop, hour, minute)` (motivi `inventory`, `not_yet`, `break`, `closed`; dice `closed_<motivo>`) e il negoziante deve vedere chi compra (`can_see`, altrimenti `cannot_see`). `_hour` usa `srv.game_time()` e `cfg.time_epoch`/`secs_per_mud_hour` per il minuto; senza orologio vale 12:00.
- **`buy`**: `[N*]nome` fino a `balance.shop.max_bunch`; controlli in ordine: handler, scorta, `is_ok`, oggetto trovato (`find_item`, `2.spada`), `cost <= 0` (lo toglie), soldi (immortali pagano 0), barbaro che rifiuta (`barbarian_refuses`), numero e peso trasportabili.
- **Handler**: `_handled(keeper, ch, action, words)` chiama l'handler per primo in ogni azione (`buy|sell|list|value`); se ritorna vero il negozio standard non fa nulla. `resolve_handler` accetta un nome registrato o `pacchetto.modulo:funzione`; sconosciuto -> warning e `None`.
- **Testi**: `text`/`say`/`tell` usano `shop.messages` per lingua del giocatore, altrimenti il catalogo locale `commands.shop.*`.

## Punti di estensione
`@shop_handler("nome")` o riferimento `modulo:funzione` nel campo `handler`; `messages` per negozio; mercati/botteghe di estensioni (da verificare in `extras/`).

## Persistenza
Nessuna: scorte nel mob (memoria); soldi del negoziante in `Mob.gold`.

## Test
`tests/test_shop.py`, `tests/test_values_shop.py`.

## Collegamenti
`/modules/mob.md`, `/modules/object.md`, `/modules/command-core.md`, `/modules/weather.md` (ora di gioco); `docs/contenuti.md`.

[^src]: shop/__init__.py, schema.py, keeper.py, handlers.py; command/shop.py, command/tavern.py (chiamanti)
