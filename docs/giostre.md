# Giostre di clan

**Estensione opzionale**: `extensions: [pachimud.extras.joust]` in `pachimud.yaml`, insieme a `pachimud.extras.clan` (la giostra usa la
gloria e il diario dei clan). Codice in `src/pachimud/extras/joust/`, schema in `docs/estensioni-opzionali.md`. Spenta, i file `joust*.yaml`
sono ignorati da `validate` e il comando `joust` non esiste. Non ha tabelle: le giostre in corso sono in memoria (un riavvio le annulla).

Due clan si sfidano in un'arena, **N contro N**, a morte **senza perdite**: chi cade e' eliminato, torna dov'era a PF pieni, senza cadavere
ne' perdita di esperienza. Ogni avversario eliminato vale **1 punto** alla squadra di chi lo ha colpito (anche con un seguace).

## Le arene (`joust*.yaml` nella cartella di una zona)

```yaml
arenas:
  - id: foro
    name: Il Foro
    room_a: 12001      # partenza della squadra che lancia la sfida
    room_b: 12002      # partenza della squadra sfidata
    max_size: 10       # giocatori per squadra, al massimo
    offer: 60          # secondi per accettare
    prepare: 30        # secondi in arena prima di poter combattere
    duration: 600      # secondi di combattimento
    glory_win: 10      # gloria al clan vincitore
    glory_loss: 5      # gloria tolta al clan sconfitto
```

`pachimud validate` controlla gli identificatori (`arena-duplicate`), le stanze (`arena-room-missing`) e che le due squadre non partano dalla stessa
stanza (`arena-same-room`). Una giostra alla volta per arena; con piu' arene si fanno piu' giostre insieme.

## Il comando `joust` (`clgiostra`)

- `joust <n> <sigla>`: il Cerchio di Comando (livello sociale 1 o 2) sfida il clan `<sigla>` con squadre di `n`; il clan sfidato ha `offer`
  secondi per rispondere.
- `joust si` / `joust no`: risponde il Cerchio di Comando del clan sfidato.
- `joust`: stato della giostra del proprio clan (tempo che manca, punti).

## Svolgimento

1. Accettata la sfida, le squadre sono scelte fra i membri **connessi e liberi** (non in combattimento, non Immortali, non in un'altra giostra) in
   ordine di nome; hanno la stessa taglia: il minimo fra `n` e i disponibili dei due clan (senza nessuno la giostra salta).
2. Sono portati nelle due stanze di partenza; per `prepare` secondi non ci si puo' colpire.
3. Per `duration` secondi il PKILL e' lecito **solo tra squadre avversarie**. La giostra finisce prima se una squadra e' tutta eliminata.
4. Vince chi ha piu' punti (a parita', chi ha perso meno giocatori), poi pareggio. Il vincitore guadagna `glory_win`, lo sconfitto perde
   `glory_loss` (mai sotto zero); in pareggio non cambia nulla. Una nota in **diario** di ciascun clan (`cldiario`) e' lo storico.
5. Chi e' ancora in piedi torna dov'era.

Durante la giostra non si esce dal gioco e sono vietati `flee`, `portal`, `doorway` e le magie con `escape: true` nel loro YAML (`teleport`,
`word_of_recall`, `portal`, `succor`, `astral_walk`, `summon`...), da qualunque parte arrivino: `cast`, pergamene, pozioni, bacchette, bastoni. Chi rientra in una stanza di partenza senza giostra (riavvio) torna alla stanza iniziale.

Ogni punto fa avanzare il contatore `joust_points` del profilo: l'obiettivo **SIGNORE DELLE GIOSTRE** si completa a 200 punti totali.

## Nel nucleo

Un solo aggancio nuovo: `death_save(fn(vittima, assassino) -> bool)` in `pachimud.api` (come `death_rule`, ma prima della morte): se una regola ritorna
vero il giocatore non muore (nessun cadavere ne' perdita); la giostra lo usa per eliminare. Vale per ogni morte che passa da `saved_by_room`.

## GMCP

Il pacchetto `Clan.Joust` (`docs/gmcp.md`) dice al client grafico italiano fase, arena, punti e chi e' ancora in piedi nelle due squadre.

## Non fatto

- `clstorico` (lo storico e' nelle note di diario), spedizioni, scommesse, spettatori, classifica dei clan.
- Le giostre non sopravvivono al riavvio; chi e' scollegato resta in squadra fino alla fine e conta come presente.
- La scelta dei giocatori non guarda il livello militare: sono i primi per nome.
