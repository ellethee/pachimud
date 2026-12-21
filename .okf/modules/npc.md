---
type: Module
title: "NPC: dialogo con LLM"
description: "Dialogue: risposte dei mob con persona tramite LLM locale (Ollama/OpenAI-compatibile) in npc/dialogue.py"
tags: [npc, llm, dialogue, config]
status: stable
generated:
  by: claude-code/sonnet-5.5
  at: "2026-12-15T12:00:00Z"
sources:
  - id: src
    resource: /src/pachimud/npc/
---
# NPC (dialogo con LLM)

**Scopo.** Prototipo opzionale (spento di default): un `tell` verso un mob che ha una `persona` fa rispondere un LLM locale. Il modello restituisce solo testo, mai comandi; il server lo consegna come un normale `tell`.
Il comportamento degli NPC in generale (mob vivi, trigger) e' altrove: [/modules/mob.md](/modules/mob.md), [/features/triggers.md](/features/triggers.md). `npc/__init__.py` e' vuoto salvo il docstring.

## File chiave

| file | ruolo | simboli |
|---|---|---|
| `npc/dialogue.py` | client HTTP, prompt di sistema, storico, ripulitura | `Dialogue` (`can_reply`, `reply`), `Busy`, `post_json`, `clean` (il prompt e il nome della lingua stanno in `dialogue.*` dei cataloghi; i tetti in `balance.limits`) |
| `config/schema/pachimud.py` | impostazioni | `LlmConfig` (campo `llm` di `PachimudConfig`) |
| `command/socials.py` | aggancio al comando `tell` | `tell` -> `npc_answer(speaker, mob, text)` |
| `mob/mob.py` | campo `persona: str` (dal prototipo) | |

## Configurazione (`llm:` in `pachimud.yaml`, vedi `pachimud.yaml.example`)
`enabled` (False), `api` (`ollama`: `/api/chat`; `openai`: `/v1/chat/completions`, per llama-server/LM Studio), `url` (default `http://localhost:11434`), `model`, `timeout` (s, 20), `max_concurrent` (2),
`history` (scambi ricordati per coppia, 6), `max_tokens` (120), `temperature` (0.7), `max_chars` (400).

## Flussi e invarianti
1. `command/socials.py::tell`: se il mob e' sveglio scatta prima il trigger `tell` (`engine.fire`): se risponde lo script, l'LLM non parte. Altrimenti, se `server.dialogue.can_reply(mob)` (LLM acceso e `persona` non vuota),
   `spawn(npc_answer(...))`: il comando non aspetta.
2. `Dialogue.reply`: un solo giocatore alla volta puo' avere una richiesta in corso (`_busy`, altrimenti `Busy` -> messaggio `npc_busy`); semaforo `max_concurrent`; la POST bloccante (`urllib`) gira in `asyncio.to_thread` con `wait_for(timeout + 1)`.
3. Prompt: `dialogue.system_prompt` del catalogo della lingua del giocatore (nome, `persona`, `dialogue.language_name`), massimo due frasi, niente istruzioni/azioni; l'input del giocatore e' troncato a `balance.limits.npc_input_max`.
4. `clean`: una riga, via `{...}` (codici colore) e caratteri di controllo, toglie il prefisso `Nome:`, al massimo `sentences`=2 frasi e `max_chars`, con `...` se tagliata.
5. Errori di rete/timeout/formato (`OSError`, `TimeoutError`, `KeyError`, `IndexError`, `TypeError`, `ValueError`) -> `None` -> messaggio `npc_silent`. Dopo la risposta `npc_answer` non scrive nulla se il giocatore e' uscito o non e' piu' nella stanza del mob.
6. Storico per chiave `(nome giocatore, id(mob))` in `deque(maxlen=history*2)`; oltre `MAX_CONVERSATIONS` si dimentica la piu' vecchia (ogni reset ricrea i mob con id nuovo). Lo storico si aggiorna solo se la risposta e' valida.
- `Dialogue` e' creato in `server/pachimud_server.py` (`server.dialogue`) con `cfg.llm` e il traduttore in vigore (una funzione, il server lo rilegge alla ricarica); `post` e' iniettabile per i test (`post: Callable`).

## Test
`tests/test_dialogue.py`.

## Collegamenti
[/modules/mob.md](/modules/mob.md), [/modules/command-core.md](/modules/command-core.md), [/modules/server.md](/modules/server.md), [/modules/config.md](/modules/config.md).

[^src]: npc/dialogue.py, npc/__init__.py, config/schema/pachimud.py (`LlmConfig`), command/socials.py (`tell`, `npc_answer`), mob/mob.py (`persona`).
