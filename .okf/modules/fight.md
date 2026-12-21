---
type: Module
title: "Combattimento: colpi, danno, round, soffi, tiro a distanza"
description: "Motore di combattimento (hit, damage, round, fuga, odio, resistenze, soffi dei mob, proiettili); src/pachimud/fight/"
tags: [fight, combat, breath, ranged]
status: stable
generated:
  by: claude-code/sonnet-5.5
  at: "2026-12-15T12:00:00Z"
sources:
  - id: src
    resource: /src/pachimud/fight/
---
# Combattimento

**Scopo.** `fight/` e' il nucleo delle regole di scontro: tiro per colpire, danno con resistenze, round, XP e morte, fuga, odio dei mob, soffi, armi da lancio. Le magie e le abilita'
chiamano `combat.damage`; il `Ticker` (`server/tick.py`) guida i round con `perform_violence_async` e `mobile_activity_async`.

## File chiave

| file | ruolo | simboli |
|---|---|---|
| `fight/combat.py` | nucleo | `hit`, `damage`, `attack_round`, `attacks_per_round`, `dual_wield`, `flee`, `set_fighting`, `stop_fighting`, `stop_all_fighting_with`, `set_wait`, `violence_pulses`, `learn_from_mistake`, `learn_cap`, `check_peaceful`, `can_fight`, `update_pos`, `thac0`, `armor_class`, `hit_or_miss`, `weapon_damage`, `dodge_reduce`, `reward`, `group_gain`, `exp_for_kill`, `change_alignment`, `perform_violence[_async]`, `violence_steps`, `mobile_steps`, `mobile_activity[_async]`, `mob_aggressive` |
| `fight/immunity.py` | tipi di danno e resistenze | `ELEMENTS`, `ATTACK_ELEMENTS`, `attack_element`, `resist_flags`, `pre_proc_dam`, `weapon_immunity`, `weapon_check`, `to_hit_bonus`, `holds_immune` |
| `fight/messages.py` | testi di colpo (tabella `definitions/tables/attacks.yaml`) | `attack_name`, `level`, `hit_location`, `send`, `AttacksFile`, `ATTACKS`, `LOCATIONS` |
| `fight/breath.py` | soffi dei mob | `@breath_weapon`, `breath_resistance`, `breath_warning` (avviso prima del soffio), `breathe`, `use_breath_weapon`, `breath_tick`, `breath_list`, `choose_victims`, `in_group`; soffi `fire frost acid gas lightning geyser` |
| `fight/ranged.py` | lancio e tiro lungo una linea di stanze | `throw_weapon`, `throw_object`, `range_hit`, `find_linear`, `can_see_linear`, `max_range`, `charge_tick`; `balance.combat.see_range` (6), `balance.combat.max_throw` (20) |
| `fight/hatred.py` | odio dei mob (solo memoria, non salvato) | `add_hated`, `rem_hated`, `hates`, `forget`, `find_a_hatee`, `hatred_tick` |
| `fight/nodeath.py` | stanza `NO_DEATH` + hook `death_save` | `saved_by_room` |
| `fight/corpse.py` | cadavere contenitore con l'equipaggiamento | `make_corpse` |
| `fight/responsible.py` | chi risponde di un'uccisione | `responsible` (giocatore o padrone del seguace charmato), `vanish` (mob esce senza cadavere) |

