---
type: Module
title: Difese del server (security)
description: "Throttle dei login, limite connessioni per IP, creazione account, secchio dei comandi, tetti su righe, GMCP e buffer; in server/security.py."
tags: [server, security]
status: stable
generated:
  by: claude-code/sonnet-5.5
  at: "2026-12-15T12:00:00Z"
sources:
  - id: src
    resource: /src/pachimud/server/security.py
---
# Difese del server (security)

## Scopo
Tutto in memoria (niente DB, si azzera al riavvio), configurato da `security:` in `pachimud.yaml` (`config.schema.pachimud::SecurityConfig`). `security.enabled: false` spegne ogni controllo. Dettagli operativi: `docs/sicurezza.md`.

## File chiave
| file | ruolo | simboli |
|---|---|---|
| `server/security.py` | difese | `Security`, `Throttle`, `RateBucket`, `client_ip`, `minutes_left` |
| `server/line_reader.py` | riga in ingresso con tetto | `readline_limited` |
| `server/player.py` | usa tutto | `Player.bucket`, `throttled`, `on_gmcp`, `write` (buffer) |
| `server/protocols.py` | IP vero dietro proxy | `proxied_server`, `parse_proxy_header` |
| `server/colors.py` | niente colori falsi dai mortali | `escape_colors` |

## Meccanismi
| difesa | dove | regola |
|---|---|---|
| blocco login per IP | `Security.by_ip` (`Throttle`) | `login_max_failures` errori in `login_window` s -> blocco `login_lockout` s, raddoppia a ogni ripetizione fino a `login_lockout_max` |
| blocco per account | `Security.by_account` | chiave `account|ip` (`_pair`): chi sbaglia da un IP non chiude fuori l'account agli altri; soglia `account_max_failures` |
| connessioni per IP | `Security.connect/disconnect` | `max_connections_per_ip` (0 = nessun limite); motivi di rifiuto `locked`, `crowded`; messaggi `login.locked`, `login.too_many_connections` |
| account creati | `can_create_account`, `account_created` | `max_accounts_per_ip_hour` nell'ultima ora |
| comandi al secondo | `new_bucket` -> `RateBucket` | `commands_per_second`, `command_burst`; `flood_disconnect` scarti di fila chiudono (immortali esenti: `Player.throttled`) |
| riga troppo lunga | `readline_limited` | `max_line_length`: oltre, chiude la connessione; `Player.ask` tronca e toglie i caratteri di controllo (`strip_control_chars`) |
| memoria delle difese | `Throttle._purge`, `_MAX_ENTRIES` | `max_tracked`: si buttano prima le voci scadute, poi le piu' vecchie non bloccate |
| IP esentati | `exempt_ips` (default localhost) | mai bloccati per login ne' connessioni |
| GMCP in ingresso | `Player.on_gmcp` | `GMCP_BURST`=20, `GMCP_PER_SECOND`=5, `GMCP_MAX_SIZE`=4096 caratteri; il resto e' scartato |
| output | `Player.write` | `MAX_OUTPUT_BUFFER` 1 MB: client che non legge -> chiuso |
| colori | `Player.ask`, `start_listening` | `{...}` e `$c..` dei mortali sono resi inerti (`escape_colors`); solo livello > `balance.levels.max_mortal` li puo' usare |

## Invarianti e trappole
- `client_ip` legge solo il socket (`peername`), mai ci si fida del client; dietro proxy/Docker tutti possono sembrare lo stesso IP: usare `protocols.proxy_protocol_from` (solo proxy fidati: chi e' in elenco dichiara l'IP che vuole).
- `login_ok` azzera solo l'account+IP, non l'IP (altrimenti chi ha un account suo si azzererebbe il blocco provando account altrui).
- Mai la password nel log (`login_failed` logga solo IP e account).
- `Security` accetta `clock` iniettabile (test); `Throttle` e `RateBucket` anche.

## Test
`tests/test_security.py`, `test_proxy_protocol.py`, `test_login.py`, `test_colors.py`.

## Collegamenti
`/modules/server.md`, `/modules/config.md`; `docs/sicurezza.md`.

[^src]: letti: `server/security.py`, `server/line_reader.py`, `server/player.py`, `server/protocols.py`, `config/schema/pachimud.py`.
