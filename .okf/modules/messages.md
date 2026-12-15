---
type: Module
title: "Messaggi: bacheche e posta"
description: "BoardStore (bacheche con copia in memoria) e posta fra giocatori su DB in messages/"
tags: [messages, boards, mail, database]
status: stable
generated:
  by: claude-code/sonnet-5.5
  at: "2026-12-15T12:00:00Z"
sources:
  - id: src
    resource: /src/pachimud/messages/
---
# Messaggi (bacheche e posta)

**Scopo.** Messaggi persistenti nel DB: le bacheche (oggetti `board` nelle stanze) e le lettere fra giocatori (ufficio postale).

## File chiave

| file | ruolo | simboli |
|---|---|---|
| `messages/models.py` | tabelle | `BoardMessage` (`board_message`), `MailMessage` (`mail_message`) |
| `messages/boards.py` | bacheche con copia in memoria, caricata una sola volta | `BoardStore`, `Msg`, `store(srv)` (crea `srv.board_store` alla prima richiesta) |
| `messages/mail.py` | posta (funzioni async su `srv`) | `real_name`, `send`, `has_mail`, `pending`, `discard` |
| `command/boards.py` | comandi `look board`/`read`/`remove` e scrittura (`_write_board`) | `board_commands` (`@command_interceptor`), `board_in_room`, `_write_board` |
| `command/mail.py` | comandi `mail`, `check`, `receive` (gruppo `mail`) | usa `messages.mail as mailbox` |

## Colonne
- `board_message`: `id`, `board_id` (indice), `author`, `title`, `text` (Text), `created_at`. Il numero con cui si legge (`read <n>`) e' la posizione (da 1) nella lista in memoria, ordinata per `id`; `board_id` e' `_id(board)` dell'oggetto bacheca.
- `mail_message`: `id`, `recipient` (nome in minuscolo, indice), `sender`, `text`, `created_at`.

## Flussi e invarianti
- **Bacheche**: `ensure_loaded(srv)` legge tutte le righe una volta (errore DB: log e si riprova all'accesso dopo); poi `messages(board_id)` e' la copia di lavoro. `add` salva nel DB e aggiunge in fondo; `pop`+`delete_row`
  (o `remove`) tolgono; `delete_id` e `clear` (per id riga/bacheca, caricano prima) servono ai comandi di gestione; `counts` per l'elenco. Il limite `max_messages` viene dal prototipo dell'oggetto bacheca (`command/boards.py`).
- **Posta**: `send` salva con `recipient.lower()`; `pending` ordina per `id`; **`discard` va chiamata dopo aver salvato chi ha ricevuto le lettere** (altrimenti un crash perde la posta). `has_mail` e' controllato all'ingresso in gioco (`server/player.py`).
  `real_name` risolve il nome esatto di un personaggio esistente senza distinguere le maiuscole.
- **Cancellazione personaggio**: `PlayerCharacter.delete_by_name` cancella anche le `MailMessage` del destinatario ([/modules/character-persistence.md](/modules/character-persistence.md)).
- Le funzioni prendono `srv` e usano `srv.get_session()`; niente import del server (evita cicli).

## Test
`tests/test_boards_mail.py`.

## Collegamenti
[/modules/character-persistence.md](/modules/character-persistence.md), [/modules/command-core.md](/modules/command-core.md), [/modules/object.md](/modules/object.md), [/modules/database.md](/modules/database.md).

[^src]: messages/boards.py, messages/mail.py, messages/models.py, messages/__init__.py; command/boards.py, command/mail.py, character/models.py (cancellazione), server/player.py (has_mail).
