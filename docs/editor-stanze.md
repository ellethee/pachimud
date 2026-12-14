# Editor delle stanze in gioco

Nucleo (non un'estensione). `redit` (`edstanza`, livello 53) modifica la stanza in cui ti trovi **scrivendo nel `rooms*.yaml` che la definisce**:
il YAML resta la fonte di verita' del mondo. Codice: `command/redit.py` e `zone/editor.py`.

| Comando | Effetto |
|---|---|
| `redit nome <testo>` | cambia il nome |
| `redit desc <testo>` / `desc+ <testo>` | sostituisce / aggiunge un paragrafo alla descrizione (`\n` va a capo) |
| `redit settore <settore>` | cambia il settore (`INSIDE`, `CITY`...) |
| `redit flag <flag>` | accende o spegne un flag di stanza (nome o alias del catalogo) |
| `redit uscita <dir> <vnum>` / `<dir> -` | imposta o toglie un'uscita (a senso unico; porta e parole chiave restano) |
| `redit scava <dir> [vnum]` | collega con andata e ritorno una stanza: nuova (la prima libera della zona) o esistente |
| `redit extra <parole> = <testo>` / `<parole> -` | aggiunge, cambia o toglie una descrizione extra |
| `redit crea <vnum> <nome>` | stanza nuova, senza uscite, nella zona |
| `ingressowild <blocco> <x> <y> [dir]` (`wildlink`, con l'estensione wild) | la stanza in cui sei diventa l'ingresso della cella x,y del blocco |

- Prima di scrivere il risultato e' controllato con lo schema (`RoomProto`, `LoaderWildFile`): una modifica non valida non tocca il file.
  Il file vecchio resta come `<file>.bak` (solo l'ultimo passo). I commenti e lo stile del file si conservano (ruamel); le liste corte possono diventare a elenco.
- Con strati di contenuti, si scrive sul file dello strato che definisce la stanza (l'ultimo); le stanze nuove vanno in `rooms.yaml` della cartella principale della zona.
- Dopo ogni modifica la zona si **ricarica** (`reloadzone`): mob e oggetti si rifanno (i giocatori restano dove sono).
- Il livello minimo e' in `definitions/commands/admin.yaml` (`min_level`), cambiabile con uno strato.
- Non si editano da gioco mob, oggetti e reset.
