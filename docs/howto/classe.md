# Come si fa: una classe nuova

In dieci minuti aggiungiamo il **Bardo**: un guerriero che sa nascondersi, legge le pergamene, ha un po' di mana e impara a curare.
Niente Python, e niente da modificare nei file di PachiMud. Il riferimento completo dei campi è in
[Estendere PachiMud](../estendere.md#una-classe).

## Prima di cominciare

Serve un `pachimud.yaml` con una cartella di contenuti tua, per esempio:

```yaml
database_url: "sqlite+aiosqlite:///mud.db"
definition_path: definitions
```

I comandi qui sotto vanno lanciati dalla cartella che contiene quel file (con `uv run` davanti, se lavori da un clone).

## 1. Creare i file

```bash
pachimud new class bardo
```

Nascono tre file in `definitions/`:

```text
classes/bardo.yaml              le regole della classe
locales/it/class_bardo.yaml     nome e descrizione in italiano
locales/en/class_bardo.yaml     nome e descrizione in inglese
```

Il comando sceglie un `index` libero e avvisa subito: `class-no-race`, nessuna razza ammette ancora il Bardo. Ci pensiamo fra un momento.

## 2. Dire cosa la distingue

Aprire `classes/bardo.yaml` e scrivere solo le differenze dal guerriero. Tutto il resto (esperienza, THAC0, tiri salvezza, punti ferita,
titoli) arriva da `extends: warrior`.

```yaml
class_id: bardo
extends: warrior
index: 11            # quello scelto da `new`: non cambiarlo, è il bit multiclasse
name: Bardo
abbreviation: Br
description: Un cantastorie che sa menare le mani.

+abilities: [hide, scrolls]   # in più: nascondersi, recitare le pergamene
-abilities: [bellow]          # in meno: il ruggito del guerriero

mana: {base: 100, per_level: 3, level_divisor: 1}

skills: {cure_light: 3}       # impara `cure light` al livello 3
```

`+abilities` e `-abilities` modificano la lista ereditata; `abilities` senza segno la sostituirebbe tutta. L'elenco delle capacità è in
[Estendere PachiMud](../estendere.md#una-classe).

## 3. Dire chi può sceglierla

Sono due cose diverse, e servono tutte e due. In fondo allo stesso file:

```yaml
races: {human: 51, elf: 51}                      # fino a che livello arriva, per razza
race_choices: {human: [[bardo]], elf: [[bardo]]}  # quali scelte compaiono alla creazione
```

Con solo `races` la classe è ammessa ma non compare nel menu delle razze che hanno un elenco chiuso di combinazioni (quelle di serie lo
hanno). Per una multiclasse si aggiunge la combinazione: `elf: [[bardo], [thief, bardo]]`.

## 4. Scrivere i testi

`locales/it/class_bardo.yaml`:

```yaml
class:
  bardo:
    name: Bardo
    description: Un cantastorie che sa menare le mani.
```

E lo stesso in `locales/en/class_bardo.yaml`, in inglese. Sono questi i testi che legge il giocatore.

## 5. Controllare

```bash
pachimud validate --strict
```

```text
0 errori, 0 avvisi (2 strati di contenuti).
```

Se c'è un errore, ha il file e la riga. I codici sono spiegati in [Creare e controllare](../contenuti.md#pachimud-validate).

## 6. Provarla

```bash
pachimud db init     # solo la prima volta
pachimud serve
```

Ci si collega, si crea un personaggio umano e nel menu delle classi c'è **Bardo**. Una volta dentro, `score` mostra `Br:1`.

## Se qualcosa non va

| Sintomo | Di solito è |
|---|---|
| Il Bardo non è nel menu | manca `race_choices` per quella razza (passo 3) |
| Si legge `class.bardo.name` al posto del nome | manca il file in `locales/<lingua>/` |
| `class-index-duplicate` | `index` copiato da un'altra classe: scegline uno libero |
| Le modifiche non si vedono | il server legge i contenuti all'avvio: riavvialo |

## Più in là

- Un'abilità tutta nuova, ancora senza Python: [Abilità in YAML](../abilita-yaml.md).
- Attacchi in più per livello, allineamento obbligato, abilità solo all'aperto: «Regole della classe» in [Estendere PachiMud](../estendere.md#una-classe).
- Una classe completa con incantesimi suoi: `examples/pacco_esempio/` nel repository.
