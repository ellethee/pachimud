# Spedizioni di clan

**Estensione opzionale**: `extensions: [pachimud.extras.clan, pachimud.extras.expedition]` in `pachimud.yaml` (usa la gloria e il diario dei clan).
Codice in `src/pachimud/extras/expedition/`. Spenta, gli `expedition*.yaml` sono ignorati da `validate` e il comando `expedition` non esiste.
Nessuna tabella: le spedizioni in corso sono in memoria (un riavvio le annulla).

Il Cerchio di Comando di un clan (livello sociale 1 o 2) lancia una spedizione in una zona "dimensionale"; i membri si uniscono entro un tempo
limite, poi ogni mob ucciso da un partecipante nelle stanze della spedizione vale **uno scalpo** (per giocatore e per spedizione).

## Le spedizioni (`expedition*.yaml` nella cartella di una zona)

```yaml
expeditions:
  - id: faglia
    name: La Faglia Dimensionale
    room: 12001        # stanza d'ingresso, dove sono portati i partecipanti
    rooms: [12001, 12002, 12003]   # stanze dove i mob uccisi danno scalpi (vuoto: solo `room`)
    goal: 10           # scalpi del clan che chiudono la spedizione con successo
    gather: 120        # secondi per unirsi dal lancio
    duration: 1800     # secondi di spedizione dopo il raduno
    glory_win: 15      # gloria al clan se l'obiettivo e' raggiunto
    glory_scalp: 1     # gloria al clan per ogni scalpo, anche senza successo
```

`pachimud validate` controlla gli identificatori (`expedition-duplicate`) e le stanze (`expedition-room-missing`).

## Il comando `expedition` (`spedizione`)

- `expedition <id>`: il Cerchio di Comando lancia la spedizione (e si unisce).
- `expedition join`: un membro connesso del clan si unisce durante il raduno (portato in `room`, ricorda da dove parte).
- `expedition end`: il Cerchio di Comando la chiude in anticipo.
- `expedition`: stato (scalpi, tempo).

## Svolgimento

1. Raduno (`gather` secondi); senza partecipanti la spedizione e' annullata.
2. Per `duration` secondi i mob uccisi (anche da un seguace) da un partecipante nelle stanze della spedizione danno 1 scalpo a lui e al clan.
3. Finisce a `goal` scalpi (la chiude chi da lo scalpo decisivo), a fine tempo o con `expedition end` (la chiude chi l'ha lanciata o chi la termina).
4. Tutti tornano dov'erano; il clan guadagna `glory_scalp` x scalpi piu' `glory_win` se ha raggiunto l'obiettivo; nota nel diario (`cldiario`).
5. Chi chiude la spedizione avendo **almeno 5 scalpi suoi** fa avanzare il contatore `expeditions_ended`: l'obiettivo **GUARDIANO DIMENSIONALE** si
   completa a 5 spedizioni chiuse cosi'.

## Scelte inventate e limiti

- Una spedizione per clan e per definizione alla volta; nessun divieto di fuga o uscita; chi muore, muore normalmente (nessuna "morte sicura").
- Gli scalpi non sono un oggetto ne' una valuta: sono solo un conteggio della spedizione (non quelli delle invasioni).
- I mob sono quelli della zona (reset normali): la zona dimensionale va popolata nei suoi file; la spedizione non li genera. L'esempio sta in `examples/eventi/zones/estensioni/` (sala da gioco, faglia con `expedition.yaml`, studio del saggio): per provarlo si mette `examples/eventi` in `extra_definition_paths`.
- In memoria: un riavvio annulla; chi rientra in una stanza della spedizione senza spedizione torna alla stanza iniziale.
