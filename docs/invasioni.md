# Invasioni di zona

Codice in `src/pachimud/invasion/` (`schema.py`, `service.py`), comando in
`command/invasion.py`, controlli in `content/invasioncheck.py`.

## Come funziona

- Ogni giorno (data locale del server) si estrae un calendario: da 1 a `invasions.per_day` invasioni (massimo 4), ognuna in una fascia della
  giornata, mai sovrapposte. Il calendario dipende solo dalla data: un riavvio lo ritrova uguale (un'invasione gia' finita non riparte, una
  in corso riparte dall'inizio se non e' ancora scaduta).
- `warning_minutes` prima dell'inizio c'e' un messaggio di sistema a tutti; all'inizio e alla fine altri due. Chi entra nella zona invasa
  (a piedi, da un portale, dalla wild...) o ci si trova quando comincia riceve un avviso, salvo `imposto noavvisizona si`.
- All'inizio escono a caso alcuni dei tipi di invasore dell'invasione, ognuno in un numero a caso tra `min` e `max`, nelle stanze d'ingresso.
  Sono aggressivi (il flag `aggressive` si aggiunge se manca) e ignorano novizi e campioni, a meno che non siano questi ad attaccare.
- Dura al massimo `duration_minutes` (30); finisce prima se tutti gli invasori sono morti. Quelli rimasti spariscono.
- Ogni invasore ucciso vale `scalps` frazioni di scalpo, divise in parti uguali tra i giocatori del gruppo di chi l'ha ucciso presenti in
  stanza, con una quota in piu' (20%) per chi ha dato il colpo di grazia (da solo: 1.00; in due: 0.60 e 0.40).
- A fine invasione chi e' connesso riceve gli scalpi interi; la rimanenza resta sul personaggio e si somma alla prossima invasione.
  Chi era scollegato perde le frazioni. Massimo 10.000 scalpi.
- Gli obiettivi di profilo `vigilante` (difesa da un'invasione) e `asportatore_di_scalpi` (scalpi ottenuti) contano ma non hanno traguardo.

## Comandi

`invasioni` (`invasions`):

| Comando | Effetto |
|---|---|
| `invasioni info` | i rapporti di oggi: invasioni finite, in corso e in preavviso (le future non si sanno) |
| `invasioni statistiche` (`stats`) | scalpi in possesso, scalpi ottenuti in tutto, invasioni a cui si e' partecipato |
| `invasioni lista` (`list`) | i premi acquistabili; serve un mob con `spec: fabbro` nella stanza |
| `invasioni compro <premio>` (`buy`) | spende gli scalpi e consegna l'oggetto; stessa condizione |

## Configurazione (`pachimud.yaml`)

```yaml
invasions:
  enabled: true
  per_day: 4          # 0-4
  warning_minutes: 5  # preavviso
```

## Definire un'invasione (YAML)

Un file `invasion*.yaml` nella cartella della zona che viene invasa (il nome mostrato e' quello della zona se manca `name`):

```yaml
invasions:
  - id: saed                      # unico nel mondo
    name: "La citta' di Saed"     # opzionale
    entry_rooms: [1001, 1040]     # dove compaiono gli invasori
    weight: 1                     # peso nell'estrazione della zona
    duration_minutes: 30          # al massimo 30
    invaders:                     # prototipi dei mob (di solito in una zona di soli prototipi)
      - {mob: 9001, min: 2, max: 6, scalps: 1.0}
      - {mob: 9002, min: 1, max: 2, scalps: 3.0}
rewards:                          # premi del mastro fabbro (mob con `spec: fabbro`)
  - {id: borchia, object: 9100, cost: 5}
```

Schema: `uv run pachimud json-schema` genera `invasions.json`. `uv run pachimud validate` controlla id doppi, stanze d'ingresso (esistenti e
della zona), prototipi degli invasori e oggetti dei premi (`invasion-*`).

## GMCP

Pacchetto `Invasion.Info` del client grafico italiano (si manda se cambia, e come risposta a `Invasion.Info.Get`): `zona_invasa` (nome o `nessuna`),
`minuti_inizio` (da quanti minuti dura quella in corso), `prox_invasione` (zona in preavviso o `nessuna`), `imminente` (0/1),
`ora_inizio_tra` (minuti all'inizio) e `ora_inizio_e` (`HH:MM`). Il significato dei campi e' dedotto dai nomi.

## Scelte

- Mob invasori, premi, prezzi, numero e potenza: li definisce chi costruisce. Nessuna invasione e'
  inclusa nei contenuti del pacchetto, quindi di base il calendario e' vuoto.
- La quota del colpo di grazia e' una costante (`KILLER_BONUS`): con 7 giocatori da' 0.31/0.11 invece di 0.28/0.02 (valori «indicativi»).
- Gli invasori non hanno un comportamento di assedio proprio: usano l'aggressivita' e il vagare dei mob normali.
- Mancano la riparazione degli oggetti e l'Occhio del Fabbro (9.7) e lo scalpo come oggetto.
