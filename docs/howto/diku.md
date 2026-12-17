# Come si fa: portare un mondo da Diku

PachiMud **non legge i file `.wld`, `.mob`, `.obj`, `.zon`**: le zone sono YAML. La buona notizia è che il modello è lo stesso (stanze,
mob, oggetti e reset, tutti per vnum), quindi la conversione è quasi sempre una riscrittura campo per campo. Qui ne facciamo una
piccola: una locanda con una sala, una dispensa dietro una porta chiusa, un oste armato e una pagnotta.

!!! warning "Controlla la licenza"
    Molte aree che girano in rete hanno autori e condizioni d'uso. Prima di pubblicare un mondo convertito, verifica di poterlo fare.

## La corrispondenza

| Diku | PachiMud | |
|---|---|---|
| `.zon`, intestazione | `zones/<zona>/zone.yaml` | intervallo di vnum, `lifespan_minutes`, `reset_mode` |
| `.wld` | `rooms.yaml` | un elemento di `rooms:` per ogni `#vnum` |
| `D0` … `D5` | `exits:` con `north east south west up down` | stesso ordine: 0 nord, 1 est, 2 sud, 3 ovest, 4 su, 5 giù |
| `E` in una stanza o un oggetto | `extra_descriptions:` | `{keywords, text}` |
| `.mob` | `mobs.yaml` | |
| `.obj` | `objects.yaml` | i quattro `value` diventano campi con un nome, diversi per `object_type` |
| comando `M` | `resets.mobs` | |
| comando `G` (dà) | `inventory:` del mob, senza `wear_slot` | |
| comando `E` (equipaggia) | `inventory:` del mob, con `wear_slot` | il numero della posizione diventa un nome: `WIELD`, ... |
| comando `O` (a terra) | `resets.objects` | |
| comando `P` (dentro) | `contains:` dell'oggetto che lo contiene | |
| comando `D` (porta) | `resets.doors` | `state`: `OPEN`, `CLOSED` o `LOCKED` |
| negozi (`.shp`) | campo `shop:` del negoziante | non è un file a parte |
| `special` / spec_proc in C | campo `spec:` | solo quelle che esistono: il codice C va riscritto |
| mobprog | `triggers:` | da riscrivere: vedi [Trigger](../trigger.md) |

## 1. Creare la zona

```bash
pachimud new zone locanda --vnum 600 --name "La Locanda"
```

Crea `definitions/zones/locanda/` con i cinque file già al loro posto e l'intervallo 60000–60099. Se i vnum originali sono liberi conviene
tenerli (`--bottom 3000 --top 3099`): i riferimenti fra file restano validi e la conversione si controlla a occhio. `new` rifiuta un
intervallo già usato.

## 2. Le stanze

In Diku, semplificando:

```text
#60000
La sala della locanda~
Tavoli di quercia...
~
600 8 0
D0
~
porta~
1 -1 60001
S
```

In `rooms.yaml`:

```yaml
rooms:
  - vnum: 60000
    name: La sala della locanda
    description: |
      Tavoli di quercia, panche lucide per l'uso e un camino che occupa quasi
      tutta una parete. Il banco corre lungo il lato opposto, sotto una fila
      di boccali appesi. Una porta robusta si apre verso nord.
    sector_type: INSIDE
    exits:
      north:
        target_vnum: 60001
        keywords: porta
        door_flag: CLOSABLE
        is_open: false
  - vnum: 60001
    name: La dispensa
    description: |
      Una stanza stretta e fresca, piena di scaffali fino al soffitto. Sacchi
      di farina e forme di formaggio si contendono lo spazio. La porta verso
      sud riporta nella sala.
    sector_type: INSIDE
    exits:
      south:
        target_vnum: 60000
        keywords: porta
        door_flag: CLOSABLE
        is_open: false
```

- Il settore è un nome, non un numero: `0` → `INSIDE`, `1` → `CITY`, `2` → `FIELD`, `3` → `FOREST`, `4` → `HILLS`, `5` → `MOUNTAIN`,
  `6` → `WATER_SWIM`, `7` → `WATER_NOSWIM`.
- Anche i flag sono nomi, in `flags: [...]`, e niente bitvector. L'elenco di quelli validi è in [Creare e controllare](../contenuti.md#catalogo-dei-flag).
- La chiave di una porta è `key_vnum`; il `-1` di Diku («nessuna chiave») semplicemente non si scrive.

## 3. I mob

