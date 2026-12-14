"""Negozi: un mob con il campo `shop:` nel suo YAML e' un negoziante.

Esempio (`mobs.yaml`)::

    - vnum: 3001
      keywords: negoziante
      ...
      gold: 20000                       # i soldi che il negoziante ha in cassa
      shop:
        produces: [3010, 3011]          # oggetti sempre disponibili
        trades: [WEAPON, ARMOR]         # tipi di oggetto che compra (`type[]`)
        profit_buy: 1.1                 # quanto fa pagare (moltiplicatore del costo)
        profit_sell: 0.3                # quanto paga (moltiplicatore del costo)
        room: 3009                      # la stanza del negozio (senza: dove si trova il negoziante)
        open1: 0                        # orari: aperto da open1 a close1 e da open2 a close2 (ore di gioco)
        close1: 28                      # 28 = sempre aperto
        messages:                       # testi propri (placeholder {player} e {coins}); i mancanti sono quelli di serie
          no_such_item1: {it: "{player}, non ho questo.", en: "{player}, I don't have that."}

Gli oggetti che i giocatori vendono restano nell'inventario del negoziante finche' il mob resta in vita (non si
salvano). Un'estensione puo' decidere al posto del negozio con `handler:` (`pacchetto.modulo:funzione` o un nome registrato
con `@shop_handler`)."""

from pachimud.shop.handlers import resolve_handler, shop_handler
from pachimud.shop.schema import ShopProto

__all__ = ["ShopProto", "resolve_handler", "shop_handler"]
