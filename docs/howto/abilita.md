# Come si fa: una magia nuova

In cinque minuti aggiungiamo la **scintilla**: un incantesimo di fuoco che il mago impara al livello 3. Niente Python. Il riferimento
dei campi e degli `effects` è in [Estendere PachiMud](../estendere.md#un-incantesimo-solo-yaml).

## Prima di cominciare

Serve un `pachimud.yaml` con una cartella di contenuti tua (`definition_path`). I comandi vanno lanciati da lì.

## 1. Creare il file

```bash
pachimud new skill scintilla
```

Nasce `skills/scintilla.yaml`: un incantesimo di danno già completo, con i testi `it` ed `en` da riempire. Rifiuta un id già usato.

## 2. Dire cosa fa

Il file è un'unica pagina. Le parti da toccare:

```yaml
skill_id: scintilla
kind: spell                 # spell: si lancia con `cast`; skill: un'abilità
name: scintilla
description: Una scintilla di fuoco che brucia chi la riceve.
element: fire
levels:                     # livello minimo, per classe
  mage: 3
mana: 10
beats: 12                   # quanto dura l'attesa dopo il lancio
targets: [CHAR_ROOM, FIGHT_VICT]   # chi si può colpire: chi è qui, o l'avversario se non si dice
violent: true
fail: 10                    # % di fallimento di base
saving: spell               # il bersaglio ha diritto a un tiro salvezza di questo tipo
effects:
  - type: damage
    amount: dice(level, 6)  # una formula: `level` è il livello di chi lancia
```

`effects` è una lista, anche più di uno: `damage`, `heal`, `affect` (uno stato che dura), `restore`, `summon`, `charm`, `poison`,
`remove_affect`... Il vocabolario completo e le formule sono in «Vocabolario degli `effects`» di [Estendere PachiMud](../estendere.md#vocabolario-degli-effects-skill-yaml).

## 3. Scrivere i testi

Nello stesso file, per lingua. La chiave è quella che il gioco cerca: `hit.you` (a chi lancia), `hit.victim` (alla vittima),
`hit.room` (agli altri), e `miss.*` quando l'incantesimo fallisce:

```yaml
messages:
  hit.you:
    it: Una scintilla parte dalle tue dita e brucia {target}.
    en: A spark leaps from your fingers and burns {target}.
  hit.victim:
    it: '{player} ti scaglia una scintilla di fuoco.'
    en: '{player} hurls a spark of fire at you.'
  hit.room:
    it: '{player} scaglia una scintilla contro {target}.'
    en: '{player} hurls a spark at {target}.'
  # miss.you, miss.victim, miss.room: quando fallisce
```

Le frasi con `{...}` vanno fra apici. `{player}` è chi lancia, `{target}` chi subisce.

## 4. Chi la impara

`levels: {mage: 3}` basta: dal livello 3 il mago può impararla. Per dare la stessa magia a un'altra classe si aggiunge una riga
(`cleric: 8`); per una classe tua, [Una classe nuova](classe.md) (campo `skills`).

## 5. Controllare e provarla

```bash
pachimud validate --strict
pachimud locale check
```

```text
0 errori, 0 avvisi (2 strati di contenuti).
2 lingue (en, it), 2967 chiavi, 0 errori.   # il numero cambia con i tuoi contenuti
```

Poi riavviare il server (o, a caldo, `content.reload` con `kind: skills`, [Creare e controllare](../contenuti.md#ricarica-a-caldo-via-livectl)),
entrare con un mago di livello 3 e provare `cast scintilla <bersaglio>`.

## Se qualcosa non va

| Sintomo | Di solito è |
|---|---|
| Non compare fra le magie | `levels` non nomina la classe del personaggio, o il livello è troppo alto |
| Si legge `skill:scintilla.hit.you` | manca la chiave in `messages` per quella lingua |
| Non colpisce chi vuoi | `targets` non ammette quel bersaglio. I nomi non sono controllati da `validate`: un refuso in `CHAR_ROOM` non dà errore |
| Un `effect` incompleto | `validate` lo dice con file e riga (per esempio manca `amount` in un `damage`). Una chiave scritta male in più non è segnalata |
| `handler-missing` | `handler:` nomina una funzione Python che non esiste |

## Più in là

- Un'abilità che si usa col suo comando (come `kick`): `kind: skill` con `action:`, vedi [Abilità in YAML](../abilita-yaml.md) e
  [Estendere PachiMud](../estendere.md#unabilita-di-combattimento-solo-yaml-action); il comando che la esegue è [Un comando nuovo](comando.md).
- Un effetto che lo YAML non descrive: `handler:` e un po' di Python, [Estendere PachiMud](../estendere.md#un-incantesimo-con-un-effetto-in-python).
