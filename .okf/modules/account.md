---
type: Module
title: Account
description: "Modello Account (login, password Argon2id, lingua, obiettivi di profilo) in account/"
tags: [account, auth, security]
status: stable
generated:
  by: claude-code/sonnet-5.5
  at: "2026-12-15T12:00:00Z"
sources:
  - id: src
    resource: /src/pachimud/account/
---
# Account

**Scopo.** Un `Account` (tabella `account`) possiede piu' personaggi; il login del server lo autentica e poi fa scegliere/creare un personaggio. Piccolo pacchetto: 3 file, 3 funzioni di sicurezza.

## File chiave

| file | ruolo | simboli |
|---|---|---|
| `account/__init__.py` | riesporta `Account` | |
| `account/models.py` | modello ORM e operazioni async | `Account` (`create`, `get_by_username`, `check_password`, `set_password`, `touch_login`), `UserAlreadyExistsError` |
| `account/security.py` | hash delle password | `hash_password`, `verify_password` (argon2-cffi `PasswordHasher` con i parametri di default) |

## Colonne di `account`
`id`, `username` (unico, indice), `password_hash` (String 255), `email` (nullable, unica), `created_at`, `last_login_at`, `is_banned`,
`language` (codice di un catalogo di `definitions/locales/`; `None` = lingua predefinita del server), `objectives` (JSON `{"counters","seen","done"}`, vedi `objectives/service.py`),
relazione `characters` -> `PlayerCharacter` ([/modules/character-persistence.md](/modules/character-persistence.md)).

## Flussi e invarianti
- `get_by_username` confronta in minuscolo (`func.lower`); se esistono varianti di maiuscole (account creati prima) vince quella scritta identica, poi la piu' vecchia (`order_by id`). Carica `characters` con `selectinload`.
- Argon2 costa decine di ms e 64 MB: `create`, `check_password` e `set_password` lo eseguono in `asyncio.to_thread`, mai nel loop (altrimenti ogni login bloccherebbe tutti).
- `create` converte `IntegrityError` (username/email duplicati) in `UserAlreadyExistsError`.
- `verify_password` ritorna `False` (mai eccezioni) per `VerifyMismatchError`/`VerificationError`/`InvalidHash`.
- Chi usa l'account: `server/login.py` (`authenticate`, `create_account`, `change_password`, `delete_character`, rifiuto di `is_banned`, `touch_login`), `server/player.py` (campo `account`), `objectives/` (contatori di profilo).
- Le sessioni DB vengono da `server.instance.get_server().get_session()`.
- Difese contro tentativi di login: `server/security.py` (non qui): [/modules/server.md](/modules/server.md); `docs/sicurezza.md`.

## Test
`tests/test_login.py` (usa `hash_password`), `test_security.py`, `test_database.py`, `test_hardening_f114.py`.

## Collegamenti
[/modules/character-persistence.md](/modules/character-persistence.md), [/modules/server.md](/modules/server.md), [/modules/objectives.md](/modules/objectives.md). Docs: `docs/sicurezza.md`.

[^src]: account/__init__.py, account/models.py, account/security.py; server/login.py (chiamanti).
