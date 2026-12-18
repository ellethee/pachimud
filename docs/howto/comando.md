# Come si fa: un comando nuovo

Aggiungiamo `inchino`: chi lo scrive vede un breve testo. Niente Python: è un comando **dichiarato** (`type: text`). I cinque tipi che si
dichiarano in YAML sono nella sezione «Comandi» di [Creare e controllare](../contenuti.md#comandi-alias-metadati-e-comandi-senza-python).
Per un comando con logica propria (un bersaglio, un controllo) serve il Python: [Un'estensione](estensione.md).

## Prima di cominciare

Serve un `pachimud.yaml` con una cartella di contenuti tua (`definition_path`). I comandi vanno lanciati da lì.

## 1. Creare i file

```bash
pachimud new command inchino --type text
```

Scrive cinque file:

```text
commands/inchino.yaml               la voce del comando
locales/it/command_inchino.yaml     l'aiuto in italiano
locales/en/command_inchino.yaml     l'aiuto in inglese
texts/inchino.it.txt                il testo mostrato, in italiano
texts/inchino.en.txt                il testo mostrato, in inglese
```

Gli altri tipi: `toggle` (acceso/spento), `move` (una direzione), `position` (sit, stand, rest, sleep). Un comando che esegue
un'abilità (`type: skill`) si scrive a mano insieme alla sua skill: [Una magia nuova](abilita.md).

## 2. La voce

`commands/inchino.yaml`:

```yaml
commands:
  inchino:
    type: text
    group: saluti                       # il gruppo in cui `comandi` lo elenca
    group_description: I gesti di cortesia
    description: Ti inchini davanti a tutti.
    text: inchino                       # il file texts/inchino.<lingua>.txt
    min_position: STANDING              # da che posizione si può usare
    lang_aliases: {it: [inchinati]}     # altri nomi, per lingua
```

Campi facoltativi di ogni comando: `aliases`, `shortcuts`, `min_level`, `waits`... La tabella è in
[Creare e controllare](../contenuti.md#comandi-alias-metadati-e-comandi-senza-python). Un alias già preso da un altro comando non si registra:
`validate` lo dice (`command-alias-skipped`).

## 3. I testi

Il testo mostrato, nella lingua di chi gioca: `texts/inchino.it.txt` e `texts/inchino.en.txt` (anche più righe).

L'aiuto va nei cataloghi, e la chiave segue il gruppo: `commands.<gruppo>.<comando>.help.*`. Poiché il gruppo qui è `saluti`
(non più `inchino`, come l'aveva scritto `new`), si cambia anche la chiave. `locales/it/command_inchino.yaml`:

```yaml
commands:
  saluti:
    inchino:
      help:
        usage: inchino
        description: Mostra come si fa un inchino come si deve.
```

E lo stesso in `locales/en/command_inchino.yaml`, in inglese.

## 4. Controllare

```bash
pachimud validate --strict
pachimud locale check
```

```text
0 errori, 0 avvisi (2 strati di contenuti).
2 lingue (en, it), 2967 chiavi, 0 errori.
```

Poi riavviare il server (o `content.reload` con `kind: commands`) e provare `inchino`, `inchinati`, `help inchino`.

## Se qualcosa non va

| Sintomo | Di solito è |
|---|---|
| `locale-missing` e `locale-extra` | l'aiuto sta sotto un gruppo diverso da `group` (passo 3) |
| `text-missing-language` | manca `texts/<text>.<lingua>.txt` per una lingua (avviso) |
| `command-group-missing` | manca `group` nella voce |
| `command-alias-skipped` | l'alias è già di un altro comando o è l'abbreviazione di uno |
| `command-declared-exists` | il nome è quello di un comando che esiste già in Python: scegli un altro nome |
| `inchino` non risponde | il personaggio non è nella `min_position` richiesta |

## Più in là

- Un comando con un interruttore (`toggle`) e due messaggi: `pachimud new command nocanti --type toggle`.
- Cambiare solo alias e posizione di un comando che c'è già: una voce in `commands/*.yaml` senza `type` (nessun file nuovo).
- La logica in Python: [Un'estensione](estensione.md) e l'esempio [`brew`](../esempio-brew.md).
