---
type: Module
title: Magie con handler Python
description: "Handler Python delle magie che i dati YAML non descrivono: elenco per modulo in src/pachimud/skill/"
tags: [skill, spells, handlers]
status: stable
generated:
  by: claude-code/sonnet-5.5
  at: "2026-12-15T12:00:00Z"
sources:
  - id: src
    resource: /src/pachimud/skill/
---
# Magie con handler Python

**Scopo.** Ogni modulo qui sotto registra `@spell_handler("nome")` (firma `(skill, caster, target, level)`) o `@object_handler("nome")` (firma `(skill, caster, oggetto|parola, level)`); il YAML della magia li usa con `handler:` / `object_handler:`.
Importati tutti insieme da `handlers.load_builtin_handlers()` (la prima volta che si risolve un handler). Meccanica generale: [/modules/skill.md](/modules/skill.md). I testi stanno nei `messages` dei YAML.

| modulo | handler (nome registrato) |
|---|---|
| `builtin_handlers.py` | `harm`, `pword_kill`, `call_lightning`, `earthquake`, `dispel` (parametri in `dispel:` nel YAML), `feeblemind`, `slow_poison`, `fear`, `scare`, `pword_blind`, `fly_group`, `remove_curse`, `dispel_magic` (toglie gli effetti delle magie con `dispellable:`), `anti_magic_shell`, `protection_from_evil_group`, `growth` (parametri in `growth:`; il `look` ricava l'aura dalle skill con `growth:`) |
| `advanced_spells.py` | `appraise` (creature in `appraise:` nel YAML), `entangle`, `web`, `gust_of_wind`, `sunray`, `light_dart`, `green_slime`, `faerie_fog`, `heroes_feast`, `control_weather`, `ventriloquate` |
| `utility_spells.py` | `chain_lightning`, `know_alignment`, `detect_poison`, `turn_undead`, `calm`; oggetto: `enchant_armor` |
| `object_spells.py` | `create_food`, `goodberry`, `light`, `continual_light`; oggetto: `create_water`, `enchant_weapon`, `identify`, `locate_object` (`OBJ_WORLD`), `dispel_magic_object` |
| `conjuring.py` | `conjure_elemental` (pietre come componenti; vnum di mob e pietre in `conjures:` nel YAML della magia), `golem`; oggetto: `animate_dead`; helper `no_summon` |
| `travel.py` | `teleport`, `word_of_recall`, `summon`, `portal`, `succor`, `astral_walk` (la stanza e' `balance.zone.astral_entrance`, vuota = nessun piano astrale); `make_portal`, `make_recall_scroll`, `_find_world` (usata da `casting._target` per `CHAR_WORLD`) |
| (estensione `psionic`, `extras/psionic/powers.py`) | (usati con `mind '<potere>'`) `disintegrate`, `telekinesis`, `cell_adjustment`, `chameleon`, `psi_strength`, `psychic_crush`, `ultra_blast` |
| `drain.py` | `energy_drain` (toglie un livello a un giocatore; a un mob livello di PF/esperienza che va a chi lancia; immunita' = flag `NEGATIVE`) |
| `polymorph.py` | `polymorph_self`; `form_proto`, `form_name`, `load_forms` (forme in `definitions/tables/polymorph.yaml`) |

## Trappole e invarianti
- L'handler gira DOPO gli `effects:` dichiarativi e solo se la magia non e' stata fermata da `_blocks_effect`.
- Magie senza bersaglio (`IGNORE`): leggere `CAST_WORD`/`CAST_REST` (ContextVar impostate da `casting.cast`, vuote fuori da `cast`), es. `conjure elemental fire`, `telekinesis ... north`.
- `polymorph_self`: il personaggio NON cambia corpo; l'effetto `POLY_SELF` salva `poly_vnum` + scarti in `affect_mods` e `fight/combat.py` (`form_proto`, `attacks_per_round`) usa gli attacchi del mob; anche `fight/breath.breath_list` legge la forma.
- `summon` di mob (effetto dati `summon`, `summoning.py`): se il vnum non esiste nelle zone l'evocazione fallisce; `validate` controlla (`summon-vnum-missing`, con un ciclo suo sugli effetti); `referenced_mob_vnums` serve a chi mantiene `zones/summons` (e ai test), `validate` non la usa.
- Messaggio mancante per un handler: `validate` -> `handler-message-missing`.
- Un handler sconosciuto da solo logga un avviso e non fa nulla (`resolve_handler`).

## Test
`tests/test_skill_handlers.py`, `test_advanced_spells.py`, `test_utility_spells.py`, `test_object_spells.py`, `test_conjuring.py`, `test_travel_summoning.py`, `test_psi.py`, `test_breath_drain_poly.py`.

## Collegamenti
[/modules/skill.md](/modules/skill.md), [/modules/fight.md](/modules/fight.md), [/features/mounts.md](/features/mounts.md) (cavalcature), `docs/trasporti.md`, `docs/estendere.md`.

[^src]: letti i decoratori e le docstring di `skill/{builtin_handlers,advanced_spells,utility_spells,object_spells,conjuring,travel,drain,polymorph,summoning,followers}.py`.
