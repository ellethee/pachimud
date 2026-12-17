---
type: Module
title: Estensione casino (slot machine)
description: "Casa da gioco con slot machine, jackpot e obiettivo gambler; src/pachimud/extras/casino/."
tags: [extra, casino]
status: stable
generated:
  by: claude-code/sonnet-5.5
  at: "2026-12-15T18:00:00Z"
sources:
  - id: src
    resource: /src/pachimud/extras/casino
---
# Estensione casino

Comando `play [puntata]` (alias `gioca`) solo in stanze con la spec di stanza `casa_da_gioco` (definita in `definitions/tables/specs.yaml`). Doc: `docs/casa-da-gioco.md`.[^src]

| file | ruolo |
|---|---|
| `__init__.py` | `register()` |
| `definitions/tables/specs.yaml` | dichiara la spec di stanza `casa_da_gioco` (`implemented: true`, niente Python) |
| `commands.py` | comando `play`/`gioca` |
| `service.py` | regole: tre rulli, premi, montepremi (in memoria, salvato su `ext_casino`), `RNG` iniettabile e parametro `rng` di `play` |
| `models.py` | tabella `ext_casino` (riga unica col montepremi); `load_pool` all'avvio, `_save` dopo ogni partita |
| `slots.yaml` | pesi dei simboli, premi, simbolo del jackpot |
| `definitions/locales/{it,en}/casino.yaml`, `commands/casino/play.yaml` | testi |

- Puntata min 10, max 1000, seme del montepremi 500, 10% di ogni puntata al montepremi: `extension_settings.casino`. RTP circa 87% (il banco tiene circa il 13%).
- Obiettivo `gambler`: contatore `jackpots`, `objectives.add` quando esce il jackpot (tre sette).
- Limiti: montepremi unico per tutte le stanze; il salvataggio e' in background (un crollo a meta' puo' perdere l'ultima puntata); stanza di esempio in `examples/eventi/` (`test_example_eventi.py` la valida).
- Test: `tests/test_extra_casino.py`. Vedi `/modules/extras-overview.md`, `/modules/objectives.md`.

[^src]: letti `extras/casino/*`, `docs/casa-da-gioco.md`.
