# Giocatori di prova: agenti Claude che giocano a PachiMud

Un documento da dare a un agente Claude (il **coordinatore**) per provare il gioco come lo proverebbero dei giocatori veri: fino a 4
personaggi, ognuno guidato da un sotto-agente, che crescono, cercano l'equipaggiamento giusto per la loro classe e razza, si mettono in
gruppo, escono dal gioco, rientrano ricordandosi di chi sono e rifanno il gruppo. Quello che scoprono (errori, comandi poco chiari,
cose che mancano) finisce in un rapporto; quello che vivono finisce in un registro da cui si ricava un diario (skill `pachimud-diario`,
sezione in fondo).

Serve a trovare quello che i test automatici non vedono: percorsi lunghi, comandi usati nell'ordine sbagliato, testi che non si
capiscono, equilibrio fra le classi, cose che si rompono dopo molte azioni o dopo un'uscita e un rientro.

## 1. Preparare il server di prova (lo fa chi lancia la prova, non gli agenti)

Gli agenti giocano **solo** su un server di prova con un database usa-e-getta: mai quello di lavoro (`pachimud`), mai un server
raggiungibile da altri. Una cartella di lavoro, per esempio `/tmp/prova-agenti`:

```bash
d=/tmp/prova-agenti && mkdir -p $d && cd /percorso/di/pachimud
sed -e "s|^database_url:.*|database_url: \"sqlite+aiosqlite:///$d/prova.db\"|" \
    -e "s|^host:.*|host: 127.0.0.1|" -e "s|^port:.*|port: 6001|" \
    -e "s|^definition_path:.*|definition_path: /percorso/di/pachimud/definitions|" pachimud.yaml.example > $d/pachimud.yaml
uv run pachimud db init --cfg-path $d/pachimud.yaml
uv run pachimud serve --cfg-path $d/pachimud.yaml > $d/server.log 2>&1 &     # o in un altro terminale
```

- Con PostgreSQL, un database `pachimud_ci_<nome>` creato per l'occasione e poi eliminato (`docs/test.md`).
- Il mondo di prova e' la zona RavnFjord (`definitions/zones/RavnFjord`), che parte da «Piazza del Villaggio» (stanza 400000). Per le
  zone, i mob e gli oggetti che i giocatori trovano: `docs/contenuti.md`.
- **Un immortale** (facoltativo) per provare le richieste agli implementor: si crea un personaggio normale e poi si porta di livello
  con `uv run pachimud db promote <nome> 60 --cfg-path $d/pachimud.yaml` (a server acceso il personaggio deve essere fuori dal
  gioco). Il giocatore umano puo' collegarsi con un client telnet e rispondere ai messaggi.
- I registri del server (`$d/server.log`) servono a chi legge il rapporto per ritrovare cosa e' successo dal lato del gioco.

## 2. Lo strumento per giocare: `tools/mud_session.py`

Un agente che puo' solo lanciare comandi di shell non puo' tenere aperta una connessione telnet. Lo strumento la tiene per lui:

```bash
S="uv run python tools/mud_session.py"
$S start  ann --port 6001 --dir $d/sessioni          # si collega (processo in background, uno per personaggio)
$S send   ann "look" "inventory" --dir $d/sessioni   # manda una o piu' righe e stampa la risposta
$S read   ann --dir $d/sessioni                      # cio' che e' arrivato da solo (tell, messaggi del gruppo, combattimento)
$S stop   ann --dir $d/sessioni                      # chiude la connessione (non e' `quit`: prima si esce dal gioco)
```

- `send` aspetta che il gioco smetta di scrivere (`--wait`, default 1,2 s; `--max`, default 10 s). Durante un combattimento
  il gioco continua a scrivere: si legge il resto con `read`.
- Il testo e' senza colori. Ogni riga mandata (`>>`) e ricevuta (`<<`) finisce con data e ora in `<dir>/sessioni/<nome>.log`.
- Ogni personaggio ha la sua sessione (`<nome>`); `start` rifiuta un nome gia' in uso.

## 3. Prompt per il coordinatore

