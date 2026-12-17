# Cavalcature personali e stalle

Prezzi, percentuale di «Perfetto» e colori li scrive chi costruisce.

## Mob stalliere e cavalcature

```yaml
mobs:
  - vnum: 400060
    # e' il campo `stable:` a farne uno stalliere: non serve altro
    stable:
      mounts: [{mob: 400061, price: 500}]   # mob con il flag PERSONAL_MOUNT
      min_ride: 86               # percentuale di `ride` per «Perfetto»
      quest: ravn_finimenti      # quest di zona richiesta («I finimenti di una cavalcatura»); omessa: nessuna
      name_cost: 0               # costo di `cavalcatura nome` / `colore`
      color_cost: 0
  - vnum: 400061
    flags: [PERSONAL_MOUNT]
    race_id: horse
```

Campi facoltativi di `stable`:

```yaml
    stable:
      mounts: [{mob: 400061, price: 500, rent: 10}]   # rent: monete per ora di gioco (`cavalcatura affitto`); 0 = no
      gear:                       # finimenti: uno per tipo (saddle, barding, bags) su ogni cavalcatura
        - {id: sella, slot: saddle, name: {it: una sella, en: a saddle}, price: 200, hp: 0, mv: 20, armor: 0, ride: 15, carry: 0}
      insurance_percent: 20       # costo dell'assicurazione in banca, in % del prezzo
      rune_hp: 20                 # bonus di ogni runa (estensione `runes`) e tetto
      rune_mv: 20
      max_runes: 5
```

Il cibo e' un oggetto `object_type: MOUNT_FOOD` con `hours` e `affects` (`HIT`, `MOVE`, `AC`, `HITROLL`, `DAMROLL`, punteggi).
In `pachimud.yaml`, `mounts.name_approval: true` fa approvare i nomi agli immortali.

`pachimud validate`: `stable-mount-missing`, `stable-mount-flag`, `stable-quest-missing`. Schema in `mount/schema.py` (`mobs.json`).

## Per il giocatore

- Nella stanza dello stalliere: `lista` (`list`) e `compro` (`buy`) una cavalcatura. Servono Cavalcare e la quest richiesta; al massimo 8 cavalcature, una alla volta in circolazione.
- `cavalcatura lista | chiamo [nome] | congedo | nome <testo> | colore [numero] | statistiche | sacrificio <nome>` (`steed`).
  Si richiama solo nelle stanze con uno stalliere (i «box»); la cavalcatura e' un seguace. Dopo 30 minuti reali dal congedo torna con tutti i punti, prima con quelli rimasti.
- `lego <cavalcatura>` (`tie`): la lega, resta ferma e solo chi l'ha legata la monta (si slega montandola).
- Una cavalcatura personale la monta solo il padrone, nessun giocatore puo' attaccarla; se la uccide un mob diventa «morta» e si riacquista a meta' prezzo.
- `ordino <cavalcatura> segui cavaliere` funziona senza gruppo, a chi la sta montando.
- `cavalcatura chiamo` funziona anche in wilderness (`docs/wild.md`), oltre che ai box delle stalle.
- Un mob vende cavalcature se ha `stable:` (la spec `stalliere` e' solo un nome descrittivo, facoltativo). Persistenza: colonna JSON `player_character.personal_mounts` (migrazione `e6b2c8d4f1a9`).

## Finimenti, assicurazione, affitto, cibo e rune

- `cavalcatura equipaggiamento [nome]`: senza nome elenca i finimenti addosso e quelli in vendita; con il nome li compra (dallo
  stalliere, per la cavalcatura in circolazione; quelli dello stesso tipo si sostituiscono senza rimborso). `armor` migliora la
  CA della bestia, `ride` si aggiunge a «Combattere a cavallo», `carry` al peso che il padrone porta in sella.
- `cavalcatura assicurazione [nome]`: in banca (stanza `BANK`). Se la cavalcatura assicurata muore torna alla stalla con i suoi
  finimenti e l'assicurazione si consuma; senza, diventa «morta» e i finimenti si perdono (le rune restano al riacquisto).
- `cavalcatura affitto [nome]`: dallo stalliere, anche senza Cavalcare ne' quest; si paga subito un'ora e poi a ogni ora di
  gioco. Finiti i soldi, con `congedo` o uscendo dal gioco torna alla stalla.
- `cavalcatura nutri <cibo>`: gli effetti durano le ore del cibo (in stalla il tempo non passa); un nuovo cibo sostituisce il vecchio.
- `runacavalcatura` (`runemount`, estensione `runes`): spende una runa sulla cavalcatura in circolazione, bonus permanente fino al tetto.
- In sella gli attacchi si dimezzano; l'abilita' `mounted_combat` (guerriero, paladino, ranger) ne ridà la parte della sua
  percentuale (a 100 nessun malus).
- Sotto il 25% dei punti ferita una cavalcatura che combatte fugge alla stalla.
- Nome e colore si cambiano solo dallo stalliere. Con `mounts.name_approval` il nome aspetta `cavalcatura approva <giocatore>` o
  `rifiuta` (rimborsa), con immortale e padrone connessi.
- Obiettivi STALLIERE e GESTORE DI MANEGGIO: si contano gli acquisti e i tipi diversi (il traguardo non e' definito).

## Non fatto

Bardature e borse sono solo bonus: le borse non contengono oggetti.
