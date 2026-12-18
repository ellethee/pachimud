# livectl su pachimud

Implementa il protocollo `livectl` v1 (spec nel repo pachimudeditor, `docs/backend/live-control-protocol.md`) con un componente asyncio nello stesso processo del gioco (`src/pachimud/server/livectl/`). Ogni comando gira nel loop del gioco: e' atomico rispetto ai comandi dei giocatori.

## Configurazione (`pachimud.yaml`)

```yaml
livectl:
  enabled: true
  socket_path: /percorso/assoluto/pachimud.sock   # socket Unix, umask 0177, SO_PEERCRED sull'UID
  allow_write: false                              # true abilita zone.reset, zone.reload, content.reload, board.delete e board.clear
  audit_path: ""                                  # default: livectl.audit accanto al socket
  max_connections: 4
  hello_timeout: 5.0                              # secondi per presentarsi con il token
  idle_timeout: 300.0                             # secondi di silenzio dopo i quali una connessione autenticata si chiude
  rate_per_second: 20                             # richieste al secondo per connessione
  min_token: 32                                   # lunghezza minima del token
```

Token: variabile d'ambiente `LIVECTL_TOKEN` (almeno `min_token` caratteri, 32 di serie), letta all'avvio e rimossa dall'ambiente. Se manca o e' corta il canale non parte e il gioco si avvia comunque.

## Comandi

Classe `read`: `ping`, `info`, `who`, `player.get`, `zone.list`, `instances.list`, `content.validate`, `board.list`, `perf.stats`. Classe `write` (solo con `allow_write`): `zone.reset`, `zone.reload`, `content.reload` (vedi `docs/contenuti.md`, "Ricarica a caldo"), `board.delete`, `board.clear`. Non ci sono `player.set`, `load.mob`, `load.obj`, `echo` e la feature `inventory`.

Particolarità delle risposte:

- `who`: `race` e' l'id stringa (`human`), `levels` ha come unica chiave la classe (`warrior`), `sex` e `position` sono i valori numerici di `Sex` e `Position`; `idle` e `invisible` sono sempre 0, `immortal` sempre false.
- `player.get` `fields` (sola lettura): `level`, `gold`, `bankGold`, `exp`, `hit`, `maxHit`, `mana`, `maxMana`, `alignment`, `roomVnum`, `position`, `str`, `dex`, `con`, `int`, `wis`, `chr`, `hunger`, `thirst`.
- `zone.list`: `{"zones": [{index, num, name, bottom, top, lifespan, age, reset_mode, started}]}`; `index == num ==` vnum della zona, `age` sempre 0, `started` = zona caricata in memoria.
- `zone.reset` {zone | room, only_if_empty?} -> `{zone, name, executed}`. Una zona non ancora caricata viene caricata (e resettata). Il reset ricrea mob e oggetti della zona (non si accumulano).

### `zone.reload` (estensione pachimud, classe `write`)

Params `{"vnum": <vnum zona>}`. Rilegge dai YAML stanze, prototipi di mob e oggetti e reset della zona, ricrea mob e oggetti. I giocatori restano nella stanza (se esiste ancora). Risposta `{"zone", "name", "reloaded": true, "rooms", "mobs", "objects"}`. Errori: `not_found`; `reload_failed` se un file della zona non e' valido (stanze, prototipi e reset restano quelli di prima, mob e oggetti vivi non vengono toccati); `params` = `{zone, errors: [{severity, level, code, message, file, line}]}`, gli stessi problemi di `content.validate` limitati ai file della zona (se la validazione non ne trova, un solo elemento `load-failed` col testo dell'eccezione e `file`/`line` null).

### `instances.list` (estensione pachimud, classe `read`)

Params: uno solo tra `roomVnum`, `mobVnum`, `objVnum`, `zoneVnum` (mob e oggetti a terra di tutta la zona); `limit` 1..200 (default 100). Risposta `{"instances": [{"instanceId", "kind": "mob"|"obj", "vnum", "roomVnum"}], "count", "truncated"}`. Per `objVnum` e `roomVnum` gli oggetti sono quelli a terra nelle stanze (non quelli portati o indossati).

### `perf.stats` (estensione pachimud, classe `read`)

Params `{"reset"?: bool}`. Le durate misurate dal Ticker (`Ticker.timings`, `docs/prestazioni.md`), in memoria dall'avvio o
dall'ultimo azzeramento: `{"pulse", "budget_ms", "timings": {<nome>: {count, mean_ms, p95_ms, max_ms, over_budget}}, "world":
{players, mobs, objects}}`. I nomi sono gli handler del Ticker (`violence`, `mobiles`, `tick_characters`, `update_zones`,
`save_characters`, `mud_hour`, `gmcp`, `flow`...) piu' `pulse` (tutti gli handler di un pulse), `lag` (quanto il pulse e' partito in
ritardo) `save_round` (un giro del salvataggio periodico, che gira in un task a parte) e `gc` (le raccolte del garbage collector dalla generazione 1 in su). `p95_ms` e' sugli ultimi 4096 campioni,
`over_budget` conta le durate oltre `budget_ms` (50). Con `reset: true` le misure si azzerano dopo la lettura (nessuno stato di gioco
cambia): `tools/load_test.py` lo usa per misurare solo la fase di gioco. La chiave `metrics` ha le metriche del server (giocatori, link
dead, picco, comandi ed errori, login, salvataggi, p95 di `pulse` e `lag`, uptime, RSS), le stesse della riga `Metriche:` del log
(`docs/osservabilita.md`); `reset` non le azzera, salvo `slow_pulses` che viene dalle durate.

### `info`

`players`: `playing`, `linkdead` (i personaggi link dead nel mondo), `connecting`. `world`: `zones`, `mob_protos`, `obj_protos`. Piu' `mud`, `started_at`, `now`, `uptime_s`, `pulse`, `ticks`.

## Limiti noti
- Il limite di richieste e' per connessione (20/s), non globale.


## Bacheche

Il gioco tiene i messaggi delle bacheche in memoria (il numero con cui si legge e' la posizione) oltre che nel DB (`board_message`): una `DELETE` fatta sul DB da fuori lascerebbe i messaggi visibili ai giocatori. Per moderare si usano queste operazioni, che aggiornano DB e memoria insieme. I messaggi si indicano con l'**id riga** di `board_message`, non con la posizione.

| Comando | Classe | Parametri | Risposta |
|---|---|---|---|
| `board.list` | read | - | `[{"board_id": str, "count": int}]`: le bacheche gia' caricate dal gioco (vuoto finche' nessuno ne ha aperta una; l'elenco completo si legge dal DB) |
| `board.delete` | write | `board_id: str`, `id: int` | `{"ok": true, "board_id", "id", "remaining"}`; messaggio (o bacheca) inesistente: errore `not_found` |
| `board.clear` | write | `board_id: str` | `{"ok": true, "board_id", "removed"}` |

Dopo uno svuotamento si puo' scrivere di nuovo (il limite `max_messages` conta i messaggi rimasti).
