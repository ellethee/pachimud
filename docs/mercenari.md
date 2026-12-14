# Mercenari

**Estensione opzionale**: `extensions: [pachimud.extras.mercenary]` in `pachimud.yaml` (codice in `src/pachimud/extras/mercenary/`, schema in
`docs/estensioni-opzionali.md`). Spenta, il campo `mercenary:` e' una chiave sconosciuta (avviso di `validate`), `hire`/`dismiss` e la spec
`agente_mercenari` non esistono. Lo stato di un assoldo e' in `Mob.ext`, senza tabelle: nessuna migrazione.

```yaml
mobs:
  - vnum: 400062
    spec: agente_mercenari       # l'agente dell'agenzia (nella stessa stanza dei mercenari)
  - vnum: 400063
    flags: [SENTINEL]
    mercenary: {cost: 10}        # monete d'oro per ora-mud
```

- `mercenari` (`mercenaries`), ovunque: i tuoi mercenari (livello, costo orario, ore di servizio rimaste) e, se sei all'agenzia, anche quelli disponibili.
- `lista` (`list`) all'agenzia: i mercenari presenti con classe, razza, livello, allineamento e costo orario.
- `assoldo <nome>` (`hire`): paghi subito la prima ora piu' la tassa (2 ore); il mercenario ti segue, nel gruppo, e prende gli ordini (`ordino`).
- Ogni ora-mud paghi il costo orario; se non hai i soldi, se sono passate 100 ore o se esci dal gioco, se ne va. `congedo <nome>` (`dismiss`) lo licenzia.
- Massimo contemporaneo: meta' dei seguaci del Carisma per eccesso, almeno 2 (un solo seguace: un solo mercenario).
- Solo se i giocatori collegati della tua categoria (media dei livelli: novizi, campioni, medi, esperti, adepti) sono al massimo 5.

## Agenzia a rotazione

Il campo `agency:` dell'agente (`agente_mercenari`) fa generare mercenari al posto di quelli scritti a mano (che restano validi):

```yaml
  - vnum: 400062
    spec: agente_mercenari
    agency: {pool: [400070, 400071, 400072], slots: 3, rotate_hours: 6, cost_per_level: 2, level_bonus: 2}
```

- `pool`: i prototipi (classe, razza, statistiche) da cui nascono; `slots`: quanti ne offre l'agenzia.
- Ogni `rotate_hours` ore-mud i generati non assoldati se ne vanno e ne nascono `slots` nuovi, presi a caso dal `pool`.
- Livello = media dei livelli del giocatore piu' forte collegato + `level_bonus` (al massimo 70); costo orario = livello x `cost_per_level`.
- Senza giocatori collegati non ruota (si riprova all'ora dopo). I mercenari assoldati non sono toccati dalla rotazione.

## Non fatto / non chiaro

Il costo dei mercenari scritti a mano (lo scrive chi costruisce) e la tassa/paga come nel manuale (valori di questo motore); un'agenzia in piu' (il mondo e' solo di prova). I mercenari di clan sono in `clanmerc` (estensione clan). Il «pagamento dall'inventario» e' preso dalle monete. I generati non sopravvivono al riavvio (come ogni mercenario).
