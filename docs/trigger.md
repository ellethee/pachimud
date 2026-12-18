# Trigger (scripting alla MUDProg)

Come i classici MUDProg (eventi `speech_prog`, `greet_prog`, `give_prog`, `rand_prog`, `death_prog`,
`fight_prog`, `hitprcnt_prog`, `act_prog`, `tell_prog`, `bribe_prog`), ma in YAML e senza il linguaggio a blocchi
`>evento~ ... ~`: un trigger e' un evento piu' una lista di azioni.

## Schema

```yaml
mobs:                         # anche `triggers:` di una stanza; negli oggetti il campo si chiama `scripts:`
  - vnum: 100
    ...
    triggers:
      - id: saluta            # facoltativo: un nome per richiamare le azioni con `mpcall saluta` (vedi "Programmi richiamati")
        type: speech          # vedi la tabella dei tipi
        argument: aiuto       # speech/tell/act: parole (basta una) oppure "p <frase intera>"; give: vnum o parola chiave;
                              # hitprcnt: percentuale 1-100; bribe: monete minime
        chance: 100           # 1-100, probabilita' che scatti (default 100)
        actions:              # comandi del mob, in ordine, come se li avesse scritti lui
          - say Ciao $n, ti serve $t?
          - emote sorride a $n
          - if: {level: ">= 10", class: mago}     # blocco if/then/else (vedi sotto)
            then: [say Collega!]
            else: [say Benvenuto.]
```

Gli oggetti usano `scripts:` e non `triggers:` perche' nelle trappole `triggers:` sono gia' le direzioni che le fanno scattare.

