---
type: Module
title: "Estensione challenge"
description: "Sfide uno contro uno con oggetto in palio, PKILL ammesso durante la sfida; in src/pachimud/extras/challenge"
tags: [extras,challenge,pvp]
status: stable
generated:
  by: claude-code/sonnet-5.5
  at: "2026-12-15T12:00:00Z"
sources:
  - id: src
    resource: /src/pachimud/extras/challenge/__init__.py
---
# Estensione challenge

**Scopo.** Sfide a duello mortale 1 contro 1 (manuale 8.3): tre passi (lancio, accettazione, conferma, ciascuno entro 1 minuto) con un oggetto in palio per parte, 5 minuti di preparazione, 10 di sfida; il vincitore prende l'oggetto dell'avversario e punti-sfida, lo sconfitto perde l'oggetto e il 5% dell'esperienza. Attivare con `extensions: [pachimud.extras.challenge]`; convenzioni: `/modules/extras-overview.md`. Le arene (stanze `ARENA`) restano del nucleo.[^src]

## File chiave

| file | ruolo | simboli |
|---|---|---|
| `__init__.py` | `register()`: `character_state("challenge", ChallengeState)`, `model_module`, `setup()` | |
| `setup.py` | `pvp_allowed(service.allows_pvp)`, `death_rule(service.settle)`, `quit_blocker(service.no_quit)`, `on_event("second", service.update)` | |
| `service.py` | regole e stato in memoria | `Duel` (dataclass: `challenger`, `challenged`, `stake_a`, `stake_b`, `stage` 1-3, `offered_at`, `start_at`, `end_at`, `started`), `DUELS`, `request`, `find`, `active`, `expire_offers`, `update`, `remaining`, `settle`, `allows_pvp`, `no_quit`, `stats`, `ranking`, `announce`; costanti `PREPARATION_SECONDS`=300, `DURATION_SECONDS`=600, `STEP_SECONDS`=60, `EXP_LOSS_PERCENT`=5, `POINTS_PER_WIN`=100, `RANKING_FROM`=200 |
| `commands.py` | `challenge` (`sfida`, gruppo `duel`): `challenge <pg> <oggetto>`, `info`/`tempo`/`time`, `statistiche`/`stats`, `classifica`/`ranking` | |
| `models.py` | `ChallengeState` (`ext_challenge`, JSON `data`: `wins`, `losses`, `points`) | |
| `definitions/locales/{it,en}/challenge.yaml` | chiavi `fight.duel.*` e `fight.pvp.no_pkill`; `.../commands/duel/duel.yaml`: `commands.duel.*` | |

## Flussi e invarianti
- `request(ch, target, item_word)` fa avanzare `Duel.stage`: 1 lanciata -> 2 accettata dallo sfidato (mette il suo oggetto) -> 3 confermata dallo sfidante (annuncio del Banditore, `fight.duel.declared`). Le offerte non completate scadono con `expire_offers`.
- `update` (evento `second`): a `start_at` imposta `started=True` e annuncia; a `end_at` senza morti chiude in pareggio (`fight.duel.draw`).
- `allows_pvp` ammette il colpo solo fra i due duellanti e solo a sfida iniziata (non in preparazione).
- `settle` (hook `death_rule`, prima della perdita di esperienza): se l'uccisore (o il suo seguace, via `responsible`) e' l'avversario, scambia gli oggetti (`_swap_stake`, con `link_for_save` perche' i due si salvano insieme), toglie il 5% di esperienza, aggiorna `stats`, `objectives.add(winner, "duel_wins", arena_ok=True)` (obiettivo GLADIATORE) e ritorna `True` = niente perdita normale.
- `no_quit` impedisce di uscire durante una sfida dichiarata (chiave `fight.duel.no_quit`).
- Le sfide stanno in `DUELS` (memoria): un riavvio le annulla. La classifica (`ranking`) include solo i connessi con almeno `RANKING_FROM` punti. `POINTS_PER_WIN` e' una scelta nostra (il manuale non lo quantifica). Non ci sono scommesse, `VISUALE`, calo lento dei punti, titoli dei Cavalieri dell'Apocalisse.
- Il bersaglio del comando si cerca fra i connessi per prefisso del nome (`commands._online`).

## Persistenza
`ext_challenge.data` JSON; nessun'altra tabella.

## Test
`tests/test_extra_challenge.py`.

## Collegamenti
`/modules/extras-overview.md`, `/modules/fight.md`, `/modules/character.md`, `/features/joust.md` (PvP di clan analogo), `docs/estensioni-opzionali.md`.

[^src]: extras/challenge/{__init__,setup,models,commands,service}.py, locali it
