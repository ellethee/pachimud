# PachiMudLet

Pacchetto di [Mudlet](https://www.mudlet.org/) per i giochi basati su PachiMud. Usa solo i pacchetti GMCP generici che il server manda a
qualsiasi client (`Char.Vitals`, `Char.Status`, `Room.Info`, `Char.Items`, `Char.Equipment`, `Char.Effects`, `Group.List`: vedi `docs/gmcp.md`;
la mappa usa i nomi `num`, `area`, `environment`), quindi funziona con ogni mondo.

## Cosa fa

- **Barre sopra la riga di comando** con punti ferita, mana e movimento (tre barre), una riga col personaggio (nome, livello, monete,
  esperienza e quanta ne manca al livello) e una riga con la stanza (nome, numero, zona, uscite). Stanno in un contenitore spostabile di Mudlet:
  si trascina dal bordo, col tasto destro si aggancia a un altro bordo, si blocca o si riduce, e Mudlet ricorda la posizione. Agganciate in basso
  si fermano prima dei pannelli a destra (come quelli dell'interfaccia di serie).
- **Mappa automatica**: ogni stanza visitata entra nella mappa di Mudlet, con le uscite e il terreno. Una stanza nuova si mette accanto a
  quella da cui arrivi, nella direzione dell'uscita presa; ogni zona e' un'area della mappa. Un profilo ha un solo widget della mappa: se c'e' l'interfaccia di serie di Mudlet (`mudlet-base-ui`)
  la mappa si vede nella sua sezione MAP, altrimenti il pacchetto apre il suo widget. Il pacchetto toglie il mapper generico di Mudlet (quello con `start mapping`, installato di serie in ogni
  profilo): non serve e, alla prima apertura della mappa senza un prompt riconosciuto, scriverebbe «Prompt not auto-detected» e manderebbe `look`.
  Se un profilo lo rimette, viene tolto di nuovo all'installazione del pacchetto.
- **Compatibilita'**: l'ultimo `mudlet-base-ui` chiama `Geyser.Label:setAccessibleName` e `:setAccessibleRole`, che Mudlet 5.0.1 non ha (errore nella console degli
  errori, barre di serie ferme a un blocco verde). Dove mancano, il pacchetto le definisce vuote (`lua/05-compat.lua`); dove ci sono non le tocca.
- **Finestra "PachiMudLet"** (si aggancia a destra, si sposta con il mouse) con quattro sezioni: gruppo (`*` il capo, `(away)` chi e' in un'altra
  stanza), effetti attivi (`!` quello che sta per finire), equipaggiamento (solo gli slot occupati) e inventario (con la condizione di armi
  e armature). Una sezione vuota non compare. Il pannello chiede da solo al server i pacchetti che gli servono (`Core.Supports.Add`) e li
  richiede quando il GMCP si riattiva. I nomi sono quelli nella lingua del giocatore; i titoli delle sezioni sono in inglese.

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
- Non fa ancora: chat (`Comm.Channel.Text`), orario e meteo (`World.Clock`, `World.Sky`), persone nella stanza (`Room.Players`), combattimento
  (`Combat.Status`, `Combat.Share`), abilita' (`Char.Skills`) e contenuto dei contenitori: i pacchetti ci sono, il pacchetto Mudlet non li usa ancora.
- Dell'inventario mostra solo `inv` (cio' che si porta), non gli oggetti a terra.

## Sviluppo

I sorgenti sono in `lua/NN-nome.lua` (si caricano in ordine di numero); `build.py` li mette nell'XML di Mudlet: l'XML non si scrive a mano.

- `10-logic.lua`: formati dei testi, direzioni e coordinate; nessuna chiamata a Mudlet.
- `15-lists.lua`: le liste del GMCP (`List`/`Add`/`Update`/`Remove` applicati in ordine, perche' Mudlet tiene solo l'ultimo messaggio di ogni
  tipo) e le righe del pannello; logica pura.
- `20-mapper.lua`: mappa da `gmcp.Room.Info`.
- `30-ui.lua`: barra e righe (Geyser).
- `40-panel.lua`: finestra con gruppo, effetti, equipaggiamento e inventario; chiede i pacchetti al server.

Prove: `lua5.1 tests/run.lua` (dalla cartella del pacchetto) usa un Mudlet finto; `uv run pytest tests/test_mudlet_package.py` costruisce
il pacchetto, controlla l'XML e la sintassi e lancia le stesse prove (salta se `lua` non c'e').

**Non e' ancora stato provato dentro Mudlet**: le prove usano un Mudlet finto, quindi l'aspetto delle barre e della finestra, l'importazione dell'XML
e le funzioni di Mudlet usate dal pannello (`openUserWindow` con aggancio a destra, `hideWindow`, `sysProtocolEnabled`) vanno guardati a mano.
