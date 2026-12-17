# Come si fa: un'estensione

Scriviamo da zero un'estensione che aggiunge il comando `brinda`: chi lo scrive alza il boccale, e la stanza lo vede. Sono quattro file,
in una cartella tua, fuori da PachiMud. Il riferimento completo è in [Estendere PachiMud](../estendere.md).

!!! tip "Serve davvero il Python?"
    Classi, razze, zone, molte abilità, i trigger e i comandi semplici (un interruttore, una posizione, un testo da mostrare) si fanno in
    YAML: vedi [Creare e controllare](../contenuti.md). Un'estensione serve quando c'è della logica.

## 1. La cartella

Accanto al tuo `pachimud.yaml`:

```text
pachimud.yaml
estensioni/
└── brindisi/
    ├── __init__.py
    ├── commands.py
    └── definitions/
        └── locales/
            ├── it/brindisi.yaml
            └── en/brindisi.yaml
```

## 2. Il comando

`estensioni/brindisi/commands.py`:

```python
"""I comandi dell'estensione `brindisi`."""

from pachimud.api import Character, command


@command("brinda", group="brindisi", description="Alzi il boccale.")
def brinda(character: Character, *words: str) -> None:
    """`brinda [a cosa]`: un brindisi che sente tutta la stanza."""
    if not words:
        character.qrm(to_me="brindisi.semplice.io", to_room="brindisi.semplice.stanza")
        return
    character.qrm(to_me="brindisi.a.io", to_room="brindisi.a.stanza", params={"cosa": " ".join(words)})
```

Tre cose da notare:

- si importa **solo da `pachimud.api`**: è l'interfaccia stabile, il resto dei moduli può cambiare da una versione all'altra;
- le parole scritte dopo il comando arrivano in `*words`;
- nel Python **non ci sono frasi**: solo chiavi. `qrm` manda una chiave a chi agisce (`to_me`) e una alla stanza (`to_room`), ciascuno
  nella sua lingua.

## 3. I testi

`estensioni/brindisi/definitions/locales/it/brindisi.yaml`:

```yaml
brindisi:
  semplice:
    io: "Alzi il boccale."
    stanza: "{player} alza il boccale."
  a:
    io: "Alzi il boccale: {cosa}!"
    stanza: "{player} alza il boccale: {cosa}!"
commands:
  brindisi:
    brinda:
      help:
        usage: "brinda [a cosa]"
        description: "Alzi il boccale davanti a chi è con te."
```

`{player}` è il nome di chi agisce e lo mette `qrm`; `{cosa}` viene dai `params`. La parte sotto `commands.<gruppo>.<comando>.help` è
quello che risponde `help brinda`.

`estensioni/brindisi/definitions/locales/en/brindisi.yaml` ha **le stesse chiavi e gli stessi segnaposto**, in inglese:

```yaml
brindisi:
  semplice:
    io: "You raise your mug."
    stanza: "{player} raises their mug."
  a:
    io: "You raise your mug: {cosa}!"
    stanza: "{player} raises their mug: {cosa}!"
commands:
  brindisi:
    brinda:
      help:
        usage: "brinda [what to]"
        description: "Raise your mug in front of the people with you."
```

## 4. Mettere insieme

`estensioni/brindisi/__init__.py`:

```python
"""Un'estensione minima: il comando `brinda`."""

from pathlib import Path

from . import commands as commands  # è l'import a registrare il comando

definitions_path = Path(__file__).parent / "definitions"
```

`definitions_path` dice a PachiMud dove sono i contenuti dell'estensione: qui solo i testi, ma potrebbero esserci classi, zone o tabelle.

## 5. Accenderla

In `pachimud.yaml`, nella forma `cartella:modulo`:

```yaml
extensions: ["estensioni:brindisi"]
```

## 6. Controllare e provare

```bash
pachimud validate --strict
```

carica anche l'estensione: un import sbagliato o una chiave che manca in una lingua si vedono qui, prima di avviare. Poi `pachimud serve` e,
in gioco:

```text
> brinda
Alzi il boccale.

> brinda agli amici lontani
Alzi il boccale: agli amici lontani!

> help brinda
brinda:
Alzi il boccale davanti a chi è con te.
uso: brinda [a cosa]
```

Per toglierla basta levare la riga da `extensions:`.

## Se qualcosa non va

| Sintomo | Di solito è |
|---|---|
| `extension-load` in `validate` | il modulo non si importa: il messaggio riporta l'eccezione Python |
| `Comando sconosciuto` | manca `from . import commands` in `__init__.py`, o l'estensione non è in `extensions:` |
| Si legge `brindisi.a.io` al posto della frase | manca `definitions_path`, o la chiave non c'è in quella lingua |
| `NameError` che nomina il comando | un tipo dei parametri è importato sotto `if TYPE_CHECKING:`: va importato normalmente |

## Più in là

- Effetti di magia, procedure speciali per i mob, condizioni per i trigger: la tabella di [`pachimud.api`](../estendere.md#lapi-pubblica-pachimudapi).
- Ricordare qualcosa per ogni personaggio, con una tabella nel database: `examples/pacco_esempio/` nel repository.
- Distribuirla come pacchetto installabile, con l'entry point `pachimud.extensions`: [Estendere PachiMud](../estendere.md#abilitare-un-pacchetto).
