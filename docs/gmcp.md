# GMCP

Codice in `src/pachimud/server/gmcp/`. Il server offre sempre GMCP (`Core.Hello`, `Core.Supports.Set/Add/Remove` dal client).

## Pacchetti di PachiMud (per ogni client)

Si inviano solo se il client li ha chiesti con `Core.Supports.*` (chi chiede `Char` riceve `Char.Vitals`, `Char.Status` e `Char.Died`). Un giro del
server (`Ticker.gmcp`, ogni secondo, a scaglioni: `performance.gmcp_slices`) confronta ogni pacchetto di stato con l'ultimo inviato
(`Player.gmcp_sent`) e manda solo quello che e' cambiato.

| Pacchetto | Campi | Quando |
|---|---|---|
| `Room.Info` | `num, name, area, environment, details, exits, doors` | quando cambia (ingresso, movimento, `look`) |
| `Char.Vitals` | `hp, maxhp, mp, maxmp, ep, maxep, nl` (+ i campi delle estensioni, `vitals_field`) | quando cambia |
| `Char.Status` | `name, level, max_level, gold, xp, next_xp, position, alignment, armor_class, hitroll, damroll, hunger, thirst, drunk` | quando cambia |
| `Char.Died` | `corpse: true` | alla morte del personaggio (lascia sempre il cadavere) |
| `Core.Goodbye` | una frase nella lingua del giocatore (stringa, come nello standard IRE) | subito prima di chiudere la connessione, per `quit`, `rent`, disconnessione, `purge` e arresto (sempre, `Core.*`) |
| `Core.Ping` | senza corpo | risposta a un `Core.Ping` del client (che puo' mandare un numero: il ritardo medio) |
| `Core.KeepAlive` | dal client | si accetta; i byte ricevuti azzerano gia' il timeout di inattivita' |

I nomi di `Room.Info` sono quelli dei MUD IRE (`num`, `area`, `environment`, `details`), che il mapper di Mudlet capisce. `exits` ha le lettere
`n e s w u d` e il numero della stanza di arrivo; le porte segrete chiuse non compaiono (come nel testo della stanza). `doors` dice `open`,
`closed` o `locked` solo per le uscite che hanno una porta. `details` sono i flag della stanza in minuscolo (`indoors`, `dark`...). In
`Char.Status`: `position` e' la postura in minuscolo (`standing`, `sitting`, `resting`, `sleeping`, `fighting`, `mounted`...); `armor_class`
scende con le armature (100 = nudo); in `Char.Vitals`, `ep` e' il movimento (`endurance` nei MUD IRE) e `nl` la percentuale di esperienza fatta verso il livello successivo (0 al massimo o senza classe); `hunger`, `thirst` e `drunk` sono i valori grezzi (-1 = la condizione non cambia mai).

Ogni pacchetto di stato risponde a `<Pacchetto>.Get` (`Char.Vitals.Get`, `Char.Status.Get`, `Room.Info.Get`): rimanda lo stato anche se il
client non l'ha chiesto con `Core.Supports`, e il giro periodico non lo rimanda subito dopo.

Per Mudlet c'e' un pacchetto pronto che usa solo `Char.Vitals`, `Char.Status` e `Room.Info`: `tools/mudlet/pachimudlet/` (README nella cartella).

## Pacchetti delle estensioni

Un'estensione registra un pacchetto con `@gmcp_package("Nome.Pacchetto")` (`pachimud.api`) su `fn(player) -> dict`: il giro del server lo
manda a chi lo ha chiesto, solo se cambia, e `<Nome.Pacchetto>.Get` lo rimanda su richiesta. `@vitals_field` aggiunge campi a `Char.Vitals`
(`an`/`an_max`, le anime del Necromante).

| Pacchetto | Campi | Note |
|---|---|---|
| `Clan.War` | `in_corso, stato, clan, avversario, punti, punti_avversario, minuti` | estensione `clanwar` (formato di PachiMud, non verificato col client): la guerra del clan del giocatore; `stato` `nessuna`, `offerta`, `programmata` o `attiva`; `minuti` all'inizio (programmata) o alla fine (attiva) |
| `Clan.Joust` | `in_corso, fase, arena, clan, avversario, punti, punti_avversario, in_piedi, in_piedi_avversario, minuti` | estensione `joust` (formato di PachiMud, non verificato col client): la giostra del clan del giocatore; `fase` `nessuna`, `offerta`, `preparazione` o `combattimento`; `in_piedi` chi non e' eliminato nelle due squadre |
| `Wild.Info` | `stanza_in_wild` (0/1), `settore`, `numero` | in wilderness: `settore` e' il quadrato di 10 x 10 celle del blocco (1-25, per righe) e `numero` la cella al suo interno (1-100, per righe), come si deduce dal client; fuori dalla wild tutti 0 (`docs/wild.md`) |
| `Invasion.Info` | `zona_invasa, minuti_inizio, prox_invasione, imminente, ora_inizio_tra, ora_inizio_e` | invasione in corso o in preavviso (`docs/invasioni.md`); si rimanda anche su `Invasion.Info.Get`; fuori da un'invasione `nessuna`, 0, `nessuna`, 0, 0, `""`; significato dei campi dedotto dai nomi |

I formati sono quelli di PachiMud (non verificati con un client); campi e parole sono ancora in italiano e si rivedono con il set generico.

### Non fatto

Inventario, equipaggiamento, effetti, gruppo, ora, meteo, canali: nessun pacchetto generico ancora (era nel set italiano, tolto il 2026-12-21).