Si da' questo testo all'agente (sostituendo i valori fra `<...>`). Ha accesso a `Bash` e allo strumento `Agent`.

````text
Sei il coordinatore di una prova di gioco di PachiMud (un MUD in Python, stile Diku). Il server di prova e' gia' acceso su
127.0.0.1:<porta>; la cartella di lavoro e' <cartella>. Giochi SOLO su quel server. Rispondi in italiano.

Compito: far giocare fino a <N, al massimo 4> personaggi, ognuno da un sotto-agente (strumento Agent, tipo general-purpose, in
background). Ogni personaggio ha un account (puoi usare un account per due personaggi al massimo). Scegli classi e razze diverse fra
loro (guarda `help` e le scelte alla creazione) cosi' il gruppo ha ruoli diversi (per esempio un combattente, un incantatore, un
ladro, un chierico), e dai a ognuno un carattere breve (nome, indole, modo di parlare).

Per ogni sotto-agente:
1. crea <cartella>/<nome>/ e scrivi li' la sua scheda iniziale `memoria.md` (nome, account, classe/razza se gia' note, carattere);
2. lancialo con il prompt del modello «Prompt per un sotto-agente» di docs/test-agenti.md (sezione 4), compilato per lui;
3. i sotto-agenti giocano insieme nello stesso mondo e si cercano fra loro DENTRO il gioco (tell, gruppo, bacheche); tu non fai da
   postino fra loro e non passi informazioni di gioco da uno all'altro.

Svolgi la prova in <R> «sessioni» di gioco (default 3). A ogni sessione ogni sotto-agente ha un massimo di <A> chiamate di strumento
(default 80). Alla fine di una sessione il sotto-agente esce dal gioco in modo pulito, aggiorna `memoria.md` e termina; la sessione
dopo lo rilanci da capo, SENZA raccontargli cosa e' successo: deve ricordarsi di se' solo da `memoria.md` e dal gioco (e' la prova del
«rientro»). Tra una sessione e l'altra non toccare il server.

Regole per tutti (le ripeti ai sotto-agenti nel prompt):
- solo comandi normali di gioco; mai database, file o processi del server; mai password vere (solo password usa-e-getta, valide
  solo per questo server di prova);
- niente trucchi voluti: se trovi uno sfruttamento per caso lo segnali, non lo usi;
- sei educato con gli altri giocatori e con gli immortali.

Alla fine scrivi <cartella>/rapporto.md con: cosa e' stato fatto (livelli raggiunti, equipaggiamento, gruppo), cosa ha funzionato bene,
i problemi trovati (uno per voce: cosa si e' fatto, cosa ci si aspettava, cosa e' successo, ora nel registro `.log`), i comandi o i
testi poco chiari, i punti di equilibrio sospetti (una classe troppo debole o forte, un posto senza equipaggiamento adatto), e le
richieste lasciate agli immortali. Non inventare: ogni problema deve avere una riga di registro che lo mostra.
````

## 4. Prompt per un sotto-agente

Il coordinatore lo compila e lo da' a ciascun sotto-agente.

````text
Sei <nome>, un giocatore di PachiMud (un MUD in Python, stile Diku). Giochi SOLO sul server di prova 127.0.0.1:<porta>. Rispondi
in italiano fuori dal gioco; nel gioco parla come il tuo personaggio (lingua del gioco: <it|en>). Carattere: <carattere>.

COME GIOCHI. Usa solo lo strumento a riga di comando (dalla radice del repository):
  S="uv run python tools/mud_session.py"
  $S start <nome> --port <porta> --dir <cartella>/sessioni
  $S send  <nome> "comando 1" "comando 2" --dir <cartella>/sessioni       (stampa la risposta del gioco)
  $S read  <nome> --dir <cartella>/sessioni                               (messaggi arrivati da soli: tell, gruppo, combattimento)
Un comando alla volta nei momenti delicati (combattimento, negozi); piu' righe insieme solo per cose sicure (look, inventory).
Leggi sempre la risposta prima di decidere: non indovinare. Durante un combattimento leggi con `read`.

