# GMCP

Codice in `src/pachimud/server/gmcp/`. Il server offre sempre GMCP (`Core.Hello`, `Core.Supports.Set/Add/Remove` dal client).

## Pacchetti di PachiMud (per ogni client)

Si inviano solo se il client li ha chiesti con `Core.Supports.*`. I pacchetti **auto** (`Char.Name`, `Char.Info`, `Char.Vitals`, `Char.Status`,
`Char.Died`, `Room.Info`, `Room.WrongDir`) arrivano anche a chi chiede solo il genitore (`Char`, `Room`); gli altri vanno nominati
(`Char.Attributes 1`) o chiesti con un genitore di due segmenti (`Comm.Channel 1` porta `Comm.Channel.Text` e `Comm.Channel.List`). Un giro del
server (`Ticker.gmcp`, ogni secondo, a scaglioni: `performance.gmcp_slices`) confronta ogni pacchetto di stato con l'ultimo inviato
(`Player.gmcp_sent`) e manda solo quello che e' cambiato.

| Pacchetto | Campi | Quando |
|---|---|---|
| `Char.Name` | `name, fullname` (nome con titolo) | quando cambia |
| `Char.Info` | `name, race, race_name, class, class_name, sex` (`male`/`female`/`neutral`), `clan` (sigla, omesso senza clan) | quando cambia |
| `Char.Attributes` | `str, int, wis, dex, con, cha` | su richiesta, quando cambia |
| `Char.Resistances` | `resist`, `immune`: id in minuscolo (`fire`, `cold`, `poison`...); `haste_slow` fra le immunita' per chi blocca haste e slow | su richiesta, quando cambia |
| `World.Clock` | `hour, day, month, mon` (nome del mese nella lingua del giocatore), `year, phase` (`night`, `dawn`, `morning`, `afternoon`, `evening`) | su richiesta, quando cambia; giorno e mese da 1; `phase` segue alba e tramonto del mese (`calendar.yaml`) |
| `World.Sky` | `sky`: `clear`, `cloudy`, `rain`, `lightning` | su richiesta, quando cambia |
| `Room.WrongDir` | la direzione tentata (`n`, `e`...) | quando si prova ad andare dove non c'e' un'uscita |
| `Comm.Channel.Text` | `talker, channel, text` | a ogni riga di `say`, `tell`/`reply`/risposte dei png, `shout`, `gossip`, `auction`, `commune`; `channel` e' l'id (per i privati `tell <Nome>`, `whisper <Nome>` e `ask <Nome>`, il nome e' dell'altro); `text` e' la riga letta dal giocatore, senza colori |
| `Comm.Channel.List` | array `{name, caption, command, enabled}` | su richiesta, quando cambia; `caption` nella lingua del giocatore; `enabled` e' falso se il giocatore ha spento il canale (`nogossip`, `noauction`, `notell`, `deaf`); `commune` solo agli immortali |
| `Comm.Channel.Enable` | dal client: il nome di un canale (`"gossip"`) | riaccende un canale spento, come il comando che lo spegne e lo riaccende (messaggio compreso), e rimanda `Comm.Channel.List`; un canale gia' acceso o che non si spegne (`say`, `commune`) non cambia nulla |
| `Comm.Channel.Disable` | dal client: il nome di un canale | spegne il canale come il comando che lo spegne (`nogossip`, `noauction`, `notell`, `deaf`; messaggio compreso) e rimanda `Comm.Channel.List`; un canale gia' spento o che non si spegne non cambia nulla |
| `Comm.Channel.Players` | array `{name, channels}` | solo su richiesta (`Comm.Channel.Players` dal client): i giocatori collegati con i canali che ascoltano; chi e' invisibile per un livello piu' alto del tuo non c'e' |
| `Room.Info` | `num, name, area, environment, details, exits, doors` | quando cambia (ingresso, movimento, `look`) |
| `Char.Vitals` | `hp, maxhp, mp, maxmp, ep, maxep, mv, maxmv, nl` (+ i campi delle estensioni, `vitals_field`) | quando cambia |
| `Char.Status` | `name, level, max_level, gold, xp, next_xp, position, alignment, armor_class, hitroll, damroll, hunger, thirst, drunk` | quando cambia |
| `Char.Died` | `corpse: true` | alla morte del personaggio (lascia sempre il cadavere) |
| `Char.Items` | `List {location, items}`, poi `Add {location, item}`, `Update {location, item}`, `Remove {location, item}` (forma IRE); `location` e' `inv` (cio' che si porta, non cio' che si indossa), `room` (gli oggetti a terra che si vedono) o `rep<id>` (dentro un contenitore) | su richiesta (va nominato: `Char.Items 1`): la lista intera la prima volta e a ogni richiesta, poi solo la differenza; si chiede con `Char.Items.Inv`, `Char.Items.Room`, `Char.Items.Contents <id>`; il contenuto di un contenitore non si aggiorna da solo |
| `Char.Equipment` | `List {slots: [{slot, name, item}]}` con tutti gli slot nell'ordine di `equipment` (`item` e' `null` se vuoto), poi `Update {slot, name, item}` | su richiesta (`Char.Equipment 1`): intera la prima volta e con `Char.Equipment.Get`, poi gli slot cambiati; `name` nella lingua del giocatore |
| `Room.Players` | `[{name, fullname}]` (forma IRE), poi `Room.AddPlayer {name, fullname}` e `Room.RemovePlayer "name"` | su richiesta (`Room.Players 1`): la lista intera la prima volta e con `Room.Players.Get`, poi chi arriva e chi parte; solo i giocatori che il personaggio vede, non lui; chi cambia titolo si toglie e si rimette. I mostri e i cadaveri stanno in `Char.Items` `room` |
| `Group.List` | `{leader, members: [{id, name, class, level, hp, maxhp, mp, maxmp, ep, maxep, here, leader}]}`; fuori da un gruppo `{members: []}` | su richiesta, quando cambia; i membri anche in un'altra stanza (`here` dice se sono qui); `id` e' lo stesso di `Char.Items` e `Combat.Status` |
| `Combat.Status` | `{active, target, enemies}`: `target` e' `{id, name, health_percent}` o `null`; `enemies` (chi combatte contro il personaggio o il suo gruppo nella stanza) `[{id, name, health_percent, target?}]` (`target` e' l'`id` di chi stanno attaccando) | su richiesta, quando cambia |
| `Combat.Share` | `{members: [{name, damage, percent}]}` in ordine decrescente, `[]` fuori dal combattimento | su richiesta, quando cambia; conta il danno fatto dai giocatori del gruppo (non dai seguaci mostri) da quando il personaggio o il gruppo combattono |
| `Char.Effects` | `List {effects: [{id, name, expiring}]}`, poi `Add`, `Update`, `Remove` (il messaggio e' la riga) | su richiesta (`Char.Effects 1`): intera la prima volta e con `Char.Effects.Get`, poi la differenza; `id` e' l'effetto in minuscolo (`sanctuary`), `name` quello della magia che lo mette nella lingua del giocatore, `expiring` e' vero all'ultimo tick (i tick rimasti non si mandano: cambierebbero a ogni tick) |
| `Char.Defences`, `Char.Afflictions` | forma IRE: `List` e' la lista nuda di `{name, desc}` (`name` e' l'id, `desc` il nome nella lingua del giocatore), `Add` una riga, `Remove` la lista dei `name` tolti, niente `Update` | su richiesta (`Char.Defences 1`, `Char.Afflictions 1`; `.Get`): gli stessi effetti divisi in due: e' un malanno se la magia che lo mette e' violenta (`violent` nel file della skill), una difesa se no; il veleno (di una magia, di un morso o di una trappola) e' un malanno come la magia `poison`; un effetto che nessuna magia mette (`SNEAK`, `FIRST_AID`...) sta solo in `Char.Effects`. Chi vuole anche `expiring` usa `Char.Effects` |
| `Char.Skills` | solo su `Char.Skills.Get`: senza campi `Groups [{id, name}]` (`spell`, `skill`); con `{group}` `List {group, list, desc, ids, learned}` (array paralleli: nomi, descrizioni, id, percentuali 0-100); con `{group, name}` `Info {group, skill, info}` | solo a richiesta, per le voci che il personaggio conosce; `desc` e `info` sono la descrizione scritta nel file della voce (non tradotta) |
| `Shop.List` | `keeper: {name}`, `items`: oggetti con in piu' `price` (monete) | a ogni `list` da un negoziante (va nominato: `Shop.List 1`) |
| `Core.Goodbye` | una frase nella lingua del giocatore (stringa, come nello standard IRE) | subito prima di chiudere la connessione, per `quit`, `rent`, disconnessione, `purge` e arresto (sempre, `Core.*`) |
| `Core.Ping` | senza corpo | risposta a un `Core.Ping` del client (che puo' mandare un numero: il ritardo medio) |
| `Core.KeepAlive` | dal client | si accetta; i byte ricevuti azzerano gia' il timeout di inattivita' |

I nomi di `Room.Info` sono quelli dei MUD IRE (`num`, `area`, `environment`, `details`), che il mapper di Mudlet capisce. `exits` ha le lettere
`n e s w u d` e il numero della stanza di arrivo; le porte segrete chiuse non compaiono (come nel testo della stanza). `doors` dice `open`,
`closed` o `locked` solo per le uscite che hanno una porta. `details` sono i flag della stanza in minuscolo (`indoors`, `dark`...). In
`Char.Status`: `position` e' la postura in minuscolo (`standing`, `sitting`, `resting`, `sleeping`, `fighting`, `mounted`...); `armor_class`
scende con le armature (100 = nudo); in `Char.Vitals`, `ep` e' il movimento (`endurance` nei MUD IRE; `mv`/`maxmv` ne ripetono i valori, per la barra MV di `mudlet-base-ui`) e `nl` la percentuale di esperienza fatta verso il livello successivo (0 al massimo o senza classe); `hunger`, `thirst` e `drunk` sono i valori grezzi (-1 = la condizione non cambia mai).

### Gli oggetti

Un oggetto, ovunque appaia (`Char.Items`, `Char.Equipment`, `Shop.List`), ha la stessa forma, con i primi tre campi dei MUD IRE:

```json
{"id": 12, "name": "una spada", "attrib": "wWt", "vnum": 60, "type": "weapon", "wear": ["wield"], "weight": 3, "flags": ["magic"], "condition": 75}
```

- `id`: un numero che vale finche' l'oggetto esiste in memoria (dopo un riavvio si riassegna); due oggetti uguali hanno `id` diversi.
- `name`: il nome nella lingua del giocatore.
- `attrib`: lettere IRE: `w` indossato, `W` si puo' indossare, `c` contenitore, `f` liquido, `e` commestibile, `t` si puo' prendere.
- `type`: il tipo in minuscolo (`weapon`, `armor`, `container`, `food`...); `wear`: gli slot dove si indossa (`wield`, `head`, `finger_l`...), vuoto se non si indossa.
- `attrib` in `Char.Items` `room`: i mostri hanno `m` (`id`, `name`, `vnum`, `fighting`, `flags`: `aggressive`, `shopkeeper`) e i cadaveri hanno `d`. L'`id` e' lo stesso numero ovunque la cosa appaia (anche in `Group.List` e `Combat.Status`).
- `flags`: i marcatori che il giocatore vede, gli stessi del testo (`invisible`, `evil`, `magic`, `reforged`, `glow`, `hum`).
- `condition` (0-100, solo per armi e armature): per un'armatura la CA rimasta rispetto a quella nuova; per un'arma le facce del dado rimaste.

Costo: il giro periodico ricalcola ogni lista chiesta a ogni secondo (circa 9 microsecondi per oggetto); se nessuno la chiede non costa nulla. Con 300
giocatori che chiedono tutto e portano 60 oggetti ciascuno servono circa 0,2 secondi di CPU al secondo (misura del 2026-12-21, `tools/bench_perf.py` non copre le liste).

Ogni pacchetto di stato risponde a `<Pacchetto>.Get` (`Char.Vitals.Get`, `Char.Status.Get`, `Room.Info.Get`): rimanda lo stato anche se il
client non l'ha chiesto con `Core.Supports`, e il giro periodico non lo rimanda subito dopo.

## Per chi scrive un client

Una sessione tipica (`>` il client, `<` il server; un messaggio e' `Nome.Pacchetto <JSON>`):

```
> Core.Hello {"client": "mioclient", "version": "1.0"}
> Core.Supports.Set ["Char 1", "Room 1", "Char.Items 1", "Char.Equipment 1", "Char.Effects 1", "Group.List 1"]
< Char.Name {"name": "Ada", "fullname": "Ada la Prode"}
< Char.Vitals {"hp": 30, "maxhp": 30, "mp": 10, "maxmp": 10, "ep": 80, "maxep": 80, "mv": 80, "maxmv": 80, "nl": 12}
< Room.Info {"num": 3001, "name": "La piazza", "area": "Inizio", "environment": "city", "exits": {"n": 3002}}
< Char.Items.List {"location": "inv", "items": [{"id": 12, "name": "una spada", "attrib": "wWt", "type": "weapon"}]}
> Char.Items.Inv                          (chiede di nuovo la lista intera)
< Char.Items.Add {"location": "inv", "item": {"id": 15, "name": "un pane", "attrib": "et", "type": "food"}}
< Char.Items.Remove {"location": "inv", "item": {"id": 15, "name": "un pane", "attrib": "et", "type": "food"}}
```

Regole per chi legge:

- **Chiedere**: `Core.Supports.Set` sostituisce l'elenco, `Core.Supports.Add` aggiunge, `Core.Supports.Remove` toglie. Un pacchetto non
  auto va nominato (`Char.Items 1`) o chiesto con un genitore di due segmenti; chi chiede solo `Char` e `Room` riceve gli auto.
  Un client che si riconnette rimanda `Core.Supports.*`: il server riparte dalle liste intere.
- **Stato**: ogni pacchetto di stato porta lo stato intero, non le differenze; si sostituisce quello che si aveva. `<Pacchetto>.Get` lo rimanda.
- **Liste**: `List` sostituisce tutto, `Add` aggiunge, `Update` sostituisce la riga con lo stesso `id` (o `slot`), `Remove` la toglie (`Remove`
  porta la riga com'era). Una riga che non si conosce si ignora o si tratta come `Add`. Molti client (Mudlet) tengono solo l'ultimo messaggio di
  ogni tipo: la lista intera va ricostruita applicando i messaggi in ordine.
- **Campi**: un campo senza valore e' omesso (non `null`, non `0`), salvo `item: null` in `Char.Equipment` (slot vuoto) e `target: null` in `Combat.Status`.
  I booleani sono `true`/`false`. Gli `id` dei pacchetti sono in inglese minuscolo e non cambiano con la lingua; i `name` e le `caption` sono nella lingua del giocatore.
- **Numero `id` di un oggetto o di una creatura**: unico nel server finche' esiste in memoria; non e' il `vnum` (due oggetti uguali hanno `vnum` uguale e `id` diversi).
- **Costo**: ogni lista chiesta si ricalcola a ogni secondo (vedi sopra); chiedere solo cio' che si mostra.

Per Mudlet c'e' un pacchetto pronto, `tools/mudlet/pachimudlet/` (README nella cartella): barre, mappa da `Room.Info`, un pannello con orario e cielo, persone
nella stanza, combattimento, gruppo, effetti, abilita', equipaggiamento e inventario (con i contenitori) e una finestra della chat. Provato dentro Mudlet
(con e senza l'interfaccia di serie `mudlet-base-ui`), tranne il combattimento e il contenuto dei contenitori, che hanno solo le prove con un Mudlet finto.

## Pacchetti delle estensioni

Un'estensione registra un pacchetto con `@gmcp_package("Nome.Pacchetto")` (`pachimud.api`) su `fn(player) -> dict`: il giro del server lo
manda a chi lo ha chiesto, solo se cambia, e `<Nome.Pacchetto>.Get` lo rimanda su richiesta. `@vitals_field` aggiunge campi a `Char.Vitals`
(`an`/`an_max`, le anime del Necromante).

| Pacchetto | Campi | Note |
|---|---|---|
| `Clan.War` | `active, state, clan?, opponent?, score?, opponent_score?, minutes?` | estensione `clanwar` (formato di PachiMud, non verificato col client): la guerra del clan del giocatore; `state` e' `none`, `offer`, `scheduled` o `active`; `clan` e' la sigla come in `Char.Info`; il resto c'e' solo in una guerra; `minutes` all'inizio (`scheduled`) o alla fine (`active`) |
| `Clan.Joust` | `active, stage, clan?, arena?, opponent?, score?, opponent_score?, standing?, opponent_standing?, minutes?` | estensione `joust` (formato di PachiMud, non verificato col client): la giostra del clan del giocatore; `stage` e' `none`, `offer`, `prepare` o `fight`; `standing` chi non e' eliminato nelle due squadre; il resto c'e' solo in una giostra |
| `Wild.Info` | `in_wild`, `sector?`, `cell?` | in wilderness: `sector` e' il quadrato di 10 x 10 celle del blocco (1-25, per righe) e `cell` la cella al suo interno (1-100, per righe), come si deduce dal client; fuori dalla wild solo `in_wild: false` (`docs/wild.md`) |
| `Invasion.Info` | `active`, `upcoming` | `active` e' l'invasione in corso `{id, name, elapsed}` (minuti da quando dura), `upcoming` quella in preavviso `{id, name, starts_in, at}` (minuti all'inizio, `HH:MM`); ciascuna `null` se non c'e' (`docs/invasioni.md`); si rimanda anche su `Invasion.Info.Get` |

I formati sono quelli di PachiMud (non verificati con un client): id in inglese, booleani veri, niente parole italiane; i campi senza valore sono omessi.
