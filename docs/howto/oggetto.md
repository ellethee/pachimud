# Come si fa: un oggetto nuovo

Due oggetti: una **pagnotta** (da mangiare) e una **spada corta** (da impugnare, con qualche bonus). Niente Python. I campi di ogni tipo
sono in [Creare e controllare](../contenuti.md#struttura-dei-file-per-chi-li-scrive-senza-importare-pachimud).

## Prima di cominciare

Serve una zona: `pachimud new world` ne crea una (`inizio`, vnum 3000-3099). I comandi vanno lanciati dalla cartella del tuo `pachimud.yaml`.

## 1. Creare le voci

```bash
pachimud new object 3020 --zone inizio --type FOOD --name "una pagnotta"
pachimud new object 3021 --zone inizio --type WEAPON --name "una spada corta"
```

Ogni comando aggiunge una voce in coda a `zones/inizio/objects.yaml`, con i campi giusti per il tipo (`FOOD`, `WEAPON`, `ARMOR`,
`CONTAINER`, `LIGHT`, `DRINKCON`...). Rifiuta un vnum già usato in qualunque strato. L'avviso `object-never-loaded` si risolve al passo 3.

## 2. Descriverli

`zones/inizio/objects.yaml`:

```yaml
objects:
  - vnum: 3020
    keywords: pagnotta pane            # con cosa si chiama: `get pane`
    short_description: una pagnotta    # nell'inventario e nei messaggi
    long_description: Una pagnotta ancora tiepida e' stata lasciata qui.   # per terra
    object_type: FOOD
    weight: 1
    cost: 5
    wear_flags: [TAKE]
    hours: 6                           # quanto sazia (ore di gioco)
  - vnum: 3021
    keywords: spada corta
    short_description: una spada corta
    long_description: Una spada corta, ben bilanciata, e' appoggiata qui.
    object_type: WEAPON
    weight: 8
    cost: 120
    wear_flags: [TAKE, WIELD]          # si raccoglie e si impugna
    extra_flags: [MAGIC]
    affects:                           # bonus quando è indossata
      STR: 1
      HITROLL: 2
    dice_count: 1                      # danno 1d6
    die_size: 6
    weapon_type: 1                     # 1 = stab: i testi dei colpi (`tables/attacks.yaml`)
```

- `wear_flags` dice dove si porta; `TAKE` da solo è un oggetto che si raccoglie e basta.
- `extra_flags` sono le proprietà (`MAGIC`, `NODROP`, `ANTI_<classe>`...): il catalogo è `tables/flags.yaml`.
- `affects` accetta `STR`, `DEX`, `HITROLL`, `DAMROLL`, `AC` e gli altri bonus che il gioco legge dagli oggetti indossati (al massimo 5
  per oggetto). Un nome che il gioco non legge è l'avviso `affect-unknown` (con «intendevi HITROLL?»); la lista è `stat_apply`, `skill_apply` e `other_apply` di `tables/equipment.yaml`.
- Ogni tipo ha i suoi campi: `ARMOR` ha `armor_class`, `CONTAINER` la capienza, `LIGHT` le ore. Sono tutti nello schema `objects.json`
  (`pachimud json-schema`).

## 3. Metterli nel mondo

Un oggetto compare per uno di questi modi (in `zones/inizio/resets.yaml`):

```yaml
resets:
  mobs:
    - mob_vnum: 3010
      max_existing: 1
      room_vnum: 3002
      room_limit: 1
      inventory:
        - obj_vnum: 3021      # in mano al mob...
          wear_slot: WIELD    # ...impugnata (senza wear_slot: nell'inventario)
  objects:
    - obj_vnum: 3020          # ...oppure per terra in una stanza
      max_existing: 2
      room_vnum: 3001
      room_limit: 1
```

Un oggetto in vendita nel negozio di un mob (`shop.produces`) conta come caricato. Il mob è in [Un mob nuovo](mob.md).

## 4. Controllare

```bash
pachimud validate --strict
```

```text
0 errori, 0 avvisi (2 strati di contenuti).
```

## Se qualcosa non va

| Sintomo | Di solito è |
|---|---|
| `object-never-loaded` | nessun reset, negozio o codice lo carica: passo 3 |
| `flag-unknown` | refuso in `wear_flags` o `extra_flags` (il messaggio propone il nome giusto) |
| Il bonus non si vede | `affect-unknown`: nome sbagliato in `affects`; oppure l'oggetto non è indossato |
| Non si impugna | manca `WIELD` in `wear_flags` |
| Un oggetto di un altro strato cambia | stesso vnum: lo strato dopo sostituisce il prototipo |

## Più in là

- Un oggetto che lancia una magia (pergamena, pozione, bacchetta): campo `spells` o `spell` con l'id della magia.
- Una procedura speciale o un trigger: [Estendere PachiMud](../estendere.md#una-spec_proc) e [Trigger](../trigger.md).
- Vnum riservati ai prototipi del gioco: «Vnum riservati» in [Creare e controllare](../contenuti.md#vnum-riservati).
