# Come si fa: un mob nuovo

In dieci minuti aggiungiamo il **mastro birraio**: sta nella locanda, impugna una spada corta e vende pane. Niente Python. Il riferimento
dei campi è in [Creare e controllare](../contenuti.md#struttura-dei-file-per-chi-li-scrive-senza-importare-pachimud).

## Prima di cominciare

Serve una zona e una stanza dove metterlo. Se parti da zero: `pachimud new world` crea la zona `inizio` con tre stanze (la locanda è la
3002). Qui sotto si usano i suoi vnum; i comandi vanno lanciati dalla cartella del tuo `pachimud.yaml`.

## 1. Creare la voce

```bash
pachimud new mob 3010 --zone inizio --name "il mastro birraio"
```

Aggiunge una voce in coda a `zones/inizio/mobs.yaml`, rifiutando un vnum già usato in qualunque strato. L'avviso che segue è giusto:

```text
AVVISO  mob-never-loaded  .../mobs.yaml:3  mob 3010: nessun reset, evocazione o forma lo carica mai
```

Un mob esiste solo se qualcosa lo mette nel mondo: lo facciamo al passo 3.

## 2. Descriverlo

Aprire `zones/inizio/mobs.yaml` e riscrivere la voce:

```yaml
mobs:
  - vnum: 3010
    keywords: mastro birraio          # le parole con cui lo si chiama: `kill birraio`
    short_description: il mastro birraio
    long_description: Il mastro birraio asciuga un boccale dietro al bancone.   # come appare nella stanza
    detailed_description: |
      Un uomo largo il doppio di una botte, con le maniche rimboccate e la barba
      piena di schiuma. Ti osserva senza smettere di lucidare il boccale.
    level: 5
    thac0: 18
    armor_class: 8
    hp_dice: 5d8+40
    damage_dice: 1d6+1
    race_id: human                    # una razza che esiste: `pachimud validate` lo controlla
    sex: MALE
    flags: [sentinel]                 # non si muove dalla stanza
```

I testi stanno nella lingua del mondo. Le traduzioni dei contenuti si tengono nel database, non in YAML.
I flag possibili sono nel catalogo `tables/flags.yaml` (sezione «Catalogo dei flag» di [Creare e controllare](../contenuti.md#catalogo-dei-flag));
resistenze, effetti sempre attivi (`affects: [SANCTUARY]`) e procedure speciali (`spec:`) si scrivono nella stessa voce.

## 3. Metterlo nel mondo

`zones/inizio/resets.yaml` dice dove compare ogni volta che la zona si rinnova:

```yaml
resets:
  mobs:
    - mob_vnum: 3010
      max_existing: 1        # al massimo uno nel mondo
      room_vnum: 3002
      room_limit: 1          # al massimo uno in quella stanza
      inventory:
        - obj_vnum: 3021     # la spada corta: il suo oggetto è nella guida «Un oggetto nuovo»
          wear_slot: WIELD   # impugnata; senza wear_slot sta nell'inventario
  objects: []
  doors: []
```

L'oggetto 3021 si crea come in [Un oggetto nuovo](oggetto.md). Un `wear_slot` che non esiste è l'errore `wear-slot-invalid`.

## 4. Farne un negozio

Un negozio non è un file: è un campo del mob. `pachimud new shop 3010` stampa il blocco completo con i commenti; quello minimo:

```yaml
    shop:
      produces: [3020, 3021]   # sempre in vendita (al massimo 5): una pagnotta e la spada
      trades: [FOOD, WEAPON]   # cosa compra (al massimo 5 tipi)
      room: 3002               # il negozio vale solo in questa stanza
```

`profit_buy`, `profit_sell`, gli orari (`open1`/`close1`) e le reazioni di chi non ha soldi hanno un valore di serie.

## 5. Controllare e provarlo

```bash
pachimud validate --strict
```

```text
0 errori, 0 avvisi (2 strati di contenuti).
```

Poi riavviare il server (i contenuti si leggono all'avvio), andare nella locanda e provare `look`, `consider birraio`, `list`.

## Se qualcosa non va

| Sintomo | Di solito è |
|---|---|
| `mob-never-loaded` | manca il reset del passo 3 (o il mob serve solo come modello: allora ignora l'avviso) |
| `race-unknown` | `race_id` non è un id di razza: `human`, non `umano` |
| `flag-unknown` | refuso in un flag: il messaggio propone quello giusto («intendevi SENTINEL?») |
| `wear-slot-invalid` | `wear_slot` sbagliato in `inventory` |
| Il mob non c'è nella stanza | la zona non è caricata, o `room_vnum` è fuori dall'intervallo della zona |
| Non si può comprare nulla | il negozio vale solo in `room`, e fuori orario (`open1`/`close1`) è chiuso |

## Più in là

- Cosa dice e fa quando lo si tocca o lo si saluta: [Trigger](../trigger.md).
- Una procedura speciale con un po' di Python: [Estendere PachiMud](../estendere.md#una-spec_proc).
- Un mob che parla e ricorda: [Mob vivi](../mob-vivi.md).
