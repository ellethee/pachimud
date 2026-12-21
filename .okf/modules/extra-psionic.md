---
type: Module
title: Struttura dell'estensione psionic
description: "Classe Psionico, 18 poteri mentali (`mind`) e 15 abilita'; src/pachimud/extras/psionic/."
tags: [extra, psionic, classi, magie]
status: stable
generated:
  by: claude-code/sonnet-5.5
  at: "2026-12-18T12:00:00Z"
sources:
  - id: src
    resource: /src/pachimud/extras/psionic
---
# Estensione psionic (classe Psionico e poteri mentali)

Attivazione: `extensions: [pachimud.extras.psionic]`. Spenta, la classe, le sue 33 skill e i 16 comandi non esistono. Resta nel nucleo la capacita' di classe `psionic` (`character/classes/abilities.py`): chi ha **solo** classi con quella capacita' lancia con `mind` e non con `cast` (`skill/casting.py::_may_cast`, modo `mind`), e `telepathy` (`command/misc.py`) la legge.

## File chiave
| file | ruolo | simboli |
|---|---|---|
| `__init__.py` | `definitions_path`; `register()` importa `commands` e `powers` | `register` |
| `commands.py` | i comandi (modulo `GROUP = "skills"`, testi `commands.skills.<comando>`; testi dei poteri in `skill:<id>.<chiave>`) | `mind`, `doorway portal summon canibalize flame aura great blast hypnotize scry psinvis adrenalize meditate shield esp` |
| `powers.py` | `@spell_handler` dei poteri che il YAML non descrive (si usano con `mind '<potere>'`) | `disintegrate`, `telekinesis`, `cell_adjustment`, `chameleon`, `psi_strength`, `psychic_crush`, `ultra_blast` |
| `balance.py` | numeri di gioco (`game_settings`) | `Balance.die_for` (dado di `psi strength`) |
| `definitions/classes/psi.yaml` | la classe (indice 10) e, come il Necromante, `races`, `race_choices` e `skills` (livello delle abilita' di serie `swim`, `sign`, `language_lore`) | |
| `definitions/skills/` | 33 skill solo psioniche (`levels: {psi: N}`), con i testi per lingua e, per i poteri con numeri, il blocco `params:` (mana, `fail_mana`, `wait`, `fail_wait`, durate, margini) letto con `skill_param` | |
| `definitions/commands/psionic.yaml` | posizione, attesa, alias italiani (`lang_aliases`) e `category: 10` (poteri mentali) | |
| `definitions/tables/` | `psionic.yaml` (dado di Forza per classe), `flags.yaml` (`ANTI_PSIONIST`, alias `ANTI_PSI`), `equipment.yaml` (`anti_classes`), `objective_combos.yaml` (`+combos` con `psi`) | |
| `definitions/locales/<lingua>/` | `psionic.yaml` (nome e descrizione della classe), `commands/skills/psionic.yaml` (aiuto dei comandi) | |

## Flussi e invarianti
- Il campo `category` dei comandi YAML (`command/definitions.py`) mette i comandi nella categoria 10 dell'elenco `comandi` senza che `command/catalog.py` nomini i comandi dell'estensione.
- Nessun file di razza o di skill di serie nomina `psi`: lo fanno le fette della classe (`character/classes/overlay.py`). Le scelte di classe con `psi` stanno in coda a quelle di serie.
- I comandi non hanno numeri: `_need`, `_spend`, `_wait` e `_failed` leggono `mana`, `fail_mana`, `wait`, `fail_wait` dai `params:` della skill (`KeyError` col nome se manca); in `blast` restano in codice la potenza per livello e la tabella dei danni; il tetto di apprendimento e' `learn_cap`.
- `psi_strength`: il dado e' il piu' grande fra quelli delle classi di chi lancia (`tables/psionic.yaml`, default 4); i mob 1d6.
- `ANTI_PSIONIST`, la classe in `anti_classes` e le combinazioni di SPERIMENTATORE arrivano per sovrapposizione degli strati dei cataloghi.
- Il numero 10 di `hasmonoclass` (MUDProg) vale solo con l'estensione accesa.

## Test
`tests/test_psionic.py` (razze, abilita', dado, cataloghi con e senza l'estensione), `test_psi.py` (poteri), `test_psi_skills.py` (comandi); le fotografie `class_rules`/`skill_actions` accendono l'estensione.
