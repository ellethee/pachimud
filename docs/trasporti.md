# Trasporti pubblici

Tariffe e durata della sosta le scrive chi costruisce.

## File e schema

Un file `transport*.yaml` nella cartella di una zona; schema in `transport/schema.py`, JSON Schema `transports.json` (`pachimud json-schema`).

```yaml
transports:
  - id: ravn_linea1            # parola unica nel mondo
    name: Linea 1 di Ravnfjord
    kind: coach                # coach (carrozza) | ferry (battello)
    vehicle_room: 400090       # la stanza del mezzo: ha il flag TRANSPORT
    stops: [400000, 400002, 400032]   # fermate in ordine: andata e ritorno
    stop_seconds: 12           # secondi reali di sosta a ogni fermata
    fare: 0                    # monete per salire (default 0)
    keywords: "carrozza coach" # parole per salire (default dal tipo: carrozza coach / battello ferry)
```

## Come funziona

- Il mezzo e' una stanza col flag `TRANSPORT` (non ha uscite); ogni `stop_seconds` secondi salta alla fermata dopo e, all'ultima, fa dietrofront.
  Chi e' alla fermata sente arrivare e ripartire il mezzo, chi e' a bordo sente dove si ferma.
- `enter carrozza` (o `battello`, o le parole della linea) alla fermata dove il mezzo e' fermo: si sale (pagando la tariffa); i seguaci in piedi salgono con te.
- `leave` (`esco`) a bordo: si scende alla fermata dove il mezzo e' fermo in quel momento.
- `route` (`percorso`) a bordo: la linea, le fermate con un segno su dove si trova il mezzo, il verso di marcia.

`pachimud validate`: `transport-duplicate`, `transport-room-missing`, `transport-vehicle-flag`, `transport-vehicle-shared`.

## Non c'e'

Orari di servizio, tariffe, battelli diversi dalle carrozze nel comportamento, tragitti con tempi di viaggio tra le fermate (il mezzo arriva subito).
