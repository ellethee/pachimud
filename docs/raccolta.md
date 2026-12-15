# Raccolta di materie prime (estensione `gather`)

Estensione opzionale (`extensions: [pachimud.extras.gather]`): il comando `gather` (`raccogli`) fa trovare erbe, minerali e legname nelle stanze coperte da un giacimento. Spenta, il comando non esiste. Alimenta l'obiettivo MASTRO RICERCATORE (contatore `raw_gathered`, traguardo 200 materie prime raccolte).

## Comando

`gather` (alias `raccogli`), in piedi. Ogni tentativo costa punti movimento e un'attesa (il comando e' `waits`); se trova qualcosa l'oggetto va nell'inventario e la scorta della stanza cala di uno. Esiti: trovato, niente di utile (il tentativo e' costato lo stesso), giacimento esaurito, troppo stanco, troppo carico (la scorta non cala), niente da raccogliere qui.

## Dati: `gather*.yaml` di zona

```yaml
deposits:
- id: bosco
  sectors: [FOREST]          # ogni stanza di quel terreno e' un giacimento a se', con la sua scorta
  rooms: [970102]            # e/o stanze precise; serve almeno una delle due liste
  yields: [{vnum: 970204, weight: 2}, {vnum: 970201}]   # prototipi di oggetti, sorteggio a peso
  chance: 60                 # % che un tentativo trovi qualcosa
  stock: 5                   # raccolte riuscite prima dell'esaurimento
  respawn: 600               # secondi dall'esaurimento alla scorta piena
  wait: 12                   # pulse di attesa per tentativo
  move: 5                    # punti movimento per tentativo
```

`pachimud validate` controlla gli identificatori, le stanze e i prototipi (`deposit-duplicate`, `deposit-room-missing`, `deposit-object-missing`). Le materie prime sono oggetti normali, di solito `RAW_MATERIAL`. L'esempio sta in `examples/gather/zones/` (zona `raccolta` con tre stanze e `gather.yaml`, zona `raccolta-materie` di soli prototipi): per provarlo si mette quella cartella in `extra_definition_paths`; l'estensione da sola non aggiunge zone al mondo.

## Scelte di design (inventate, da correggere)

- Il primo giacimento del catalogo che copre la stanza (per vnum o per terreno) vince.
- La rinascita e' calcolata al momento del tentativo (nessun giro al secondo): la scorta torna piena `respawn` secondi dopo l'ultima raccolta che l'ha esaurita.
- Nessuna abilita' ne' livello minimo: solo probabilita', movimento e attesa. La scorta e' per stanza, non per personaggio.
- I giacimenti non sono collegati al mercato (`market`): quella estensione ha il suo `market collect` per le materie prime a terra.

## Limiti

Scorte in memoria (un riavvio le riempie); nessuna attrezzatura richiesta; nessun testo diverso per tipo di materia; lo schema JSON (`pachimud json-schema`) non e' stato rigenerato.
