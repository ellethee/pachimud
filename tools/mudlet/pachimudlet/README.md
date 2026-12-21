# PachiMudLet

Pacchetto di [Mudlet](https://www.mudlet.org/) per i giochi basati su PachiMud. Usa solo i pacchetti GMCP che il server manda a
qualsiasi client (`Char.Vitals`, `Char.Status`, `Room.Info`: vedi `docs/gmcp.md`; la mappa usa i nomi `num`, `area`, `environment`), quindi funziona con ogni mondo, senza il client
grafico italiano.

## Cosa fa

- **Barra in alto** con punti ferita, mana e movimento (tre barre), una riga col personaggio (nome, livello, monete, esperienza e quanta
  ne manca al livello) e una riga con la stanza (nome, numero, zona, uscite).
- **Mappa automatica**: ogni stanza visitata entra nella mappa di Mudlet, con le uscite e il terreno. Una stanza nuova si mette accanto a
  quella da cui arrivi, nella direzione dell'uscita presa; ogni zona e' un'area della mappa.

## Installazione

```bash
uv run python tools/mudlet/pachimudlet/build.py        # scrive tools/mudlet/pachimudlet/dist/PachiMudLet.mpackage
```

In Mudlet: *Toolbox -> Package Manager -> Install* e scegli `PachiMudLet.mpackage`. Si installa anche a gioco gia' aperto: la barra si
riempie subito con quello che il server ha mandato. Per toglierlo, *Package Manager -> Uninstall*.

Serve Mudlet 4.14 o piu' recente. Mudlet chiede da solo `Char` e `Room` al server; se hai tolto il GMCP dalle impostazioni del profilo,
rimettilo (*Settings -> Game protocols -> Enable GMCP*).

## Limiti

- Un profilo di Mudlet = un gioco: la mappa usa il numero della stanza (`vnum`) come numero di stanza, e due mondi diversi nello stesso
  profilo si sovrappongono.
- Le stanze non hanno posizione dal server: due stanze possono finire alle stesse coordinate (labirinti, uscite che non tornano
  indietro); si sistemano con l'editor della mappa di Mudlet. Arrivando da un'altra zona o per teletrasporto la stanza parte da (0, 0, 0)
  della sua area.
- Solo le sei direzioni di PachiMud (n, e, s, w, u, d). Niente porte, niente colori per terreno.
- Non fa ancora: inventario, equipaggiamento, effetti attivi, gruppo, chat, orario e meteo (esistono nel GMCP del client italiano, vedi
  `docs/gmcp.md`, ma si chiedono con pacchetti che attivano il formato italiano).

## Sviluppo

I sorgenti sono in `lua/NN-nome.lua` (si caricano in ordine di numero); `build.py` li mette nell'XML di Mudlet: l'XML non si scrive a mano.

- `10-logic.lua`: formati dei testi, direzioni e coordinate; nessuna chiamata a Mudlet.
- `20-mapper.lua`: mappa da `gmcp.Room.Info`.
- `30-ui.lua`: barra e righe (Geyser).

Prove: `lua5.1 tests/run.lua` (dalla cartella del pacchetto) usa un Mudlet finto; `uv run pytest tests/test_mudlet_package.py` costruisce
il pacchetto, controlla l'XML e la sintassi e lancia le stesse prove (salta se `lua` non c'e').

**Non e' ancora stato provato dentro Mudlet**: le prove usano un Mudlet finto, quindi l'aspetto delle barre e l'importazione dell'XML
vanno guardati a mano.
