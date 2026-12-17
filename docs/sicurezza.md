# Sicurezza del server e protocolli

Difese contro gli abusi (`security:`) e protocolli telnet opzionali (`protocols:`) di `pachimud.yaml`. Il codice sta in
`src/pachimud/server/security.py` e `server/protocols.py`. Tutti i contatori sono **in memoria**: scadono da soli e si
azzerano al riavvio.

## `security:`

Di serie tutto è acceso con valori pensati per non dar fastidio ai giocatori. `enabled: false` spegne ogni controllo.

| Chiave | Default | Cosa fa |
|---|---|---|
| `login_max_failures` | 5 | Password sbagliate dallo stesso IP, entro `login_window`, che lo bloccano |
| `account_max_failures` | 10 | Password sbagliate per lo stesso account, da qualunque IP, che lo bloccano (attacchi da molti IP) |
| `login_window` | 600 | Secondi in cui si contano gli errori |
| `login_lockout` | 300 | Primo blocco in secondi; ogni blocco ripetuto **raddoppia** l'attesa |
| `login_lockout_max` | 3600 | Attesa massima |
| `max_connections_per_ip` | 10 | Connessioni contemporanee dallo stesso IP (0 = nessun limite) |
| `max_accounts_per_ip_hour` | 5 | Account creabili da un IP in un'ora (0 = nessun limite) |
| `commands_per_second` | 10 | Comandi al secondo di una connessione (0 = nessun limite) |
| `command_burst` | 30 | Comandi in raffica ammessi prima che il limite scatti |
| `flood_disconnect` | 100 | Comandi scartati di fila oltre i quali la connessione viene chiusa (0 = mai) |
| `max_line_length` | 1024 | Caratteri massimi di una riga in ingresso; il resto viene ignorato |
| `max_tracked` | 2000 | Indirizzi (e coppie account+IP) con errori di login tenuti in memoria; oltre si buttano le voci scadute, poi le più vecchie non bloccate (minimo 10) |
| `exempt_ips` | `127.0.0.1`, `::1` | Indirizzi mai bloccati per i tentativi di login né per il numero di connessioni |

### Come funziona

- **Login.** Una password sbagliata conta per l'IP e per l'account. Al 5° errore dell'IP (o al 10° dell'account) il blocco dura
  `login_lockout` secondi, poi 2×, 4×… fino a `login_lockout_max`. Durante il blocco anche la password giusta viene rifiutata e
  le nuove connessioni da quell'IP ricevono il messaggio e vengono chiuse. Un login riuscito azzera il contatore
  dell'account, non quello dell'IP, che scade dopo `login_window`. Un nome di
  account che non esiste non conta come errore (porta alla creazione). Le password non finiscono mai nel log.
- **Account e IP insieme.** Il contatore dell'account vale per la coppia account+IP: chi sbaglia da un indirizzo blocca l'account
  solo da quell'indirizzo, cosi' un estraneo non puo' chiudere fuori il proprietario (immortali compresi). Chi prova molti
  account dallo stesso IP e' fermato dal contatore dell'IP; un attacco distribuito su molti indirizzi no (ogni IP ha i suoi
  `account_max_failures` tentativi).
- **Comandi.** Ogni connessione ha un "secchio di gettoni": `commands_per_second` gettoni al secondo fino a `command_burst`.
  Un comando senza gettone viene scartato (il giocatore vede «rallenta» una volta per raffica). Dopo `flood_disconnect`
  scarti di fila la connessione viene chiusa. **Gli immortali non sono limitati.**
- **Esenzioni.** `exempt_ips` (di serie solo localhost) non viene mai bloccato per i login falliti né per il numero di
  connessioni, ne' limitato nella creazione di account, così uno sviluppatore non si chiude fuori da solo. Il blocco per
  account vale comunque. Il limite dei comandi non guarda `exempt_ips`: vale per tutti i giocatori mortali.
- **Log.** Ogni blocco, rifiuto di connessione e disconnessione per raffica è un `WARNING` con IP e nome dell'account.

### Dietro un proxy o Docker

L'indirizzo è quello del **socket**: telnet non ha header e quello che dice il client non viene mai creduto. Quindi:

