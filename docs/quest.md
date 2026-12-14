# Quest di zona e missioni

Assegnatari di missioni, quest di zona e leggende: numeri e formule li scrive chi costruisce in YAML.

## File e schema

Un file `quest*.yaml` nella cartella di una zona (accanto a `rooms.yaml`, `mobs.yaml`...); schema Pydantic in `quest/schema.py`, JSON Schema
`quests.json` (`pachimud json-schema`).

```yaml
quests:
  - id: ravn_topi                 # parola unica nel mondo
    name: Il flagello dei topi
    description: Testo mostrato da `quest info`.
    requires: {level: 1, classes: [warrior], quests: [altra_quest]}    # tutto facoltativo
    objectives:
      - {id: topi, type: kill, mob: 400002, count: 3, text: "Uccidi 3 topi giganti."}
      - {id: arrivo, type: visit, room: 400005}
      - {id: pelle, type: bring, object: 400030, count: 1, consume: true}
      - {id: parla, type: talk, mob: 400000}                  # lo segna un trigger: mpquest advance
      - {id: consegna, type: deliver, mob: 400000, object: 400030}   # idem
    rewards: {experience: 300, gold: 100, objects: [400021]}
    repeat_rewards: false         # false: premio solo la prima volta (default); true: sempre
    auto_complete: false          # true: si completa da sola appena gli obiettivi sono fatti
    legend: true                  # conta per lo stato di Leggenda
    complete_message: Il custode ti sorride.
mission_givers:                   # mob assegnatari (vedi sotto)
  - mob: 400000
    time_limit_minutes: 60
    mob_targets: [400002]
    object_targets: [400030]
    points_min: 20
    points_max: 40
    gold_min: 50
    gold_max: 150
    penalty_points: 10
    rewards: [{id: bracciale, name: Un bracciale da allenamento, object: 400023, price: 260, personal: true},
              {id: rune5, name: Cinque rune, runes: 5, price: 500}]     # personal: oggetto solo di chi lo compra; runes: estensione `runes`
    generated:                      # facoltativo: per gli Adepti (livello 41+) un mob generato su misura
      mob: 400090                   # prototipo
      rooms: [400010, 400011]       # dove nasce (una a caso)
      min_level: 41
      level_per_member: 2           # livelli in piu' per ogni compagno di gruppo oltre il primo
      hp_percent_per_member: 50     # punti ferita in piu' (% del prototipo) per compagno
```

Obiettivi: `kill` (anche se il colpo di grazia lo da' un compagno di gruppo presente in stanza) e `visit` avanzano da soli; `bring` conta
gli oggetti addosso al completamento (con `consume: true` li toglie); `talk` e `deliver` li segna un trigger con `mpquest advance`.
Testi in italiano nel YAML (il contenuto del mondo non passa dai cataloghi).

## Stato del personaggio

Colonne JSON di `player_character` (migrazione `d4e7a1c9b358`): `quests` e `missions`.

- `quests`: `{"active": {id: {"progress": {obj: n}, "started": ts}}, "done": {id: {"count": n, "last": ts}}, "legend": bool}`
  (`legend` ricorda chi lo e' stato anche se poi decade).
- `missions`: `{"points": n, "done": n, "failed": n, "refused": n, "last_done": ts, "active": {...} | null}`.

## Trigger

Azione `mpquest` (mob, oggetti e stanze; `chi` e' `$n` o un nome nella stanza; solo giocatori):

| azione | effetto |
|---|---|
| `mpquest give <chi> <quest>` | avvia la quest se i requisiti ci sono e non e' gia' attiva |
| `mpquest advance <chi> <quest> <obiettivo>` | segna fatto un obiettivo `talk`/`deliver` (anche gli altri tipi) |
| `mpquest complete <chi> <quest>` | completa se tutti gli obiettivi sono fatti (verifica `bring`), consegna i premi |
| `mpquest fail <chi> <quest>` | l'abbandona |

Condizione `if`: `quest: {<id>: <stato>}` su `$n` (o sul mob con `who: i`): `none` (mai iniziata), `active`, `ready` (attiva con tutti gli
obiettivi fatti), `done` (completata e non in corso). Esempio:

```yaml
- if: {quest: {ravn_topi: ready}}
  then: [say Bravo!, mpquest complete $n ravn_topi]
  else:
    - if: {quest: {ravn_topi: none}}
      then: [say Aiutami coi topi., mpquest give $n ravn_topi]
```

`validate`: `trigger-quest-missing` (id inesistente in `mpquest` o in `quest:`), `trigger-command-invalid` (sintassi), e per i file
`quest-duplicate`, `quest-mob-missing`, `quest-object-missing`, `quest-room-missing`, `quest-requires-missing`, `quest-cycle`, `class-unknown`.

## Comandi del giocatore

- `quest lista` (`quest` da solo): quest di zona completate e in corso; `quest info [quest]`: obiettivi e avanzamento.
  `quest dico` mostra la quest divina che ti hanno affidato gli Immortali e `quest gruppo` chi la condivide con te.
- Immortali: `quest assegna <giocatore> <testo>` la da' al giocatore e al suo gruppo; `quest chiudi <giocatore> [esperienza] [monete]` la chiude
  per tutti quelli che la condividono, con i premi a ognuno (stato in `quests["divine"]`; chi e' fuori dal gioco la tiene finche' non rientra).
- Sul mob bersaglio della tua missione o di un obiettivo `kill`/`talk`/`deliver` ancora da fare, la stanza mostra `[OBIETTIVO]`; in `chi`
  una Leggenda attuale ha `[LEGGENDA]`.
- Missione con mob generato: il mob nasce quando la chiedi e sparisce se la missione scade, la rifiuti o la completi; lo uccide solo
  chi l'ha chiesta (o un compagno di gruppo presente). Se il server si riavvia il mob non c'e' piu': la missione scade.
- `leggende`: leggende attuali (completate tutte le quest con `legend`) e decadute (lo sono state, ma ora ce n'e' di nuove da fare).
- `missione chiedo|completa|tempo|info|rifiuto|statistiche|lista|compro <premio>` davanti a un mob di `mission_givers`
  (livello minimo 6, tempo e premi dal YAML, massimo 20.000 punti missione, pausa di 30 minuti dopo una missione riuscita; il rifiuto
  azzera la pausa e costa il doppio della penalita'). Missione di tipo oggetto: si completa col comando avendo l'oggetto (non si
  consegna); di tipo mob: l'uccisione conta anche se la da' un compagno di gruppo presente; punti e monete sono divisi fra i membri
  presenti alla morte (ognuno prende la sua parte `1/n`), le statistiche restano solo a chi ha la missione.

## Esempio

`definitions/zones/RavnFjord/quests.yaml` (`ravn_topi`) e il trigger `speech` della guardia della piazza (mob 400000): da' la quest,
risponde mentre e' in corso e la completa quando gli obiettivi (visitare il Vicolo Buio, uccidere due topi giganti) sono fatti.

## Non fatto

- Il premio «cambio nome del personaggio»: il nome e' la chiave di oggetti personali, cavalcature, clan e posta, cambiarlo non e' sicuro.
- Punti, tempi, penalita', premi in monete e bersagli delle missioni, la formula del mob generato: li scrive chi costruisce in `mission_givers`.
- Il registro delle quest si legge una volta per server: dopo aver cambiato un `quest*.yaml` basta ricaricare una zona (`reloadzone`).
