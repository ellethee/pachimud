# GMCP

Codice in `src/pachimud/server/gmcp/`. Il server offre sempre GMCP (`Core.Hello`, `Core.Supports.Set/Add/Remove` dal client).

## Pacchetti di PachiMud (per ogni client)

Si inviano solo se il client li ha chiesti con `Core.Supports.*` (chi chiede `Char` riceve `Char.Vitals` e `Char.Status`).

| Pacchetto | Campi | Quando |
|---|---|---|
| `Room.Info` | `num, name, area, environment, details, exits, doors` | a ogni `show_room` (ingresso, movimento, `look`) |
| `Char.Vitals` | `hp, maxhp, mp, maxmp, mvs, maxmvs` | ogni tick e all'ingresso |
| `Char.Status` | `name, level, max_level, gold, xp, next_xp, position, alignment, armor_class, hitroll, damroll, hunger, thirst, drunk` | all'ingresso |
| `Core.Goodbye` | una frase nella lingua del giocatore (stringa, come nello standard IRE) | subito prima di chiudere la connessione, per `quit`, `rent`, disconnessione, `purge` e arresto (sempre, `Core.*`) |
| `Core.Ping` | senza corpo | risposta a un `Core.Ping` del client (che puo' mandare un numero: il ritardo medio) |
| `Core.KeepAlive` | dal client | si accetta; i byte ricevuti azzerano gia' il timeout di inattivita' |

I nomi di `Room.Info` sono quelli dei MUD IRE (`num`, `area`, `environment`, `details`), che il mapper di Mudlet capisce. `exits` ha le lettere
`n e s w u d` e il numero della stanza di arrivo; le porte segrete chiuse non compaiono (come nel testo della stanza). `doors` dice `open`,
`closed` o `locked` solo per le uscite che hanno una porta. `details` sono i flag della stanza in minuscolo (`indoors`, `dark`...). In
`Char.Status`: `position` e' la postura in minuscolo (`standing`, `sitting`, `resting`, `sleeping`, `fighting`, `mounted`...); `armor_class`
scende con le armature (100 = nudo); `hunger`, `thirst` e `drunk` sono i valori grezzi (-1 = la condizione non cambia mai).

Ogni pacchetto di stato risponde a `<Pacchetto>.Get` (`Char.Vitals.Get`, `Char.Status.Get`, `Room.Info.Get`): rimanda lo stato anche se il
client non l'ha chiesto con `Core.Supports`, e non fa riconoscere il client italiano.

Per Mudlet c'e' un pacchetto pronto che usa solo questi tre pacchetti: `tools/mudlet/pachimudlet/` (README nella cartella).

## Client grafico italiano (nomi italiani)

Il client si riconosce (`Player.gmcp_italian`) quando:

- chiede con `Core.Supports.Set/Add` un pacchetto che solo lui usa (`Char.Base`, `Char.Affects`, `Char.Eq`, `Char.Inv`, `Char.Groups`,
  `Char.Dpm`, `Char.Death`, `Char.Sri`, `Char.Stats`, `Char.Look`, `Room.Chars`, `Room.Objs`, `Shop.Objs`, `MP`, `Config.Layout`,
  `Clan.War`, `Clan.Joust`, `World.Time`, `World.Weather`);
- manda una richiesta `Char.Affects.Get`, `Char.Eq.GetAll`, `Char.Eq.Get {posizione}`, `World.Time.Get`,
  `World.Weather.Get`, `Invasion.Info.Get`, `Char.Sri.Get`, `Char.Stats.Get`, `Room.Chars.Get`, `Room.Objs.Get` o `Config.Layout.Get`
  (rimandano lo stato corrente) oppure `Config.Layout.Set`.

Da allora riceve anche i pacchetti sotto, **senza bisogno di `Core.Supports`**; gli altri client non vedono nulla di piu'.
`Char.Vitals`, `Char.Status` e `Room.Info` restano un pacchetto solo con i campi di PachiMud piu' quelli italiani (nessun duplicato).

Un ticker (`Ticker.gmcp`, ogni secondo, `server/tick.py`) confronta lo stato di ogni giocatore con il client italiano con l'ultimo inviato
(`Player.gmcp_sent`) e manda solo cio' che e' cambiato: vitali, stato, stanza, ora, meteo, inventario, equipaggiamento, effetti, gruppo.
`Char.Death` si invia subito dalla morte (`Creature.die`); il danno per `Char.Dpm` si somma in `fight.combat.damage`.

| Pacchetto | Campi | Note |
|---|---|---|
| `Char.Vitals` | `pf, pf_max, mn, mn_max, mv, mv_max, an, an_max` (numeri) | `an` (anime del Necromante) sempre 0: PachiMud non ha il Necromante |
| `Char.Status` | `livello_max, allineamento, monete, esperienza, b_colpire, b_danno, armatura, r_danno, lingua_attiva, posta` | `monete` ed `esperienza` sono stringhe col punto delle migliaia (`"164.448"`); `r_danno` sempre `nessuna` (PachiMud non ha riduzione del danno); `posta` sempre 0 |
| `Char.Base` | `nome, razza, classe` | |
| `World.Time` | `ora, giorno, mese, anno` | `ora` e' una parola (notte, alba, mattina, pomeriggio, sera); giorno e mese da 1 (mese fino a 17) |
| `World.Weather` | `meteo` | 0 limpido, 1 nuvole, 2 pioggia, 3 fulmini |
| `Room.Info` | in piu' `znum` | numero (vnum) della zona (oltre ai campi generici, vedi sopra) |
| `Char.Affects` | `id, azione, nome` | evento singolo: 1 attivo, 2 in scadenza (ultimo tick, una volta), 3 scaduto o tolto; `nome` minuscolo, senza accenti (nome italiano della magia); `id` e' un numero stabile ricavato dall'effetto (PachiMud non ha id numerici). Non viene rimandato a ogni tick |
| `Char.Eq` | `azione, posizione, oggetto, danneggiamento, usura, riforgiato, runato, trattato, tipo` | `azione` 1 indossato, 2 tolto; `posizione` = nome dello slot. `usura` (`perfetto`, `leggera`, `media`, `grave`) e `danneggiamento` (`eccellenti`, `buoni`, `scarsi`, `rotti`) vengono dalla perdita dell'oggetto (un'arma ha perso facce del dado, un'armatura punti di CA: meno di un terzo, meno di due terzi, oltre); `riforgiato`, `runato`, `trattato` sono `si`/`no` dai flag dell'oggetto. Si rimanda un `Char.Eq` anche quando cambia uno di questi dettagli di un oggetto gia' indossato |
| `Char.Inv` | array `{oggetto, tipo, posizione}` | un oggetto per riga (il client conta i doppioni); `posizione` e' dove si indossa (1 dito, 3 collo, 5 corpo, 6 testa, 7 gambe, 8 piedi, 9 mani, 10 braccia, 11 scudo, 12 avvolto, 13 vita, 14 polso, 18 schiena, 19 orecchio, 21 occhi), -1 se non si indossa: il client ne sceglie l'icona |
| `Char.Stats` | `for, f_agg, int, sag, des, cos, car` | i sei punteggi; `f_agg` (forza eccezionale) sempre 0, PachiMud non la ha |
| `Room.Objs` | array `{oggetto, tipo, posizione}` | gli oggetti a terra che si vedono, come `Char.Inv`; si invia prima del testo della stanza (a ogni `show_room`) e quando cambiano |
| `Room.Chars` | array `{personaggio, id, sesso}` | chi si vede nella stanza oltre a te: `personaggio` e' l'inizio della riga come la vede il client (descrizione lunga di un mob in piedi, altrimenti il nome); `id` 0 giocatore, 1 immortale, 2 mob, 3 mob con negozio, 4 mob aggressivo; `sesso` 0 neutro, 1 maschio, 2 femmina |
| `Shop.Objs` | array `{oggetto, tipo, posizione}` | le merci in vendita, inviate subito prima del testo di `list` |
| `Char.Look` | `tipo, vnum, descr` | evento a `look`/`examine`/`read` su qualcuno o qualcosa: `tipo` `stanza` (`look` senza bersaglio), `mob`, `giocatore` o `oggetto`; `descr` e' il nome (descrizione breve), il client lo usa per scegliere l'immagine |
| `MP.Event` | `evento, elemento, vnum, descr` | evento quando un mob reagge con un trigger a chi ha parlato: `evento` 2 (`speech`, `listen`) o 4 (`tell`); `elemento` `mob`; l'8 (gossip) non c'e' perche' PachiMud non ha il trigger |
| `Config.Layout` | `interfaccia, profilo, chiave_univoca` | la configurazione che il client ha mandato con `Config.Layout.Set` (campi facoltativi: `interfaccia` 0-2, `profilo` fino a 40 caratteri, `chiave_univoca` fino a 64), salvata sul personaggio (colonna `layout`, serve `db upgrade`) e rimandata al login; `interfaccia` 0 e' l'interfaccia per non vedenti, 1 la normale |
| `Clan.War` | `in_corso, stato, clan, avversario, punti, punti_avversario, minuti` | estensione `clanwar` (formato di PachiMud, non verificato col client): la guerra del clan del giocatore; `stato` `nessuna`, `offerta`, `programmata` o `attiva`; `minuti` all'inizio (programmata) o alla fine (attiva) |
| `Clan.Joust` | `in_corso, fase, arena, clan, avversario, punti, punti_avversario, in_piedi, in_piedi_avversario, minuti` | estensione `joust` (formato di PachiMud, non verificato col client): la giostra del clan del giocatore; `fase` `nessuna`, `offerta`, `preparazione` o `combattimento`; `in_piedi` chi non e' eliminato nelle due squadre |
| `Char.Groups` | array `{nome, ruolo, pf, mn, mv, flags, classe, avversario, stato, vnum}` | ruolo 0 alleato, 1 nemico, 2 tuo avversario; `pf/mn/mv` solo per gli alleati; vuoto fuori da gruppo e combattimento |
| `Char.Dpm` | array `{nome, percentuale}` | quota di danno dei membri del gruppo nel combattimento in corso |
| `Char.Death` | `tipo` | sempre 1 (corpo) |
| `Wild.Info` | `stanza_in_wild` (0/1), `settore`, `numero` | in wilderness: `settore` e' il quadrato di 10 x 10 celle del blocco (1-25, per righe) e `numero` la cella al suo interno (1-100, per righe), come si deduce dal client; fuori dalla wild tutti 0 (`docs/wild.md`) |
| `Invasion.Info` | `zona_invasa, minuti_inizio, prox_invasione, imminente, ora_inizio_tra, ora_inizio_e` | invasione in corso o in preavviso (`docs/invasioni.md`); si rimanda anche su `Invasion.Info.Get`; fuori da un'invasione `nessuna`, 0, `nessuna`, 0, 0, `""`; significato dei campi dedotto dai nomi |
| `Char.Sri` | array `{nome, tipo}` | resistenze e immunita' di razza ed effetti (`resistenza` / `immunita'`); `BLOCCO` = haste e slow non hanno effetto (monaco dall'11); mancano SONNO, GAS, ELEMENTI, SILENZIO, VORPAL, che nel gioco non li concede niente |

Le parole e le soglie delle fasce (`allineamento`, `armatura`, `b_colpire`/`b_danno`, `stato`, usura, nomi di posizioni, tipi e resistenze) stanno in
`definitions/tables/gmcp.yaml` e un mondo le cambia (docs/contenuti.md); quelle di `armatura` e di `b_colpire`/`b_danno` sono approssimate.

### Non fatto

- `Char.Look` per le uscite e per le stanze viste da lontano; `MP.Event` 8 (gossip); `Char.Stats.f_agg`.
- Nessuna prova con un client reale: i formati sono stati letti nei suoi script (`Char.Stats`, `Char.Look`, `MP.Event`, `Config.Layout`, `Room.Chars`, `Room.Objs`, `Shop.Objs`, `Char.Inv`); i valori di `Char.Look.tipo` (a parte `stanza`), di `Room.Chars.id` per i mob di PachiMud e i due pacchetti `Clan.*` sono scelti da noi.
