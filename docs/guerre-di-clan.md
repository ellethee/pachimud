# Guerre di clan

**Estensione opzionale**: `extensions: [pachimud.extras.clan, pachimud.extras.clanwar]` in `pachimud.yaml` (la guerra usa clan, gloria e diario).
Codice in `src/pachimud/extras/clanwar/`, schema in `docs/estensioni-opzionali.md`. Spenta, il comando `clanwar` non esiste. La tabella `clan_war`
e' una migrazione del nucleo (come quelle dei clan): una guerra **sopravvive al riavvio** (all'avvio le guerre vive si ricaricano dal DB).

Un clan dichiara guerra a un altro; se accetta, la guerra comincia dopo circa 48 ore e dura 24 ore reali. Ogni avversario **ucciso** vale **1 punto**
al clan di chi lo ha ucciso (anche con un seguace). Vince chi ha piu' punti; pareggio se uguali.

## Il comando `clanwar` (`clguerra`)

- `clanwar <sigla> <ore>`: il Cerchio di Guerra (**livello militare** 1 o 2) dichiara guerra al clan `<sigla>`; `<ore>` e' l'attesa prima
  dell'inizio, entro `start_hours` +- `start_tolerance` (di serie 44..52).
- `clanwar si` / `clanwar no`: risponde il Cerchio di Guerra del clan sfidato entro `accept_hours`; senza risposta, o all'ora d'inizio, la dichiarazione decade.
- `clanwar`: stato della guerra del proprio clan (tempo che manca, punti). Chi del Cerchio di Guerra sfidato entra in gioco ricorda la dichiarazione.

Un clan ha **una sola guerra alla volta** (dichiarazione compresa); due clan che ne hanno finita una aspettano `cooldown_hours` prima di un'altra.

## Impostazioni (`extension_settings.clanwar` in `pachimud.yaml`)

```yaml
extension_settings:
  clanwar:
    mode: pk              # pk | safe
    accept_hours: 24      # ore per accettare
    start_hours: 48       # ore alla partenza...
    start_tolerance: 4    # ... +- queste, a scelta di chi dichiara
    duration_hours: 24    # durata della guerra
    glory_win: 20         # gloria al vincitore
    glory_loss: 10        # gloria tolta allo sconfitto (mai sotto zero)
    cooldown_hours: 72    # pausa tra due guerre degli stessi clan
```

Tutto facoltativo; campi sconosciuti o `mode` diverso da `pk`/`safe` fermano l'avvio con l'errore. `extension_settings` e' una sezione generica del nucleo:
ogni estensione legge la sua e la valida con un proprio modello.

- **`pk`** (di serie): la morte e' quella normale (cadavere, perdite di esperienza); il PKILL e' lecito **solo tra i due clan in guerra**, dall'ora d'inizio alla fine.
- **`safe`**: chi muore ucciso da un nemico in guerra torna alla **stanza iniziale a PF pieni**, senza cadavere ne' perdite (come le giostre, via `death_save`).

Prima dell'inizio non c'e' PKILL. La morte per altre cause (veleno, mob) non da' punti.

## Punti, gloria, obiettivo

- Fine: il vincitore guadagna `glory_win`, lo sconfitto perde `glory_loss`; pareggio: nulla. Una nota nel **diario** di ciascun clan (`cldiario`) e' lo storico.
- Ogni punto fa avanzare il contatore `war_points`: l'obiettivo **FLAGELLO DEI CLAN** (`flagello_dei_clan`) si completa a 100 punti totali. L'obiettivo
  `signore_della_guerra` si completa a fine guerra per chi e' online nel suo clan, se il clan ha almeno 800 punti e lui almeno 20 uccisioni (`WARLORD_TOTAL`,
  `WARLORD_SINGLE`). Le uccisioni di ciascuno sono nella colonna `clan_war.kills`, quindi un riavvio a meta' guerra non le perde.

## Nel nucleo

`Character.clan_military` (livello militare, riempito da `sync_online` come `clan_social`) e la sezione generica `extension_settings`.

## GMCP

Il pacchetto `Clan.War` (`docs/gmcp.md`) dice al client grafico italiano stato, avversario, punti e minuti della guerra del suo clan.

## Non fatto

- Resa anticipata, tregue, alleanze, guerre a piu' clan, classifica.
- Le sigle dei clan sono testo nella tabella: un clan sciolto in guerra lascia la guerra, che finisce comunque (nessuna gloria a chi non c'e' piu').
- Il conteggio e' per uccisione di un giocatore avversario: niente punti per chi muore senza un uccisore.
- Provata in un server vivo (SQLite usa-e-getta, client telnet, tempi accorciati a mano nel DB): dichiarazione, accettazione, rifiuto del PKILL prima
  dell'inizio e per chi non e' in guerra, inizio all'ora, due uccisioni (cadavere, punti e `kills` nel DB), riavvio del server a guerra in corso,
  fine con gloria (+20 / mai sotto zero) e note di diario, pausa tra due guerre. Non provate dal vivo: modalita' `safe`, `no`/scadenza della
  dichiarazione, gli obiettivi `flagello_dei_clan` e `signore_della_guerra`, le uccisioni con un seguace.