| type | di chi | scatta quando | argument |
|---|---|---|---|
| `speech` | mob, stanza | un giocatore dice (`say`) una parola nella stanza | parole o `p frase`; vuoto = sempre |
| `greet` | mob, oggetto | un giocatore entra nella stanza (dopo averla vista) e il mob lo vede; un oggetto (a terra, in un contenitore o addosso a chi c'e') lo vede sempre | ignorato |
| `give` | mob, oggetto | il mob riceve un oggetto (`give`); l'oggetto viene dato | mob: vnum o parola chiave; vuoto = qualunque |
| `random` | mob, oggetto, stanza | a ogni giro dei mob; il mob deve essere sveglio e libero; un oggetto (a terra, in un contenitore, addosso o in mano a chi lo porta) o una stanza scatta sempre | ignorato; `chance` e' la percentuale per giro |
| `death` | mob | il mob muore (prima del cadavere) | ignorato |
| `fight` | mob, oggetto | a ogni round di combattimento, prima dei colpi del mob (o di chi porta l'oggetto addosso: `$n` e' lui, `$T` l'avversario); `chance` come `fightrnd_prog`: in PachiMud non c'e' un `fight_prog` separato ("sta per colpire") | ignorato |
| `fightwashit` | oggetto | chi lo porta addosso sta per essere danneggiato da un colpo: `$n`/`$N` l'attaccante, `$w`/`$W` chi porta l'oggetto | ignorato |
| `hitprcnt` | mob | a inizio round i PF sono sotto la percentuale; una volta per combattimento | percentuale 1-100 (obbligatoria) |
| `act` | mob | il mob "vede" un messaggio d'azione in stanza (senza colori) che contiene le parole | parole o `p frase`; vuoto = qualunque |
| `tell` | mob | un giocatore gli dice qualcosa con `tell`; se scatta non risponde l'LLM dei dialoghi | parole o `p frase` |
| `bribe` | mob | un giocatore gli da' monete (`give <n> coins`); `$t` e' l'importo | monete minime (obbligatoria) |
| `all_greet` | mob | qualcuno (giocatore o mob, anche se il mob non lo vede) entra nella stanza; se il mob ne ha uno che scatta, `greet` non scatta | ignorato |
| `entry` | mob | il mob stesso entra in una stanza (`$n` vuoto) | ignorato |
| `command` | mob | un giocatore o un mob (anche i comandi che un trigger fa eseguire) scrive nella stanza uno dei comandi in `argument` (il nome del comando, non un alias); `$t` e' la riga intera; con `block: true` il comando non viene eseguito | nomi di comando (obbligatorio) |
| `init` | mob, oggetto, stanza | la zona si apre la prima volta (dopo il suo primo reset di mob e oggetti); per ogni possessore scatta solo il primo `init` | ignorato |
| `reset` | mob, oggetto, stanza | a ogni reset della zona (anche il primo, dopo `init`; anche dopo una ricarica a caldo); solo il primo `reset` per possessore | ignorato |
| `hour` | mob, stanza | a ogni ora di gioco (fine di `mud_hour`) | vuoto o `-1` = ogni ora, oppure `1`-`24` (24 = mezzanotte) = solo a quell'ora |
| `get` `drop` `wear` `wield` `throw` `remove` | oggetto | qualcuno lo prende, lo lascia, lo indossa (`wear`, anche `hold`/luce), lo impugna (`wield`), lo lancia (`throw`), lo toglie (`remove`); `$n` e' lui. Scatta **prima** dell'azione, quando i controlli sono passati: `block` la annulla | ignorato |
| `put` | oggetto | qualcuno lo mette in un contenitore (`$P` e' il contenitore); `block` annulla | ignorato |
| `enter` | stanza | qualcuno vi entra (dopo averla vista) | ignorato |
| `exit` | stanza, mob, oggetto | qualcuno lascia la stanza muovendosi (prima di andarsene; `$n` e' lui); un mob deve essere sveglio | ignorato |
| `listen` | mob, stanza, oggetto | qualcuno dice (`say`) qualcosa nella stanza (un oggetto a terra, in un contenitore o addosso a chi c'e'); come `speech` ma vale anche per oggetti e stanze. Il `tell` a un mob resta un `tell` | parole o `p frase` |
| `open` | stanza | qualcuno apre una porta o un contenitore (`open <parola>`); `block` annulla; `$t` e' la parola scritta | parole chiave dell'uscita; vuoto = qualunque |
| `ocommand` | oggetto | qualcuno scrive un comando e l'oggetto sta a terra nella stanza o addosso a lui; `$t` e' la riga intera col nome canonico del comando (o di un suo alias); `block` annulla | `p <azione bersaglio>` (ovunque nel comando) o `i <azione bersaglio>` (all'inizio) |
| `rcommand` | stanza | come `ocommand` per la stanza | come `ocommand` |

`bribe`, `fight` e `hitprcnt`: come in MUDProg scatta solo il primo trigger che si verifica (mettere i `bribe` dal piu' alto).
`act` non fa mai riscattare un mob mentre sta eseguendo le sue azioni. Un `fight`/`hitprcnt` puo' far scappare o morire il mob:
il round finisce li'.

Variabili nelle azioni: `$n` primo nome di chi ha causato l'evento (nel `death` chi l'ha ucciso, se c'e'), `$i` nome di chi ha il
trigger (mob, nome breve dell'oggetto, nome della stanza), `$t` testo detto (o monete), `$o` oggetto, `$r` un giocatore a caso nella stanza (mai un mob), `$R` un personaggio a caso nella stanza (giocatore o mob, con il nome breve), `$$` un `$`. `$r`/`$R` escludono chi ha il trigger, un mob vede solo chi puo' vedere; sono vuoti se non c'e' nessuno e si scelgono una volta per azione.
Le altre variabili (`$N $D $I $T $O $p $P $l $L $f $F $c $C $w $W $z $Z $@ $#`) sono nella sezione "Variabili" piu' sotto.

### Variabili

| variabile | valore |
|---|---|
| `$n` / `$N` / `$D` | chi ha causato l'evento: nome breve / nome (descrizione corta se e' un mob) / descrizione corta |
| `$i` / `$I` | chi ha il trigger: nome / descrizione corta (per i mob e' lo stesso testo) |
| `$t` / `$T` | `$t` e' il **testo** dell'evento (parole dette, comando, monete); `$T` la descrizione corta del personaggio secondario (l'avversario in `fight`/`fightwashit`) |
| `$o` / `$O` | descrizione corta dell'oggetto primario (anche `$o`, non il primo nome) |
| `$p` / `$P` | primo nome / descrizione corta dell'oggetto secondario (il contenitore di `put`) |
| `$r` / `$R` | un giocatore (mai un mob) / un personaggio a caso nella stanza |
| `$l` / `$L` | il capogruppo di `$n` (se stesso se non e' in gruppo): nome breve / descrizione corta |
| `$f` / `$F` | chi il mob sta seguendo |
| `$c` / `$C` | chi porta l'oggetto in inventario; `$w` / `$W` chi lo porta addosso |
| `$z` / `$Z` | l'avversario di chi porta l'oggetto |
| `$@` | vnum della stanza di chi ha il trigger; `$#` numero seriale dell'oggetto (`instance_id`) |

Una variabile senza riferimento e' vuota (la visibilita' non si distingue). **Attenzione**: `$t` non e' il personaggio secondario ma il testo dell'evento (in `act` e' il messaggio visto) e non si e' allineato perche'
`speech`, `command`, `bribe`... lo usano cosi' nei contenuti esistenti; `$n` e' solo il primo nome (non "nome-con-trattini"); mancano
`$m $M` (profili) e `$NUM` (classe nel gruppo).

`mpechoat`/`mpechoaround` accettano come bersaglio una qualunque variabile personaggio (`mpechoat $r testo`) e `gruppo $x` (tutto il
gruppo di `$x`): `mpechoaround $n testo` resta com'era (`$n` fa parte del testo e si esclude `$n`). Per `mpdamage`, `mpheal`,
`mptransfer`, `mpforce` valgono `tutti` (tutti in stanza) e `gruppo` (il gruppo di `$n`) oppure `gruppo <chi>` (il gruppo di quel
personaggio presente); `mpforce` non agisce mai sui giocatori.

### Azioni

- Mob: qualunque comando registrato (`say`, `emote`, `give`, `flee`...).
- Tutti: `mpecho <testo>` a tutta la stanza, `mpechoat <testo>` solo a `$n` (come in MUDProg si può scrivere `mpechoat $n <testo>`: quel `$n` iniziale è il bersaglio),
  `mpechoaround <testo>` a tutti tranne `$n`; `mpechozone <testo>` a tutta la zona, `mpechoworld <testo>` a tutto il mondo,
  `mpechoworldnozone <testo>` a tutto il mondo fuori dalla zona, `mpasound <testo>` alla stanza e a quelle vicine (la prima lettera diventa
  maiuscola). Le varianti `mpechoempty`, `mpechozoneempty`, `mpechoworldempty`, `mpechoatnolf` non sono implementate.

Anche i comandi MP veri: i mob li usano tutti; oggetti e stanze tutti tranne `mpgoto`, `mpkill`, `mpforce`, `mpcast`, `mpbreath`, `mphelpclan` e `mppurge self` (non hanno un corpo):
"qui" e' la stanza dove sta l'oggetto (a terra, in un contenitore, addosso a chi lo porta) o quella che ha il trigger, e `mpat` cambia solo
la stanza dove agisce il comando interno (che per oggetti e stanze puo' essere solo un `mpecho*`). Nessun giocatore puo' scriverli; in `mpat`/`mpforce` il comando interno non puo' essere un altro MP (nessun giocatore puo' scriverli; in `mpat`/`mpforce` il comando interno non puo' essere un altro MP):

| comando | effetto |
|---|---|
| `mptransfer <chi\|all\|group> <vnum stanza>` | porta nella stanza chi e' nella stanza di chi ha il trigger (nome o `$n`; un immortale no); `all` (`tutti`) tutti tranne chi ha il trigger, `group` (`gruppo`) il gruppo di `$n` presente in stanza; smette di combattere, un giocatore vede la nuova stanza |
| `mpset <nome> <valore>` / `mpunset <nome>` / `mpadd <nome> <numero>` | variabili di stato di chi ha il trigger (vedi sotto) |
| `mpgoto <vnum stanza>` | il mob si sposta in silenzio (niente uscite ne' entrate) e smette di combattere |
| `mpat <vnum stanza> <comando>` | esegue un comando (anche `mpecho*`) come se fosse in quella stanza, poi torna dov'era |
| `mpload mob <vnum>` / `mpload obj <vnum> [inv]` | crea un mob nella stanza del mob; un oggetto a terra o, con `inv`, in inventario; oltre `triggers.max_spawned` (20) esemplari nel mondo non ne crea altri |
| `mppurge [self\|nome]` | toglie dal gioco un mob o un oggetto della stanza (un giocatore mai); senza argomento tutti gli altri mob e gli oggetti; `self` il mob stesso (le azioni dopo non girano) |
| `mpkill <chi>` | il mob attacca (come `attack`, quindi stanze sicure e altri controlli valgono) |
| `mpforce <mob> <comando>` | un altro mob della stanza esegue il comando. **Non** funziona sui giocatori (ne' su se stesso): `$n` e' rifiutato da `validate` |
| `mpdamage <chi\|all\|group> <XdY> [no_scrap] [DANNO_DA_...]` | danno `XdY` (es. `3d5`, al massimo 9999 dadi da 9999 facce) a chi, a tutti o al gruppo di `$n`; **nessun messaggio** (usare `mpecho*`), nessuno entra in combattimento; passa per resistenze, immunita' e santuario; un immortale non lo subisce; un giocatore a 0 PF muore. Tipi di danno: `DANNO_DA_FUOCO`, `_FREDDO`, `_ENERGIA`, `_ELETTRICITA`, `_ACIDO`, `_GAS` (come veleno), `_BOTTA`, `_TAGLIO`, `_PUNTA`, `_RISUCCHIO`, `_VELENO`, `DANNO_INDEFINITO` (default). `no_scrap` e il nome dell'elemento ("assassino") si accettano e si ignorano. Nessun tiro salvezza |
| `mpheal <chi\|all\|group> <XdY>` | guarisce `XdY` punti ferita (non oltre il massimo), senza messaggi |
| `mpgiveexp <chi> <px> [gmul\|gdiv\|single]` | esperienza al giocatore con le regole di `gain_exp` (messaggio "Guadagni N punti esperienza"); `gmul` ne da' `px` a tutto il suo gruppo nella stanza, `gdiv` la divide, `single` (default) solo a lui; i mob non ricevono nulla; al massimo `triggers.max_give_exp` |
| `mpgivemoney <chi> <monete> [gmul\|gdiv\|single]` | come `mpgiveexp` ma monete d'oro (messaggio "Ricevi N monete d'oro"), al massimo `triggers.max_give_money` |
| `mpscast '<magia>' [chi]` | **solo mob**: come `mpcast` ma senza il "pronuncia le parole" |
| `block <chi>` | annulla l'azione in corso del giocatore (comando, `get`, `wear`, `open`...); il bersaglio e' sempre chi l'ha tentata. Non ha effetto nei trigger che non precedono un'azione |
| `mpopen <stanza1> <stanza2> <dir 0-5>` / `mpclose <stanza1> <stanza2>` | crea l'uscita dalla stanza 1 verso la 2 nella direzione (0 nord, 1 est, 2 sud, 3 ovest, 4 alto, 5 basso), se non ce n'e' gia' una (va prima chiusa con `mpclose`: log e nessun effetto); `mpclose` toglie tutte le uscite dalla stanza 1 alla 2. Solo l'uscita di andata, senza porta |
| `mpcommand <comando>` | **solo mob**: esegue il comando ignorando la posizione e l'attesa (poi la posizione torna com'era se il comando non l'ha cambiata) |
| `mpjunk <oggetto>` / `mpscrap <oggetto>` | **solo mob**: distrugge senza messaggi un oggetto dell'inventario del mob (vnum o parola chiave). `mpscrap` e `mpjunk` fanno la stessa cosa (non c'e' usura dell'equipaggiamento) |
| `mpprendo <oggetto\|tutto> [contenitore\|tutto]` | **solo mob**: prende da terra o da un contenitore a terra o in inventario, senza controlli di peso, numero o visibilita'; le monete vanno in tasca. Non fa scattare i trigger `get` |
| `mpposo <oggetto\|tutto>` | **solo mob**: posa a terra senza controlli (stanze senza posa, maledizioni, mani). Non fa scattare `drop` |
| `mpimpugno <oggetto>` | **solo mob**: impugna senza controlli (mani, peso, restrizioni); l'arma impugnata prima torna in inventario. Non fa scattare `wield` |
| `mpquest give\|complete\|fail <chi> <quest>` / `mpquest advance <chi> <quest> <obiettivo>` | avvia, completa, abbandona una quest di zona di un giocatore nella stanza, o segna fatto un obiettivo `talk`/`deliver`; un'azione impossibile (requisiti, obiettivi mancanti) non fa nulla (`docs/quest.md`) |
| `mpaggressive <mob\|self> <0\|1\|on\|off>` | aggiunge o toglie il flag `AGGRESSIVE` a un mob della stanza |
| `mpposition <chi\|self> <1-9>` | imposta la posizione (1 moribondo ... 8 in piedi, 9 in sella; lo 0 "morto" e' rifiutato: per uccidere c'e' `mpdamage`) |
| `mpcast '<magia>' [chi]` | **solo mob**: lancia una magia (nome o inizio del nome, anche tra apici se ha spazi) al livello della sua classe migliore senza classe, mana, lag ne' tiro di riuscita; restano la posizione minima (un mob addormentato non lancia), i bersagli ammessi, `NO_PK`/stanze sicure e i tiri salvezza degli effetti; senza `chi` usa chi sta combattendo (o se stesso per le magie su se' stessi e ad area); `chi` puo' essere `self`. Non lancia magie su oggetti ne' lontane. `mpscast` (silenzioso) non esiste |

| `mpsetvar <chi\|all\|group> <nome> <valore>` / `mpaddvar <chi> <nome> <numero>` / `mpunsetvar <chi> <nome>` | variabili **persistenti** dei giocatori (restano nel personaggio e sopravvivono al riavvio; si leggono con `pvar`); un mob si salta. Nome `\w+`, al massimo 50 variabili da 200 caratteri; `mpaddvar` somma a un numero (assente vale 0) |
| `mpcall <id>` | esegue le azioni del trigger con quell'`id` dello stesso possessore o, se non c'e', del programma di zona con quell'id (vedi "Programmi richiamati") |
| `mpdelay <secondi> <azione>` | esegue l'azione (qualunque azione di una riga, anche `mpecho*`) dopo i secondi indicati; le variabili si espandono quando scatta. Al massimo `max_delay_seconds` (60) e `max_delayed` (10) in attesa per possessore; si perde col riavvio e se il mob muore. Il tempo si arrotonda al prossimo giro dei mob |
| `mplog <testo>` | scrive `testo` nel log del server (livello info), col possessore e la zona |
| `mpmovecorpse <chi> <vnum stanza>` | porta nella stanza il cadavere del giocatore `chi` (il nome intero) dovunque sia nel mondo; quello di un mob non si tocca |
| `mpobtadvance <chi> <contatore> [quanto]` | fa avanzare di `quanto` (1-1000, default 1) un contatore degli obiettivi dell'account del giocatore (`definitions/tables/objectives.yaml`); come il resto del gioco non conta in una stanza `ARENA` |
| `mpbreath <soffio> [chi]` | **solo mob**: soffia con uno dei soffi registrati (`fire`, `frost`, `acid`, `gas`, `lightning`, `geyser`, o quelli delle estensioni) senza spendere mana: paura, vittime scelte e tiro salvezza come in combattimento. Mira a `chi`, o a chi combatte, o a `$n` |
| `mpmessage <chiave> [chiave per $n]` | testo dei cataloghi delle lingue, ognuno nella lingua di chi legge, con `{player}` (il mob) e `{target}` (`$n`): con due chiavi la prima va alla stanza e la seconda a `$n`, con una va a tutti; solo mob |
| `mphelpclan` | **solo mob**: i mob con lo stesso `clan_id` (campo `clan_id` del mob) nella sua zona, liberi e non in combattimento, accorrono nella sua stanza e attaccano il suo avversario |

Labirinti (estensione `pachimud.extras.maze`, `docs/labirinti.md`): `mpgenerate`, `mpdestroy`, `mpclean`.

Non fatti: `mpsetvar2`, `mpsetvarmulti`, `mpsetvargen` e le variabili persistenti di oggetti, stanze e mob (restano `mpset`/`var`, in memoria: un mob
e un oggetto si ricreano a ogni reset), `mpmountunlock` (le cavalcature personali non hanno un blocco da togliere), `mpstoptime`, `mpprop`,
`mpsetstat`/`mpsettempstat`/`mpsetresi`/`mpsetimmu` (modifiche permanenti), `mplag`/`mpunlag`/`mpsetlag` (c'e' `mpdelay` per i comandi ritardati; l'attesa di un
personaggio non c'e'), `mpdico*`/`mpseguo`/`mpdo`/`mphelp` (non richiesti da F10.4: i mob possono usare `say`, `follow`, `give`...).

Escluso di proposito: `mpforce` sui giocatori (farebbe agire un giocatore contro la sua volonta'). `mptransfer` e `mpforce` cercano per nome solo nella stanza di chi ha il trigger.

### Variabili di stato

Ogni mob, stanza e oggetto ha le sue variabili (nome `\w+` -> testo, al massimo 50 da 200 caratteri). `mpset nome un valore` le imposta, `mpadd nome 1` somma
(parte da 0 se non e' un numero), `mpunset nome` le toglie. Nelle azioni `${nome}` diventa il valore (vuoto se non c'e'); nelle condizioni `var: {nome: valore}`
confronta (testo uguale, confronto numerico come `">= 3"` o di testo `"/ ciao"` contiene, `"!/ ciao"` non contiene; `""` = non impostata) e non guarda `who`: le variabili sono sempre quelle di chi ha il trigger.
Stanno solo in memoria: si perdono al riavvio del server e alla ricarica della zona, e non sono salvate con l'oggetto (nemmeno se un giocatore lo porta via).

Anche i mob possono essere l'attore (`$n`): `speech`, `give`, `tell`, `bribe`, `all_greet` scattano anche se a parlare, dare o entrare e' un mob
(`greet` resta solo per i giocatori che il mob vede); `is_player: false` li distingue. I limiti anti-loop valgono ugualmente.

### if / then / else

Un'azione puo' essere un blocco `{if: <condizione>, then: [azioni], else: [azioni]}` (`else` facoltativo), al massimo 25 `if` uno
dentro l'altro. Le verifiche della condizione valgono tutte insieme (e) e guardano `$n`, il mob con `who: i` o i giocatori nella
stanza con `who: any`:

| chiave | vera quando |
|---|---|
| `chance: n` | 1-100, `rand(n)` |
| `level`, `hp` | livello / percentuale PF: numero (uguale) o confronto `">= 10"` (`==` `!=` `<` `<=` `>` `>=`) |
| `sex` | `male`, `female`, `other` |
| `race`, `class` | id della razza / della classe (anche una sola di un multiclasse) |
| `carries` | ha addosso (inventario o equipaggiamento) l'oggetto con quel vnum o parola chiave |
| `is_player` | `true` giocatore, `false` mob |
| `is_fighting` | `true` sta combattendo, `false` no |
| `has_effect` | ha attivo l'effetto (nome come `SANCTUARY`, `BLIND`, `SNEAK`; maiuscole o minuscole) |
| `vnum` | vnum del mob, numero o confronto; un giocatore non ne ha (falso); con `who: i` e' il mob che ha il trigger |
| `time` | ora del mondo 0-23, numero o confronto (`">= 20"`); non guarda `who` |
| `is_night` | `true` di notte (prima dell'alba o dopo il tramonto del mese), `false` di giorno; non guarda `who` |
| `var` | variabili di stato di chi ha il trigger: `{nome: valore}` o `{nome: ">= 3"}`; non guarda `who` |
| `sameroom` | `true` se chi ha il trigger e `$n` sono nella stessa stanza (oggetti e stanze: la stanza del trigger), `false` il contrario; non guarda `who` |
| `cansee` | `true` se il mob vede `$n` (oggetti e stanze "vedono" sempre); non guarda `who` |
| `ispresent` | nome (o nomi uniti da `-`, nell'ordine; basta l'inizio) di un giocatore o mob presente nel mondo e visibile a chi ha il trigger; non guarda `who` |
| `isimmort` | `true` se ha livello massimo oltre 50 |
| `inroom` | vnum della stanza dove si trova: numero o confronto |
| `position` | posizione come numero: 0 morto, 1 moribondo, 2 incapace, 3 stordito, 4 dorme, 5 riposa, 6 seduto, 7 combatte, 8 in piedi, 9 in sella; numero o confronto |
| `alignment` | `good` (350 o piu'), `evil` (-350 o meno), `neutral`: `isgood`/`isevil`/`isneutral` |
| `gold`, `mana`, `move`, `hit_points` | monete d'oro, punti mana, movimento, ferita attuali (`goldamt`, `manapoints`, `movepoints`, `hitpoints`): numero o confronto (`hp` e' la percentuale dei PF) |
| `name` | nome di chi e' guardato, senza distinguere le maiuscole: `Gino` (uguale), `"== Gino"`, `"!= Gino"`, `"/ gin"` (contiene), `"!/ gin"` (non contiene) |
| `text` | il testo dell'evento (`$t`) con gli stessi operatori di `name`; non guarda `who` |
| `quest` | stato di quest di zona di chi e' guardato: mappa `id: stato` con `none`, `active`, `ready` (tutti gli obiettivi fatti), `done` (completata e non in corso) |
| `pvar` | variabili persistenti di un giocatore (`mpsetvar`): `{nome: valore}`, `{nome: ">= 3"}` o `{nome: "/ ciao"}` (contiene), come `var` ma su chi e' guardato; un mob non ne ha (falso); assente = vuota |
| `lastcmd` | il comando scritto da chi e' guardato subito prima di quello in corso (nome del comando; stessi operatori di `name`) |
| `hasslotfilled` | ha un oggetto in quella posizione (`HEAD`, `WIELD`, `FINGER_L`... nomi di `ObjectWearPosition`) |
| `hasquest`, `nquest` | ha in corso la quest di zona con quell'id (`active` o `ready`); quante quest in corso ha (numero o confronto) |
| `ismobinvis` | `true` se e' invisibile (effetto `INVISIBLE`) |
| `isgroupnumberhere` | quanti del gruppo di chi e' guardato sono nella sua stanza (1 se non e' in gruppo) |
| `or` | lista di condizioni: vera se almeno una lo e'; ognuna ha le sue chiavi e il suo `who`, si puo' annidare un altro `or`; con le altre chiavi della stessa condizione vale "e" |
| `who` | a chi si riferiscono le verifiche: `n` (default), `i` (il mob) o `any` (un giocatore nella stanza, visibile al mob e senza `nohassle`: nel `then` diventa `$n`) |

Altre funzioni di verifica. Il confronto e' sempre un numero o `">= 3"`; le funzioni con argomento si scrivono come
mappa `argomento: confronto` (`mobexists(1000) > 0` e' `mobexists: {1000: "> 0"}`). Quelle sul mondo e sull'oggetto dell'evento non guardano `who`:

| chiave | vera quando |
|---|---|
| `mobexists`, `objexists` | mappa `vnum: confronto` sul numero di mob / oggetti con quel vnum nel mondo (gli oggetti anche addosso ai giocatori; gli oggetti affittati non si contano) |
| `mobinroom` | mappa `vnum: confronto` sui mob con quel vnum nella stanza di chi ha il trigger |
| `ovnumhere` | mappa `vnum: confronto` sugli oggetti con quel vnum nella stanza: a terra, portati o indossati da chi c'e' (non dentro i contenitori; la visibilita' non conta) |
| `ovnumroom`, `otypehere` | come sopra ma solo a terra (`ovnumroom`), o per tipo (`otypehere`: `ARMOR`, `WEAPON`, `arma`, `armatura` o il numero del tipo) a terra o portati |
| `pcinzone`, `pcinroom` | giocatori nella zona / nella stanza di chi ha il trigger (`pcinroom` non ha l'argomento vnum) |
| `pcinzonenoimmo`, `pcinroomnoimmo` | come sopra senza gli immortali |
| `ovnumherecomplete` | come `ovnumhere` ma conta anche gli oggetti dentro i contenitori |
| `otyperoom` | mappa `tipo: confronto` sugli oggetti di quel tipo a terra nella stanza (non nei contenitori) |
| `otypeinv`, `otypewear`, `otypecarry` | mappa `tipo: confronto` sugli oggetti di quel tipo in inventario / indossati / entrambi, di chi e' guardato |
| `zone` | l'id della zona di chi ha il trigger: testo uguale, `"/ ravn"` (contiene), `"!= Altra"` |
| `opened` | mappa `direzione: true\|false`: l'uscita in quella direzione (`nord`, `north`, `n`...) della stanza di chi ha il trigger esiste e non e' una porta chiusa |
| `objval` | mappa `campo: confronto` sul prototipo dell'oggetto dell'evento (`$o`): `{dice_count: ">= 2", armor_class: "> 10"}`; i campi sono quelli del tipo (`object/schema/loader_object.py`); un campo che l'oggetto non ha rende falsa la condizione |
| `isweather` | il cielo: 0 limpido, 1 nuvoloso, 2 pioggia, 3 fulmini |
| `isday`, `ismonth` | giorno (0-34) e mese (0-16) del calendario di gioco |
| `ovnum`, `objtype` | vnum e tipo (`WEAPON`, `arma`, il numero del tipo, anche con confronto: `">= 5"`) dell'oggetto dell'evento (`$o`) |
| `age`, `numclass`, `manaprcnt`, `moveprcnt`, `goldbank`, `isgroupnumber` | anni (solo giocatori, con gli oggetti `APPLY_AGE`), numero di classi, percentuale di mana / movimento, monete in banca (solo giocatori), membri del gruppo (anche fuori stanza; 1 se solo) |
| `stat` | mappa `str\|int\|wis\|con\|dex\|cha: confronto` (`{str: "> 15"}`) |
| `hasmonoclass` | ha la classe: id (`thief`) o numero 0-11 (mago, chierico, guerriero, ladro, druido, monaco, barbaro, stregone, paladino, ranger, psionico; il necromante non c'e'; il psionico esiste solo con l'estensione `psionic`) |
| `ischarmed`, `ismounted`, `isflying`, `isfollow` | `CHARM`, in sella, `FLYING`, segue qualcuno che e' nella sua stanza (`true`/`false`) |
| `iskiller` | e' un giocatore segnato come assassino (`PLR_KILLER`) |
| `isresistant`, `isimmune`, `issusceptible` | tipo di danno: `FUOCO`, `FREDDO`, `ELETTRICITA`, `ENERGIA`, `VELENO`, `ACIDO`, `RISUCCHIO`, `ARMI_SMUSSATE`, `ARMI_DA_TAGLIO`, `ARMI_A_PUNTA`, `INCANTARE` o un nome di `ResistanceFlags`; `isimmune` anche `NON_MAGICO`, `+1`..`+4` (immunita' alle armi) e `BLOCCO` (haste e slow non hanno effetto); razza, prototipo, oggetti e magie |
| `isholding`, `iswearing` | vnum di un oggetto impugnato / afferrato / luce, o indossato in qualunque posizione |
| `ovnuminv`, `ovnumwear`, `ovnumcarry` | mappa `vnum: confronto` sugli oggetti in inventario / indossati / entrambi di chi e' guardato |
| `hashit`, `washit`, `ifsaves` | `hashit`: un tiro per colpire contro l'avversario (`$T`, o chi combatte) riesce; `washit`: nel `fightwashit` di un oggetto, per chi lo porta; `ifsaves`: tiro salvezza contro gli incantesimi (un tiro a ogni verifica) |

`isgood`/`isneutral`/`isevil` sono `alignment`; `rand(n)` e' `chance`. **Non fatte**: `isnull($NUM)` e `$NUM` (il significato in MUDProg
non e' chiaro; lo stesso per `$m $M`), `objval#` come indice (c'e' `objval` con i nomi dei campi del tipo), `ovnumwearalways`, `ovnumcarryalways`, `ocutwield`, `odugwield`,
`isaffected` con le alterazioni (c'e' `has_effect`), `isinhell`, `onastral`, `isnpcnocavpers`, `trasplevel`, `lagpgtime`,
`lagmobtime`, `checkdex`, `savevorpal` (il significato non e' chiaro), `curtime` (c'e' `time`), `orand`, `mobknown`, `clancastle` (i clan non hanno
ancora una sede), `test`/`test2` (ci sono le variabili persistenti `pvar`, ma non sui mob, oggetti e stanze), `iscarrying` (c'e' `carries`).

`clan`, `clanlevel` e `milclanlevel` ci sono con l'estensione `clan` (`docs/clan.md`): `clan: abc` (la sigla di chi e' guardato, o il `clan_id` di un mob; una lista:
uno qualunque; `none`: nessun clan), `clanlevel: ">= 2"` e `milclanlevel: ">= 1"` (livello sociale e militare, 0 senza clan; un mob non ne ha).

`isfavorpc`, `isfavorprofile` e l'azione `mpfavor` ci sono con l'estensione `favor` (`docs/favori.md`).

Esempio con `or` e `/`:

```yaml
- if: {or: [{name: "/ ladro"}, {gold: "> 1000"}, {alignment: evil}], is_player: true}
  then: [say Non mi fido di te, $n.]
```

Una guardia che attacca gli assassini, sia chi entra sia chi e' gia' li' (in un `random` non c'e' `$n`: lo sceglie `who: any`):

```yaml
triggers:
  - type: random
    actions:
      - if: {who: any, iskiller: true}
        then:
          - emote si lancia su $N urlando!
          - mpkill $n
```

## Condizioni e azioni scritte in Python

Un'estensione (`docs/estendere.md`) puo' aggiungere condizioni agli `if:` e azioni ai trigger, senza toccare il motore (`trigger/registry.py`,
esportati da `pachimud.api`):

```python
from pachimud.api import trigger_action, trigger_condition

@trigger_condition("bardo_esperto")          # YAML: - if: {bardo_esperto: 5}
def bardo_esperto(value, ctx, who) -> bool:  # value = il valore YAML della chiave; who = $n (o il mob con `who: i`)
    return who is not None and who.levels.get("bardo", 0) >= int(value)

@trigger_action("eco")                       # YAML: - eco $n canta come un veterano.
def eco(args, ctx) -> bool:                  # args = le parole dopo il nome, con le variabili $x gia' espanse
    ctx.actor.message("L'eco ripete: " + " ".join(args))
    return True
```

- `ctx` e' il `Ctx` del motore: `owner` (mob, oggetto o stanza che ha il trigger), `actor` (`$n`), `room`, `text`, `item`, `srv`.
- Una condizione ritorna vero/falso e si combina in "e" con le altre chiavi dello stesso `if` (e dentro `or:`). Un'azione ritorna `False` solo per
  fermare il resto del trigger (come `mppurge self`); `True` o `None` continuano. Un'eccezione e' loggata: la condizione vale falso, l'azione non fa nulla.
- Le azioni valgono per mob, oggetti e stanze (a chi non e' un mob manca il corpo: usa `ctx.room`, non `owner.room`). Hanno la precedenza sui comandi
  dei mob, per questo il nome non puo' coincidere con un comando gia' registrato.
- I nomi sono minuscoli (`[a-z][a-z0-9_]*`) e **non possono coincidere con quelli di serie** (le chiavi di `if:`, `mpecho*`, i comandi MP e
  quelli gia' registrati): il decoratore alza `ValueError`. Prefissare col nome del pacchetto (`pacco_eco`) evita anche i conflitti fra estensioni.
- `pachimud validate` li riconosce (se l'estensione e' in `extensions:`): senza registrazione resta `trigger-condition-unknown` /
  `trigger-command-unknown`. Nei test `pachimud.api.isolated_registries()` li toglie a fine blocco; `unregister_trigger_condition|action` per toglierli a mano.
- `validate` non conosce il tipo del valore di una condizione Python: se serve, controllarlo dentro la funzione.

## Limiti e interruttore (`triggers:` in pachimud.yaml)

- `enabled: false` spegne tutto.
- `max_depth` (3): trigger dentro trigger (un mob che parla ne fa scattare un altro) si fermano a questa profondita'.
- `max_actions_per_pulse` (30): azioni per possessore e per tipo di evento tra un giro dei mob e l'altro (anche quelle di `random` di oggetti e stanze); le altre sono scartate (log).
- `max_spawned` (20): esemplari massimi nel mondo di un mob o oggetto creato da `mpload` (un trigger che si ricarica da solo non riempie il mondo).
- `max_call_depth` (5): `mpcall` uno dentro l'altro. `max_delay_seconds` (60) e `max_delayed` (10): attesa massima di un `mpdelay` e comandi in attesa per possessore.
- `max_give_exp` (10.000.000) e `max_give_money` (1.000.000): il massimo di un solo `mpgiveexp`/`mpgivemoney` (con `gmul` a
  ciascuno, con `gdiv` il totale prima di dividerlo). Un valore piu' alto si riduce al tetto con un avviso nel log (comando, valore, mob/oggetto/stanza col vnum, stanza e
  zona); `pachimud validate` avvisa (`trigger-give-capped`) se un trigger scrive un numero piu' alto. I tetti non possono superare
  2.147.483.647, l'intero a 32 bit delle colonne del database. Numeri negativi o non numerici non danno nulla (avviso `non eseguibile`).

Il giro `random` di stanze e oggetti avviene ogni giro dei mob: guarda solo le stanze con un trigger `random` e, se qualche
prototipo ne ha uno, scorre il mondo cercando quegli oggetti (nessuna lista da mantenere).

## Ricarica a caldo

`zone.reload` (livectl) e `reloadzone` rileggono i YAML: stanze, mob e oggetti della zona sono ricreati coi trigger nuovi. I mob e gli
oggetti che restano (di altre zone, addosso a un giocatore) ricevono comunque i trigger aggiornati senza essere rigenerati: ai mob si
ricopiano dal prototipo, agli oggetti si riaggancia il prototipo nuovo. `content.reload` non tocca il mondo e quindi nemmeno i trigger.

## Validazione

`pachimud validate` (messaggi `trigger N`, base 0): tipo sconosciuto, `actions` vuote, `hitprcnt`/`bribe` senza numero, `if` troppo
annidati (`schema`); `trigger-command-unknown`, `trigger-variable-unknown`, `trigger-condition-unknown` (chiave non prevista),
`trigger-condition-invalid` (confronto non valido, tipo di oggetto o di danno sconosciuto, vnum non numerico, nome di `var` non valido, `time` fuori da 0-23, `who: i` fuori da un mob), `trigger-type-not-allowed` (es.
`death` su un oggetto), `race-unknown` / `class-unknown` nelle condizioni, `trigger-effect-unknown` (avviso: `has_effect` non e' in
`AffectedByFlags`, ma una magia YAML puo' definirne di suoi). Comandi MP: `trigger-command-invalid` (sintassi sbagliata, `mpforce $n`,
MP dentro `mpat`/`mpforce`, `mppurge self` in un oggetto o stanza), `trigger-room-missing` / `trigger-quest-missing` (id di quest inesistente in `mpquest` o in `quest:`), `trigger-mob-missing` / `trigger-object-missing` (vnum inesistente di
`mptransfer`, `mpgoto`, `mpat`, `mpload`, `mpopen`, `mpclose` e delle condizioni `mobexists`, `mobinroom`, `ovnum*`, `objexists`), `trigger-command-unknown` anche per il comando interno di `mpat`/`mpforce` e per `mpgoto`/`mpkill`/`mpforce` in oggetti e stanze. Un
argomento numerico con una variabile (`mpgivemoney $n ${premio}`, `mpgoto ${stanza}`, `mpdamage $n ${dadi}d6`) si sa solo in gioco:
`validate` lo accetta senza avvisi (anche con `--strict`: il contenuto funziona e non c'e' niente da correggere) e non cerca il vnum;
se in gioco non e' un numero il comando non parte, con l'avviso `non eseguibile` nel log. Dove serve una parola (`gmul`, `mob|obj`,
`give`...) una variabile resta un errore. Gli schemi JSON (`mobs.json`, `objects.json`, `rooms.json`)
descrivono i campi per l'editor.

### Variabili persistenti dei giocatori

`mpsetvar <chi> <nome> <valore>`, `mpaddvar <chi> <nome> <numero>` e `mpunsetvar <chi> <nome>` scrivono sul **giocatore** (colonna `trigger_vars` del
personaggio: restano dopo l'uscita e il riavvio, vanno col backup); `pvar` le legge:

```yaml
- if: {pvar: {drago_fase: "< 2"}}
  then: [mpaddvar $n drago_fase 1, say Prima prova superata, $n.]
```

Non c'e' una sostituzione `${nome}` per queste variabili (solo per quelle di chi ha il trigger). Un mob, un oggetto o una stanza hanno le loro variabili in memoria (`mpset`).

### Programmi richiamati

Un trigger puo' avere un `id` e un altro trigger dello stesso possessore lo esegue con `mpcall <id>`; per le azioni condivise fra possessori (anche di zone diverse) si
scrivono **programmi** in un file `program*.yaml` di una zona (qualunque cartella della zona, come `quest*.yaml`):

```yaml
programs:
  - id: bentornato
    actions:
      - say Bentornato, $n.
      - if: {pvar: {visite: "> 3"}}
        then: [say Ti vedo spesso da queste parti.]
```

`mpcall bentornato` esegue le azioni con lo stesso contesto di chi lo richiama (`$n`, `$i`, `mpset`...). Prima si cerca un trigger con quell'`id` del possessore,
poi un programma con quell'id nel mondo. I richiami uno dentro l'altro si fermano a `max_call_depth` (5), con un avviso nel log; le azioni contano sul
limite `max_actions_per_pulse` del possessore. I programmi si rileggono alla ricarica di una zona. `pachimud validate` controlla gli id (`trigger-id-duplicate`,
`trigger-call-missing`) e le azioni dei programmi come quelle di un mob (un oggetto o una stanza che richiama un programma con comandi da mob li vede loggare un avviso).

## Roadmap

1. (fatta) mob: speech, greet, give, random, death; azioni semplici; limiti anti-loop.
2. (fatta) `fight`, `hitprcnt`, `act`, `tell`, `bribe`; `if`/`else` con condizioni di base; oggetti e stanze.
3. (fatta) `random` di oggetti e stanze, ricarica a caldo, comandi MP per i mob, condizioni `time`, `is_night`, `is_fighting`,
   `has_effect`, `vnum`.
4. (fatta, F10.4) altre funzioni di verifica, variabili `$N $D $I $T...`, eventi `listen`, `exit` su mob/oggetti, `greet`/`fight`/`fightwashit`
   su oggetti, `wield`/`throw`/`remove`/`put`/`open`, `ocommand`/`rcommand`, `command` dei mob; comandi `mpechozone`... `mpposition`, `block`.
5. (fatta, F9.2) eventi `all_greet`, `entry`, `command`; variabili di stato; `mptransfer all/group`; comandi MP per oggetti e stanze; mob come attori.
6. (fatta, F12.31) variabili persistenti dei giocatori, programmi richiamati (`mpcall`), `mpdelay`, altre condizioni e comandi MP (vedi sopra).
7. Altri eventi: `time` (c'e' `hour`).

## Limiti attuali

In `act` il testo e' quello tradotto nella lingua del mob; `$n` e' chi ha fatto l'azione, quando il messaggio ne ha uno. Le variabili di stato di mob, oggetti e stanze non sono persistenti (quelle dei giocatori si').
`fightrnd_prog` e `fight_prog` sono un solo `fight` (a ogni round). `exit` di un mob/oggetto/stanza scatta quando
qualcuno lascia la stanza, anche trasferito con `mptransfer`; non con `mpgoto` e `mpat`, che sono silenziosi.
