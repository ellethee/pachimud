# Esempio: il comando `brew` (ricette in YAML)

Un'estensione piccola e completa, scritta per essere letta: il comando `brew` (`distilla`) trasforma gli ingredienti che si portano in una
pozione, secondo ricette scritte in un file YAML di zona. Mostra in un posto solo le quattro cose che servono quasi sempre a un'estensione
con dati propri: un **file di zona** con il suo schema, il suo **controllo in `validate`**, un **comando** e i **testi** it/en.

Il codice sta in `examples/brew/` ed e' provato dai test (`tests/test_example_brew.py`). Per le basi (percorsi, `pachimud.api`, registri) vedi
`docs/estendere.md`; per le estensioni di serie `docs/estensioni-opzionali.md`.

> `brew` non e' un sistema di serie: e' un esempio di come si scrive un'estensione, non fa parte di `pachimud.extras`.

## Abilitarlo

```yaml
extensions: ["/percorso/di/pachimud/examples/brew:brew_esempio"]    # percorso:modulo, una riga sola
```

Il pacchetto porta con se' i suoi contenuti (`definitions_path` in `brew_esempio/__init__.py`): ne' `extra_definition_paths` ne' `PYTHONPATH`.

```
examples/brew/
  brew_esempio/
    __init__.py     definitions_path e register()
    schema.py       il formato di brew*.yaml (Pydantic)
    setup.py        lettura dei file di zona e controllo di `validate`
    commands.py     il comando e il catalogo delle ricette
  definitions/
    zones/pozioni-ingredienti/   brew.yaml (le ricette), objects.yaml (ingredienti e pozione), zone.yaml
    locales/{it,en}/             testi del comando e nome del gruppo
```

## 1. Le ricette: un file di zona

```yaml
recipes:
  - id: cura
    name: una pozione di cura leggera
    ingredients: [970551, 970551, 970552]   # due radici e una fiala d'acqua: un vnum per ogni pezzo
    result: 970553
    level: 5
    mana: 10
    wait: 8
```

Il formato e' una classe Pydantic con `extra="forbid"` (`schema.py`): un campo sbagliato e' un errore di `pachimud validate`, non un valore
ignorato in silenzio. Gli ingredienti e il risultato sono **vnum di oggetti normali** (`objects.yaml`): non serve nessun sistema a parte.

## 2. Registrarlo: `zone_file` e `zone_loader`

```python
def setup() -> None:
    zone_file("brew", BrewFile, check_recipes)   # i file brew*.yaml: validate li legge con BrewFile e chiama check_recipes
    zone_loader(read_zone)                        # il ZoneManager chiama read_zone quando carica una zona
```

`check_recipes` e' il controllo di `validate` (`setup.py`): `recipe-duplicate` per un id ripetuto, `recipe-object-missing` per un ingrediente o
un risultato senza prototipo. Lo schema JSON del file (`pachimud json-schema`) lo scrive il nucleo.

### Attenzione: le zone si caricano a richiesta

`zone_loader` gira **quando qualcuno visita una stanza della zona**, non all'avvio. Un comando che si usa ovunque (come `brew`) non puo'
fidarsi che le ricette siano gia' state lette: `catalog()` in `commands.py` legge una volta sola i file di **tutte** le zone al primo uso.
Senza, `brew` risponderebbe «non conosci nessuna ricetta» finche' nessuno e' passato dalla zona delle ricette. Un comando legato a una stanza
(come `gather`, che agisce dove sta il giacimento) non ha questo problema.

## 3. Il comando

Il codice dice solo il nome; alias, posizione minima e attesa stanno in `definitions/commands/brew.yaml`:

```yaml
commands:
  brew: {aliases: [distilla], min_position: STANDING, waits: true}
```

```python
@command("brew")
def brew(character: Creature, *words: str) -> None:
    """Distilla una pozione da una ricetta, consumando gli ingredienti (senza argomenti: l'elenco delle ricette).
    usage: brew [ricetta]
    """
```

- La docstring e' il testo di aiuto di serie; l'aiuto per lingua sta nei testi (`brew.help.usage`, `brew.help.description`).
- `waits=True`: il comando rispetta l'attesa; `set_wait(ch, recipe.wait)` la imposta dopo la distillazione.
- Gli ingredienti si cercano **per vnum** nell'inventario (`pick`): due volte lo stesso vnum sono due pezzi. Si toglie dall'inventario
  **riassegnando** la lista: il personaggio non vede le mutazioni sul posto e non salverebbe il cambio.
- Il risultato si crea da prototipo con `Object.from_proto` e un `instance_id` nuovo, e si prende con `ch.take(result, check=False)`: gli
  ingredienti pesavano gia', il peso della pozione non deve bloccare chi li ha usati.

Tutto il resto (livello, mana, ingredienti mancanti) sono controlli in fila che rispondono con un testo e non toccano nulla.

## 4. I testi

`definitions/locales/<lingua>/commands/brew/brew.yaml`: **la cartella e' il prefisso delle chiavi, poi le chiavi del file**. Quindi `brew:` con
`help:` sotto da' `commands.brew.brew.help.*` (l'aiuto del comando `brew` del gruppo `brew`), mentre le chiavi al primo livello (`entry:`,
`done:`...) danno `commands.brew.entry`, `commands.brew.done`: sono quelle che il codice chiede con `ch.t(f"{P}.done")`, dove `P = "commands.brew"`.
Se si mettono sotto `brew:` il comando mostra la chiave grezza invece del testo. `pachimud locale check` confronta it ed en.

## Estenderlo

- **Una skill al posto del livello**: aggiungere `skill: brewing` alla ricetta e chiamare l'allenamento/il tiro della skill nel comando.
- **Un esito casuale**: un campo `chance` e `random.randrange(100)` prima di consumare (come `gather`).
- **Un'attrezzatura**: richiedere nella stanza una spec (`spec_of("room", ch.room) == "laboratorio"`, come la casa da gioco).
- **Un obiettivo**: `objectives.add(ch, "pozioni_distillate")` dopo il successo, con l'obiettivo in `tables/objectives.yaml`.
- **Una tabella propria** (ricette imparate dal personaggio): `character_state` e `CharacterExt`, con una migrazione alembic.