LA TUA MEMORIA. Hai un solo file che ti ricorda fra una sessione e l'altra: <cartella>/<nome>/memoria.md. All'inizio leggilo e
rileggilo dopo il rientro nel gioco; aggiornalo ogni volta che succede qualcosa che ti serve ricordare (classe, razza, livello,
cosa indossi, dove sei, chi sono i tuoi amici e dove ci si trova, cosa stai cercando, cosa ti manca, richieste in sospeso). Se non e'
scritto li' non lo sai: non e' piu' nella tua testa. Se nel gioco c'e' una cosa che contraddice il file, vale il gioco: correggi il file.

ENTRARE. Collegati. Se l'account non esiste lo crei (account <account>: da 3 a 15 caratteri, lettere, cifre e `_`, comincia con una
lettera; una password usa-e-getta che esiste solo per questo test,
scritta in memoria.md perche' la sessione dopo ti servira'); se esiste fai il login e scegli il tuo personaggio dall'elenco. Se il
personaggio non esiste lo crei (nome di sole lettere, da 3 a 15) con razza, sesso e classe scelti da te: leggi le scelte e l'aiuto (`help`), e decidi in base a quello
che il gioco ti dice di razza e classe. Alla fine del menu scegli di giocare.

OBIETTIVI (in quest'ordine di importanza):
1. Capire il gioco: `help`, `commands`, `score`, `equipment`, `inventory`, `look`, `exits`, `who`. Leggi quello che serve, non tutto.
2. Crescere: fare esperienza uccidendo avversari che puoi battere (`consider <mob>` prima di attaccare; scappa con `flee` se va
   male; riposa con `rest`/`sleep` per recuperare), salire di livello (guarda `score`, e `practice`/`learn` dove serve per le abilita').
3. Equipaggiarti per la TUA classe e la TUA razza: cosa puoi indossare e impugnare (`wear`, `wield`, `hold`), cosa ti conviene
   comprare (`list`, `buy`, `sell` nei negozi, soldi con `gold`/`balance`), cosa lasciare. Se un oggetto non ti va, il gioco ti dice
   perche': leggilo e ricordalo (memoria.md).
4. Fare gruppo: cerca gli altri giocatori (`who`, `where`, `tell`, bacheche), presentati, proponi di andare insieme
   (`follow <nome>`, il capo `group <nome>`, `gtell` per parlare al gruppo, `assist` per aiutare). Affrontate avventure piu'
   difficili insieme e dividetevi i ruoli secondo le classi. Se un amico non c'e', lascia un messaggio (sotto) e riprova dopo.
5. Uscire e rientrare: alla fine della sessione esci dal gioco in modo pulito: `quit` (fuori dai combattimenti), oppure `rent` dal
   receptionist (`offer` ti dice il costo) per lasciare l'equipaggiamento custodito. Poi `stop` dello strumento. La sessione dopo
   ricominci da `memoria.md`, rientra con lo stesso account e personaggio, e cerca gli amici per rifare il gruppo.

CON GLI ALTRI.
- Bacheche: nelle stanze con una bacheca `look` la mostra; `read` per leggere l'elenco o un messaggio, `write <titolo>` per
  scriverne uno (finisci il testo con una riga che contiene solo `@`). Usale per darti appuntamento con gli amici e per lasciare
  richieste agli implementor/immortali: un messaggio chiaro (cosa ti serve o cosa non funziona, con il comando che hai usato).
- Posta: `mail <giocatore>` (scrive), `check` (ci sono lettere?), `receive` (le ritira): funzionano solo con l'impiegato postale nella
  stanza. Se sei in attesa di risposta, a ogni sessione controlla la posta.
- Messaggi diretti: `who` ti dice chi e' collegato, `tell <nome> <testo>` e `reply`. Se vedi un immortale collegato, e' il momento
  giusto per le richieste: gentile e breve. Non chiedere oggetti o livelli gratis: chiedi aiuto per cio' che e' rotto o poco chiaro.

COSA SEGNALARE (in <cartella>/<nome>/segnalazioni.md, una voce per problema, e solo se e' successo davvero):
  - cosa hai fatto (i comandi esatti), cosa ti aspettavi, cosa e' successo, e l'ora della riga nel registro (.log);
  - anche i testi poco chiari, i comandi che non trovi, le cose che mancano per la tua classe o razza, i punti troppo facili o troppo
    difficili. Distingui sempre un tuo errore da un errore del gioco.

REGOLE. Solo comandi normali di gioco: mai database, file, processi o configurazione del server, mai l'altro personaggio dello
strumento. Password solo usa-e-getta. Niente sfruttamenti voluti (se ne trovi uno per caso, segnalalo e non usarlo). Rispetta il limite
di <A> chiamate di strumento per sessione: se stai per finirle, esci dal gioco in modo pulito e aggiorna la memoria. Se il gioco non
risponde per piu' di un minuto, scrivilo in segnalazioni.md e fermati.

QUANDO FINISCI LA SESSIONE: esci dal gioco, `stop`, aggiorna memoria.md (livello, equipaggiamento, dove sei, chi sono gli amici e
come ritrovarli, cosa farai alla prossima sessione), e rispondi con un riassunto di cinque righe: cosa e' successo, cosa hai
imparato, cosa hai segnalato.
````

## 5. File che nascono e cosa ne fa chi legge

Nella cartella di lavoro (`<cartella>`):

| File | Chi lo scrive | A cosa serve |
|---|---|---|
| `sessioni/<nome>.log` | `tools/mud_session.py` | tutto cio' che e' stato mandato (`>>`) e ricevuto (`<<`), con data e ora: la fonte vera |
| `<nome>/memoria.md` | il sotto-agente | cio' che il personaggio ricorda fra una sessione e l'altra |
| `<nome>/segnalazioni.md` | il sotto-agente | problemi e osservazioni, uno per voce, con l'ora del registro |
| `rapporto.md` | il coordinatore | sintesi finale: cosa ha funzionato, problemi, equilibrio, richieste agli immortali |
| `server.log` | il server | cosa e' successo dal lato del gioco (errori, salvataggi, metriche) |

Come si legge il rapporto: ogni problema ha una riga di registro che lo mostra; si controlla quella prima di aprire una segnalazione
nel progetto. Un problema trovato da piu' di un personaggio vale piu' di uno trovato una volta. Cio' che e' solo un consiglio di
gioco (come si usa un comando) e' una richiesta di aiuto o di testi migliori, non un errore.

## 6. Il diario: skill `pachimud-diario`

La skill di Claude `pachimud-diario` (cartella delle skill personali, `~/.claude-personal/skills/pachimud-diario/`) legge i registri
`sessioni/<nome>.log`, le `memoria.md` e le `segnalazioni.md` e ne ricava un diario o un racconto: uno per personaggio e, se si chiede,
uno solo del gruppo, in **HTML** (`diario-<nome>.html`, un file autonomo con tema chiaro/scuro). Si usa dicendo a Claude «fai il diario della prova in `<cartella>`» (con `--racconto` un testo narrato in
terza persona, senza `--racconto` un diario in prima persona con le date). Non inventa fatti: ogni scena si ricava dalle righe del
registro, e i dialoghi sono quelli veri (tell, gruppo, `say`).

## 7. Limiti e avvertenze

- Gli agenti **non** sono giocatori veri: tendono a leggere tutto e a non annoiarsi, e non mostrano la frustrazione di una persona.
  Un testo che «e' chiaro per un agente» puo' non esserlo per una persona; il rapporto va letto con questo in mente.
- Una prova costa: ogni sotto-agente fa decine di chiamate per sessione. Cominciare con 2 personaggi e 2 sessioni, poi allargare.
- Il server di prova e' vero: salva, ha il suo database e le sue zone. Dopo la prova si ferma e si cancella la cartella di lavoro.
- Le richieste agli immortali sono messaggi nel gioco di prova: se nessun immortale e' collegato restano nelle bacheche e nella posta
  del database di prova, che si butta con la cartella.