```yaml
mobs:
  - vnum: 60000
    keywords: oste
    short_description: l'oste
    long_description: L'oste asciuga un boccale dietro il banco.
    detailed_description: Un uomo largo di spalle, con un grembiule che ha visto giorni migliori.
    level: 10
    thac0: 15
    armor_class: 20
    hp_dice: 5d10+50
    damage_dice: 1d6+2
    gold: 120
    experience: 900
    alignment: 300
    sex: MALE
    flags: [SENTINEL]
    race_id: human
```

Attenzione alle **scale**: fra i derivati di Diku cambiano il modo di scrivere THAC0 (o hitroll) e classe d'armatura. Qui `thac0` va da -20
a 30 e `armor_class` da -100 a 100; `validate` segnala i valori fuori scala (`value-range`), ma non può accorgersi di un valore plausibile e
sbagliato. Converti due o tre mob e provali in combattimento prima di fare gli altri cinquecento.

## 4. Gli oggetti

```yaml
objects:
  - vnum: 60000
    object_type: WEAPON
    keywords: randello
    short_description: un randello
    long_description: Un randello nodoso e' stato lasciato qui.
    weight: 4
    cost: 30
    wear_flags: [TAKE, WIELD]
    dice_count: 1
    die_size: 6
    weapon_type: 7
  - vnum: 60001
    object_type: FOOD
    keywords: pagnotta pane
    short_description: una pagnotta
    long_description: Una pagnotta aspetta su uno scaffale.
    weight: 1
    cost: 5
    wear_flags: [TAKE]
    hours: 12
```

Per un'arma, `value1` e `value2` diventano `dice_count` e `die_size`. Il tipo di colpo (`weapon_type`) **non va copiato**: la numerazione
dipende dal derivato. Quella di PachiMud è in `definitions/tables/attacks.yaml`: 0 smite, 1 stab, 2 whip, 3 slash, 4 smash, 5 cleave,
6 crush, 7 pound, 8 claw, 9 bite, 10 sting, 11 pierce, 12 blast, 13 strike.

## 5. I reset

In Diku, l'ordine dei comandi dice a chi va l'oggetto:

```text
M 0 60000 1 60000        oste nella sala
E 1 60000 1 16           ...che impugna il randello
O 0 60001 1 60001        pagnotta in dispensa
D 0 60000 0 1            porta nord della sala, chiusa
D 0 60001 2 1            porta sud della dispensa, chiusa
S
```

In `resets.yaml` è l'annidamento a dirlo:

```yaml
resets:
  mobs:
    - mob_vnum: 60000
      max_existing: 1
      room_vnum: 60000
      room_limit: 1
      inventory:
        - {obj_vnum: 60000, max_existing: 1, wear_slot: WIELD}
  objects:
    - {obj_vnum: 60001, max_existing: 1, room_vnum: 60001, room_limit: 1}
  doors:
    - {room_vnum: 60000, direction: NORTH, state: CLOSED}
    - {room_vnum: 60001, direction: SOUTH, state: CLOSED}
```

## 6. Controllare

```bash
pachimud validate
```

È il passo che ripaga di più: trova le uscite verso stanze che non esistono, i reset con vnum sbagliati, le stanze irraggiungibili, le porte
che esistono da un lato solo, i flag con un refuso. Con `--report` stampa anche il riepilogo per zona (stanze, porte, mob per fascia di
livello), comodo da confrontare con l'area di partenza.

`--strict` in più segnala le uscite che portano in un'altra zona: collegando la locanda al resto del mondo quell'avviso è normale.

## 7. Entrarci

Una zona si raggiunge da un'uscita di un'altra zona, oppure mettendo `start_room: 60000` in `pachimud.yaml` finché la provi. Poi:

```text
> look
La sala della locanda
...
L'oste asciuga un boccale dietro il banco.
Uscite:
Nord:   La dispensa (chiusa)

> look oste
...
l'oste sta usando:
<impugnato>              un randello

> open porta
Ok.

> north
Ti muovi verso Nord.

La dispensa
...
una pagnotta
```

## Per un mondo intero

- **Una zona alla volta**, con `validate` pulito prima di passare alla successiva. Le uscite verso zone non ancora convertite danno
  `exit-target-missing`: toglile e rimettile quando c'è la destinazione.
- **Scrivi uno script** se le zone sono molte: stanze, oggetti e reset si convertono bene in automatico. Gli schemi dei file, in JSON Schema,
  si generano con `pachimud json-schema`.
- **Lascia per ultimo il comportamento**: spec_proc e mobprog non si convertono, si riscrivono come [trigger](../trigger.md) o come
  [estensione](estensione.md), e conviene farlo quando il mondo già si gira.
