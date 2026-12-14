# La wilderness

## Come e' fatta

Fra le aree di gioco c'e' la «wild»: una mappa in grafica ascii dove ci si muove nelle quattro direzioni cardinali e in diagonale; la propria posizione
e' una `X`, le aree di gioco sono `@`, gli altri simboli sono il terreno (`:` sentiero, `*` foresta, `^` montagna o collina...).

Ogni cella e' una stanza con un suo vnum, ma un blocco di 50 x 50 celle non crea 2.500 stanze: `ZoneManager.rooms` e' un `RoomDict`
(`pachimud/wild/blocks.py`) che crea la cella al primo accesso (`rooms[v]`, `rooms.get(v)`, `v in rooms`) e la tiene in memoria. All'avvio
della zona esistono solo le celle d'ingresso.

Il vnum di una cella e' `blocco * 100000 + x * 100 + y`: `x` cresce da ovest a est, `y` da nord a sud.

## Contenuto: `wild*.yaml`

Un file `wild*.yaml` nella cartella di una **zona** (che deve avere `bottom_vnum`/`top_vnum` attorno ai vnum del blocco; esempio:
`examples/wild/zones/RavnFjordWild/`, non nel mondo: va aggiunta come strato). Estensione `pachimud.extras.wild`; schema: `pachimud json-schema --cfg-path pachimud.yaml` (`wild.json`).

```yaml
blocks:
  - block: 25                    # vnum 2500000 + x*100 + y
    name: Le lande di Ravnfjord
    terrains:                    # simbolo (un carattere) -> terreno; `@`, `X` e lo spazio sono riservati
      ":": {name: Un sentiero battuto, description: ..., sector_type: FIELD, flags: []}
      "*": {name: Una foresta di abeti, sector_type: FOREST}
    rows:                        # una riga per y (la prima e' a nord), tutte lunghe uguali, al massimo 50 x 50
      - "..:.."
    neighbors: {EAST: 26}        # blocchi contigui, per lato (l'altro blocco dichiara WEST: 25)
    links:                       # gli ingressi: la cella e' un'area di gioco (`@`)
      - {x: 2, y: 9, direction: SOUTH, target_vnum: 400018, description: ...}
```

Dalla stanza normale si entra con un'uscita il cui `target_vnum` e' il vnum della cella (in `RavnFjord`: la stanza 400018, a nord, verso
`2500209`). Il costo di movimento e le regole di acqua e aria vengono dal `sector_type` della cella (`command/movement.py`).

`uv run pachimud validate` controlla: `wild-duplicate`, `wild-range`, `wild-vnum-collision`, `wild-flag-unknown`, `wild-link-target-missing`
`wild-neighbor-missing`, `wild-spawn-mob-missing` (errori); `wild-link-no-return`, `wild-neighbor-one-way`, `wild-no-links` (avvisi); le uscite verso le celle non danno `exit-target-missing`.

## Muoversi

- Oltre a nord, est, sud e ovest, fra le celle ci sono le diagonali: `ne`, `nw` (`no`), `se`, `sw` (`so`), o `nordest`,
  `northwest`... Fuori dalla wild non portano da nessuna parte, e i mob non le usano.
- Con `neighbors` il bordo di un blocco continua nella cella di fronte del blocco contiguo, e la mappa lo mostra.
- Il settore `ROAD` (strada) costa come la citta': per i sentieri.

## I mob nelle celle

Due modi, insieme se serve:

- **reset fissi**: un `reset*.yaml` nella zona della wild, con il vnum di una cella come stanza;
- **a caso per terreno**: ogni ora-mud tornano quelli che mancano, fino a `max` per blocco, in celle a caso di quel terreno.

```yaml
    terrains:
      "*": {name: Una foresta di abeti, sector_type: FOREST, spawns: [{mob: 400001, max: 5}]}
```

Il flag di mob `STAY_SECTOR` tiene un mob sul suo tipo di terreno (vale ovunque, non solo nella wild).

## Senza grafica

`imposto senzagrafica si` (per chi usa uno screen reader): al posto della mappa la posizione e i dintorni a parole, e un avviso
entrando e uscendo dalla wilderness.

## Cosa si vede e i comandi

- Muovendosi in wild si vede il nome della cella e la mappa attorno alla `X` (13 x 7 celle, 25 x 13 con l'obiettivo AVVENTURIERO completato);
  la descrizione compare con `guarda`.
- `area lista` (nome, autore, livello di ogni zona) e `area info` (zona o wilderness, livello previsto, modalita' di reset, lingua dei mob,
  autore): `area` e' un comando del nucleo (`command/area.py`); la wild vi si aggancia con `area_info` e in wilderness risponde col nome del blocco.
- `posizione` (`location`): blocco e coordinate; `dintorni` (`surroundings`): terreno nelle quattro direzioni e aree di gioco in vista.
- `cavalcatura chiamo` funziona anche in wild (`docs/cavalcature.md`).
- GMCP `Wild.Info` (`stanza_in_wild`, `settore`, `numero`) per il client grafico italiano (`docs/gmcp.md`).

## Non fatto

- **Ingressi dalle zone**: le coordinate sono scritte nel YAML, non le inserisce un Immortale in gioco.
- `Wild.Info`: `settore` e `numero` vengono da «settori 5 x 5 di lato 10, `numero` 1-100».
