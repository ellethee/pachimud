# Divinita' e favore divino

**Estensione opzionale**: `extensions: [pachimud.extras.favor]` in `pachimud.yaml` (codice in `src/pachimud/extras/favor/`, schema in
`docs/estensioni-opzionali.md`). Spenta, i file `deities*.yaml` sono ignorati da `validate`, i comandi `devote`, `tribute`, `invoke`, la
spec `altare`, le condizioni `isfavorpc`/`isfavorprofile` e l'azione `mpfavor` non esistono. Lo stato sta nella tabella `ext_favor`
(divinita' servita, favore, istante dell'ultima offerta): spenta l'estensione i dati dormono.

Un personaggio serve **una** divinita' alla volta e ha un **favore** da -1000 a +1000 (0 alla scelta). Il favore sale con le offerte e
le uccisioni gradite, scende con quelle sgradite e col tempo; ai suoi livelli la divinita' concede doni (o maledizioni) quando la si invoca.

## Le divinita' (`deities*.yaml` nella cartella di una zona)

```yaml
deities:
  - id: sole
    name: Il Sole
    description: Dio della luce e della giustizia.
    alignment: good            # good | neutral | evil
    enemies: [12040]           # vnum di mob: ucciderli da' +2
    allies: [12041]            # vnum di mob: ucciderli da' -5
    liked: [WEAPON]            # tipi di oggetto che valgono il doppio come offerta
    min_alignment: 350         # opzionale: allineamento minimo (e/o max_alignment) di chi la sceglie
    drift: 5                   # punti di allineamento spostati per ogni uccisione (0 = niente)
    gifts:
      - {favor: 100, affect: BLESS, duration: 24, mods: {hitroll: 2, damroll: 2}}
      - {favor: -300, affect: CURSE, duration: 24, mods: {hitroll: -3}}   # soglia negativa: maledizione
```

- `alignment`: chi uccide un mob di allineamento opposto (da 350 in su contro da -350 in giu') guadagna +2, chi uccide uno dello stesso
  allineamento perde 5; `neutral` conta solo `enemies` e `allies`.
- `min_alignment`/`max_alignment` (opzionali, -1000..1000): `devote <id>` rifiuta chi ha un allineamento fuori dai limiti. Il controllo e' solo alla scelta: se poi l'allineamento cambia, la divinita' resta. Una divinita' malvagia: `alignment: evil`, `max_alignment: -350`.
- `drift` (default 5): a ogni uccisione che da' favore l'allineamento del giocatore si sposta di `drift` verso quello della divinita' (`good` verso +1000, `evil` verso -1000), a ogni uccisione sgradita di `drift` nel verso opposto; `neutral` non sposta.
- `gifts`: un dono con `favor` positivo scatta con favore **maggiore o uguale**, uno negativo con favore **minore o uguale**.
  `affect` e' il nome dell'alterazione, `mods` i punteggi cambiati (come `apply_affect`: `ac`, `hitroll`, `damroll`, `strength`, `saving_<tipo>`...).
- `validate` controlla identificatori doppi, mob inesistenti, tipi di oggetto sconosciuti e doni con la stessa soglia.

## L'altare e i comandi

Una stanza con `spec: altare` e' un luogo di culto.

| Comando | Effetto |
|---|---|
| `devote` (`devoto`) | senza argomenti: divinita' servita e favore (o l'elenco di quelle scelte) |
| `devote <id>` | all'altare: si consacra a quella divinita', il favore riparte da 0; cambiarla azzera il favore |
| `devote none` | abbandona la divinita' (ovunque) |
| `tribute <oggetto>` (`tributo`, `sacrifica`) | all'altare: offre un oggetto dell'inventario, +`costo/100` di favore (1-20, il doppio per i tipi di `liked`); una volta ogni 10 minuti |
| `invoke` (`invoca`, `prega`) | all'altare: applica i doni e le maledizioni che il favore attuale merita |

`pray`, `offer` e `sacrifice` esistono gia' (preghiera agli Immortali, offerta al negozio, rune): per questo i comandi hanno altri nomi.

Altre variazioni del favore: **uccisioni** (+2 un nemico, -5 un alleato; conta chi ne risponde, quindi anche un seguace o un mercenario) e
**decadimento**: -1 a ogni ora-mud di chi e' collegato, verso 0. I numeri sono costanti in `service.py`.

## Nei trigger

| | |
|---|---|
| `isfavorpc: "> 50"` | il favore di chi e' guardato rispetta il confronto (senza divinita' vale 0) |
| `isfavorprofile: sole` | chi e' guardato serve quella divinita'; una lista = una qualunque; `none` = nessuna |
| `mpfavor <chi> <n>` | cambia di `n` (anche negativo) il favore del giocatore collegato `<chi>` |

## Non fatto

Il favore non si guadagna con le preghiere agli Immortali (`pray`), non c'e' un periodo di attesa nel cambio di divinita', non esistono
doni a effetto istantaneo (cure, oggetti) ne' templi per classe o razza; il decadimento tocca solo chi e' collegato.
