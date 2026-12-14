# Labirinti

**Estensione opzionale**: `extensions: [pachimud.extras.maze]` in `pachimud.yaml` (codice in `src/pachimud/extras/maze/`, schema in
`docs/estensioni-opzionali.md`). Spenta, i file `mazes*.yaml` sono ignorati da `validate` (chiave di zona sconosciuta) e le azioni
`mpgenerate`, `mpdestroy`, `mpclean` non esistono. Niente tabelle: le istanze vivono in memoria e un riavvio le cancella.

Un labirinto e' una griglia di stanze **create al momento** da un modello, diversa a ogni istanza, e distrutta quando non serve piu'.

## Il modello (`mazes*.yaml` nella cartella di una zona)

```yaml
mazes:
  - id: cunicoli
    name: Un cunicolo di roccia
    description: Pareti umide e un'aria che sa di terra.
    width: 8                  # 2-50
    height: 6                 # 2-50
    sector_type: INSIDE
    flags: [DARK]
    mobs: [{vnum: 99010, count: 3}]      # in celle a caso, mai l'ingresso
    objects: [{vnum: 99020, count: 2}]
    exit_vnum: 99005          # dove porta l'uscita in fondo; senza, la stanza di partenza
    empty_minutes: 10         # distrutto dopo tanti minuti senza giocatori dentro
    max_instances: 5          # istanze contemporanee di questo modello
```

La griglia e' un labirinto perfetto (un solo percorso fra due celle). L'**ingresso** e' l'angolo in basso a sinistra e ha un'uscita a sud
verso la stanza che l'ha generato; l'**uscita** e' la cella piu' lontana dall'ingresso, con un'uscita libera verso `exit_vnum`.
Le stanze generate stanno nella zona che definisce il modello e hanno vnum a partire da 900.000.000 (non si possono usare per altro).

## Azioni dei trigger

| Azione | Effetto |
|---|---|
| `mpgenerate <modello> [<chi>]` | crea un'istanza e porta al suo ingresso il gruppo di `<chi>` (default `$n`) che sta nella stanza del trigger; quella stanza e' dove si torna. Senza nessuno da portare o con troppe istanze, non fa nulla |
| `mpdestroy [<modello>]` | senza argomento distrugge il labirinto in cui si trova il trigger; con `<modello>`, tutte le sue istanze. Chi e' dentro torna alla stanza di partenza (messaggio `maze.collapse`), i mob spariscono |
| `mpclean` | distrugge tutti i labirinti senza giocatori dentro |

Ogni `mpgenerate` crea un'istanza separata: il gruppo non si mescola con altri.

## Limiti

- Un riavvio cancella le istanze: chi era dentro al salvataggio rientra nella stanza «vuota» (`VOID_ROOM`) e deve usare il richiamo.
- `validate` controlla identificatori doppi, flag, mob, oggetti e stanza d'uscita (`maze-duplicate`, `maze-flag-unknown`, `maze-mob-missing`,
  `maze-object-missing`, `maze-exit-missing`, `maze-big`).
- Un solo tipo di cella per modello (stesso nome e descrizione) e una sola uscita: niente porte, chiavi o trappole generate.
- I mob del modello vagano dentro il labirinto (a meno di `SENTINEL`); non sono ricreati se muoiono.