## Flussi
- **Round** (`Ticker`, ogni `pulse_violence`): `violence_steps` per ogni creatura che combatte: stanza `PEACEFUL` -> `stop_fighting`; morto/altra stanza/non sveglio/non `can_fight` -> stop; trigger mob `hitprcnt`/`fight` e `engine.fight_objects`; poi `attack_round`. Cede il loop ogni `VIOLENCE_SLICE`=0.02 s; ogni creatura e' in `try/except` (una rotta non ferma le altre).
- `attack_round`: mob = `attacks` (frazione tirata a percentuale); giocatore = attacchi di classe (`classes_of(ch)[..].attacks`, il massimo fra le classi; haste x2, slow /2, a cavallo `_mounted_factor`) piu' `dual_wield`. `polymorph self` usa gli attacchi della forma.
- `hit`: `PEACEFUL`, `can_fight` (`fight.no_pk`), controlli di sella, arma (se non `WEAPON` mani nude), `hit_or_miss`, `weapon_check`, `dodge_reduce` (non per `backstab`, `multiplier>1`), trigger oggetto `fightwashit`, poi `damage` e `_weapon_spell`.
- `damage(ch, victim, dam, skill=None, attack, element, ranged)`: `_can_be_hurt` (stanza `PEACEFUL` blocca salvo `PEACEFUL_DAMAGE={poison, heat_stuff}`; immortal mob), immortali danno 0, `_begin_damage` (disarciona, `add_hated`, libera seguace, toglie invisibilita'/sneak, `set_fighting` reciproco se non `ranged`), bonus `BERSERK` (solo colpi d'arma), `pre_proc_dam` (vulnerabile x2, resistente /2, immune -1 -> 0), `_blocked_by_protection`, `SANCTUARY` /2, messaggi, PF, `record_damage` (GMCP), `FIRESHIELD`, `update_pos`, morte (`_kill_victim`) o `_after_hit` (wimpy -> `flee`).
- **Morte**: `_kill_victim` -> `saved_by_room` (hook `pachimud.hooks.death_saved` delle estensioni, es. giostre/sfide; `NO_DEATH`: PF a meta' e fuga) -> se mob `_on_mob_killed` (`reward`, `quest.state.on_kill`, `quest.missions.on_kill`, evento `weather.events.emit("kill", ...)` per taglie/invasioni, obiettivo `adept_kills` per mob di livello >= 41 non charmati/addormentati/paralizzati) -> `victim.die(killer=ch)`.
- `flee`: fino a 3 tentativi di uscita a caso (non verso stanze `DEATH`, porte chiuse escluse); `BERSERK` non puo' fuggire; XP persi dai guerrieri salvo `retreat`.
- **Soffi**: `breath_tick` (da `mobile_steps`, per mob che combatte) sceglie a caso fra `breath:` del mob (o della forma polimorfa), `breath_cost` (se manca `balance.combat.breath_cost`, 30) -> `use_breath_weapon` (mana >=0 o ferito) -> `breathe`: paura (`fear` handler) a tutti, `choose_victims`, `func(ch, victim, level)`. Fuoco/gelo rovinano l'inventario (`OBJECT_DAMAGE`); tiro salvezza `breath`; protezioni `PROT_BREATH_*` (`PROTECTIONS`).
- **Proiettili**: volano in linea retta solo per uscite libere nella stessa zona; chi spara non entra in combattimento; il mob colpito/mancato corre (`charging`, `charge_tick` chiamato da `mobile_steps`) fino a 2 stanze.
- **Odio**: `add_hated` quando un mob viene colpito; `hatred_tick` (da `mobile_steps`) lo fa attaccare chi odia se ha piu' della meta' dei PF; non muove da solo.
- Ordine in `mobile_steps`: `charge_tick` -> `breath_tick` -> `mob.behavior.alive_steps` -> `hatred_tick` -> `mob_aggressive`.

## Invarianti e trappole
- Stanza `PEACEFUL`: nessun `hit`/`damage` (anche immortali); `check_peaceful(ch, key)` dà il messaggio.
- `damage` somma il danno al giocatore di chi colpisce per `Combat.Share` (`server/gmcp/combat.py::record_damage`, solo con un client GMCP).
- Colpi a distanza: `damage(..., ranged=True)`; non usare `set_fighting` a mano.
- `set_wait` imposta `wait_until` con `time.monotonic()` in pulse (`pulse_ms`, default 250 ms); `violence_pulses` = `pulse_violence` (default 16).
- `learn_from_mistake` e le soglie in linea dei comandi usano `learn_cap(ch)`: tetto 95/86/81 (`balance.combat.learn_caps`) secondo il numero di classi.
- `fight/combat.py` importa in funzione (cicli): `skill.casting`, `skill.effects`, `trigger.engine`, `quest.*`, `mob.behavior`.
- Il danno delle magie arriva da `skill/effects._fx_damage` con `skill.element`; l'immunita' alle armi (`weapon_check`) vale solo per i colpi fisici.

## Punti di estensione
`@breath_weapon("nome")` (Registry `breath_weapon`, `known_breaths`, `unregister_breath_weapon`); `death_save` e eventi `kill` (hooks/weather.events); tabella `attacks.yaml` a strati; stato soffio mob nel YAML (`breath:`, `breath_cost`); metriche del giro in `server/tick.py`.

## Persistenza
Nessuna (PF/posizione sul personaggio; odio e `charging` solo in memoria).

## Test
`tests/test_combat.py`, `test_ranged.py`, `test_breath_drain_poly.py`, `test_hatred_tan.py`, `test_protections.py`, `test_spells_damage.py`, `test_peaceful_commands.py`, `test_mounts.py`, `test_performance_f113.py`.

## Collegamenti
[/modules/skill.md](/modules/skill.md), [/modules/skill-spells.md](/modules/skill-spells.md), [/modules/spec.md](/modules/spec.md), [/modules/server.md](/modules/server.md) (Ticker), [/modules/character.md](/modules/character.md), [/modules/mob.md](/modules/mob.md), [/modules/command-core.md](/modules/command-core.md),
[/features/joust.md](/features/joust.md), [/features/mounts.md](/features/mounts.md), [/features/triggers.md](/features/triggers.md); `docs/prestazioni.md`.

[^src]: letti `fight/{combat,breath,ranged,hatred,immunity,messages,nodeath,corpse,responsible}.py` (intestazioni, firme, `damage`, `hit`, round e tick), `server/tick.py` (grep), `mob/behavior.py` (grep).
