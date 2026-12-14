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

- `lista` (`list`) all'agenzia: i mercenari presenti con classe, razza, livello, allineamento e costo orario.
- `assoldo <nome>` (`hire`): paghi subito la prima ora piu' la tassa (2 ore); il mercenario ti segue, nel gruppo, e prende gli ordini (`ordino`).
- Ogni ora-mud paghi il costo orario; se non hai i soldi, se sono passate 100 ore o se esci dal gioco, se ne va. `congedo <nome>` (`dismiss`) lo licenzia.
- Massimo contemporaneo: meta' dei seguaci del Carisma per eccesso, almeno 2 (un solo seguace: un solo mercenario).
- Solo se i giocatori collegati della tua categoria (media dei livelli: novizi, campioni, medi, esperti, adepti) sono al massimo 5.

## Non fatto / non chiaro

Il costo di un mercenario (qui lo scrive chi costruisce), l'agenzia di Alghisya e i mercenari generati a rotazione («mediamente migliori»), il comando `mercenari`, i mercenari di clan (`clmercenario` e' altrove). Il «pagamento dall'inventario» e' preso dalle monete.
