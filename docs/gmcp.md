# GMCP

Codice in `src/pachimud/server/gmcp/`. Il server offre sempre GMCP (`Core.Hello`, `Core.Supports.Set/Add/Remove` dal client).

## Pacchetti di PachiMud (per ogni client)

Si inviano solo se il client li ha chiesti con `Core.Supports.*` (chi chiede `Char` riceve `Char.Vitals` e `Char.Status`).

| Pacchetto | Campi | Quando |
|---|---|---|
| `Room.Info` | `vnum, name, zone, terrain, exits` | a ogni `show_room` (ingresso, movimento, `look`) |
| `Char.Vitals` | `hp, maxhp, mp, maxmp, mvs, maxmvs` | ogni tick e all'ingresso |
| `Char.Status` | `name, level, gold, xp, next_xp` | all'ingresso |

## Client grafico italiano (nomi italiani)

Il client si riconosce (`Player.gmcp_italian`) quando:

- chiede con `Core.Supports.Set/Add` un pacchetto che solo lui usa (`Char.Base`, `Char.Affects`, `Char.Eq`, `Char.Inv`, `Char.Groups`,
  `Char.Dpm`, `Char.Death`, `Char.Sri`, `World.Time`, `World.Weather`);
- manda una richiesta `Char.Status.Get`, `Char.Affects.Get`, `Char.Eq.GetAll`, `Char.Eq.Get {posizione}`, `World.Time.Get`,
  `World.Weather.Get`, `Invasion.Info.Get` o `Char.Sri.Get` (rimandano lo stato corrente).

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
| `Room.Info` | in piu' `znum` | numero (vnum) della zona |
| `Char.Affects` | `id, azione, nome` | evento singolo: 1 attivo, 2 in scadenza (ultimo tick, una volta), 3 scaduto o tolto; `nome` minuscolo, senza accenti (nome italiano della magia); `id` e' un numero stabile ricavato dall'effetto (PachiMud non ha id numerici). Non viene rimandato a ogni tick |
| `Char.Eq` | `azione, posizione, oggetto, danneggiamento, usura, riforgiato, runato, trattato, tipo` | `azione` 1 indossato, 2 tolto; `posizione` = nome dello slot; PachiMud non ha usura, rune ne' riforgiatura: `eccellenti`, `perfetto`, `no`, `no`, `no` |
| `Char.Inv` | array `{oggetto, tipo, posizione}` | `posizione` = numero d'ordine (da 1) |
| `Char.Groups` | array `{nome, ruolo, pf, mn, mv, flags, classe, avversario, stato, vnum}` | ruolo 0 alleato, 1 nemico, 2 tuo avversario; `pf/mn/mv` solo per gli alleati; vuoto fuori da gruppo e combattimento |
| `Char.Dpm` | array `{nome, percentuale}` | quota di danno dei membri del gruppo nel combattimento in corso |
| `Char.Death` | `tipo` | sempre 1 (corpo) |
| `Wild.Info` | `stanza_in_wild` (0/1), `settore`, `numero` | in wilderness: `settore` e' il quadrato di 10 x 10 celle del blocco (1-25, per righe) e `numero` la cella al suo interno (1-100, per righe), come si deduce dal client; fuori dalla wild tutti 0 (`docs/wild.md`) |
| `Invasion.Info` | `zona_invasa, minuti_inizio, prox_invasione, imminente, ora_inizio_tra, ora_inizio_e` | invasione in corso o in preavviso (`docs/invasioni.md`); si rimanda anche su `Invasion.Info.Get`; fuori da un'invasione `nessuna`, 0, `nessuna`, 0, 0, `""`; significato dei campi dedotto dai nomi |
| `Char.Sri` | array `{nome, tipo}` | resistenze e immunita' di razza ed effetti (`resistenza` / `immunita'`); `BLOCCO` = haste e slow non hanno effetto (monaco dall'11); mancano SONNO, GAS, ELEMENTI, SILENZIO, VORPAL, che nel gioco non li concede niente |

Le soglie delle fasce di `armatura` e di `b_colpire`/`b_danno` sono approssimate.

### Non fatti (sistemi assenti in PachiMud)

`Clan.War`, `Clan.Joust`, `MP`, `Config.Layout`, `Shop.Objs`, `Room.Chars`, `Room.Objs`, `Char.Look`, `Char.Stats`.