- con la porta pubblicata da Docker (`PACHIMUD_PORT`) i client **esterni** mantengono il loro IP; chi si collega dall'host
  stesso (`telnet localhost`) può comparire con l'IP del gateway della rete Docker (es. `172.x.x.1`), non con `127.0.0.1`;
- dietro un proxy TCP (HAProxy, nginx `stream`, un tunnel SSH) tutti i client sembrano **uno solo**: il limite per IP
  (`login_max_failures`, `max_connections_per_ip`, `max_accounts_per_ip_hour`) colpirebbe tutti insieme. In quel caso alza i
  limiti per IP o metti l'IP del proxy in `exempt_ips` (e lascia il blocco per account, che non dipende dall'IP). Meglio: usa il
  **protocollo PROXY** (sotto).

#### Protocollo PROXY (v1 e v2)

`protocols.proxy_protocol_from: ["10.0.0.1"]` elenca gli indirizzi dei proxy che anteporranno l'intestazione PROXY (HAProxy `send-proxy` o
`send-proxy-v2`, nginx `stream` con `proxy_protocol on`). Da quei socket il server legge l'intestazione prima del telnet e usa l'IP
dichiarato per limiti, blocchi e log; senza intestazione valida chiude la connessione. Da qualunque altro indirizzo l'intestazione non conta
(è solo testo): per questo l'elenco deve contenere solo proxy tuoi, e la porta del gioco non deve essere raggiungibile direttamente da
fuori, altrimenti chi si collega ai proxy fidati dichiara l'IP che vuole. Vuoto (di serie) = spento. Non offre TLS: il terminatore
TLS resta il proxy. Codice: `server/protocols.py` (`proxied_server`, `parse_proxy_header`).

## `protocols:`

### MSSP

`protocols.mssp` (acceso di serie) risponde ai siti di elenco dei MUD con i dati del server. Sono automatici `NAME`
(`server_name`), `PLAYERS` (senza gli immortali con `invisible`), `LANGUAGE` (dalla lingua `default_language`, se
`language` è vuoto), `UPTIME` (avvio del server, secondi unix), `PORT`, `CODEBASE` (`PachiMud <versione>`) e valori
fissi (`FAMILY`, `GENRE`, `GAMEPLAY`, `STATUS`, `ANSI`, `UTF-8`, `GMCP`, `MCCP`); si configurano `hostname`, `website`,
`contact` (pubblico: mettilo solo se vuoi), `language` e `created`. Con `variables:` si aggiungono altri campi o si
sostituiscono quelli calcolati (valore vuoto = toglie il campo). Il server offre `WILL MSSP` appena parte la sessione e
invia i dati quando il client risponde `DO MSSP` (se l'aveva già chiesto, subito).

### MCCP2

`protocols.mccp` (acceso di serie) comprime l'output per i client che lo chiedono: il server offre `WILL MCCP2` e lo attiva
solo se il client risponde `DO`; chi non lo negozia riceve testo in chiaro come prima. Dentro TLS la compressione resta spenta.
`mccp: false` rifiuta ogni offerta di compressione.
L'offerta parte solo se il client ha accettato almeno un'opzione all'inizio (così fa `telnetlib3`): a un client che rifiuta
`TTYPE` e non accetta altro MCCP2 non viene proposto, e riceve testo in chiaro.

**MCCP3** (il client comprime quello che scrive) non e' offerto, e a un `DO MCCP3` il server risponde `WONT`: in `telnetlib3`
5.0.2 perde dati. Il server attiva la decompressione solo a fine pacchetto, quindi i byte compressi che arrivano insieme a
`IAC SB MCCP3 IAC SE` li legge in chiaro e poi chiude la decompressione (`MCCP3 decompression error` nel log, il giocatore non riceve
piu' risposta); il client di `telnetlib3` a sua volta manda in chiaro le risposte che seguono `SB MCCP3` nello stesso pacchetto. Con il
server vero e il client di `telnetlib3` succedeva in 26 connessioni su 60. Quello che scrive un giocatore e' poco: senza MCCP3 non si
perde nulla (`server/protocols.py`, `TelnetServerMccp2`; test in `tests/integration/test_mccp.py`).

### Non attivi

**MSDP** non è attivo (GMCP copre `Char.Vitals`, `Room.Info`, `Char.Status`). Non ci sono websocket né webclient.
