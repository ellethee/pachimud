# Cavalcature personali e stalle

Prezzi, percentuale di «Perfetto» e colori li scrive chi costruisce.

## Mob stalliere e cavalcature

```yaml
mobs:
  - vnum: 400060
    spec: stalliere              # richiede il campo stable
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

`pachimud validate`: `stable-mount-missing`, `stable-mount-flag`, `stable-quest-missing`. Schema in `mount/schema.py` (`mobs.json`).

## Per il giocatore

- Nella stanza dello stalliere: `lista` (`list`) e `compro` (`buy`) una cavalcatura. Servono Cavalcare e la quest richiesta; al massimo 8 cavalcature, una alla volta in circolazione.
- `cavalcatura lista | chiamo [nome] | congedo | nome <testo> | colore [numero] | statistiche | sacrificio <nome>` (`steed`).
  Si richiama solo nelle stanze con uno stalliere (i «box»); la cavalcatura e' un seguace. Dopo 30 minuti reali dal congedo torna con tutti i punti, prima con quelli rimasti.
- `lego <cavalcatura>` (`tie`): la lega, resta ferma e solo chi l'ha legata la monta (si slega montandola).
- Una cavalcatura personale la monta solo il padrone, nessun giocatore puo' attaccarla; se la uccide un mob diventa «morta» e si riacquista a meta' prezzo.
- `ordino <cavalcatura> segui cavaliere` funziona senza gruppo, a chi la sta montando.
- `cavalcatura chiamo` funziona anche in wilderness (`docs/wild.md`), oltre che ai box delle stalle.
- Il flag `PERSONAL_MOUNT` e la spec `stalliere` sono attivi. Persistenza: colonna JSON `player_character.personal_mounts` (migrazione `e6b2c8d4f1a9`).

## Non fatto

Finimenti e `cavalcatura equipaggiamento` (negozio di finimenti, sella), assicurazione (`cavalcatura assicurazione`, banca della Capitale), potenziamenti col cibo, rune per alcune cavalcature, cavalcature «sbloccate» da obiettivi, combattere a cavallo (abilita' `Combattere a cavallo`, bonus, sella), fuga automatica al box, cavalcature affittabili (`affitto`/`congedo` nelle stalle), autorizzazione degli Immortali ai nomi.
