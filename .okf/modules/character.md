---
type: Module
title: "Creature e Character: il personaggio in memoria"
description: "Base Creature (PC e mob), Character giocatore, regole di tick, equipaggiamento, livelli, pensione e tabelle in src/pachimud/character/"
tags: [character, creature, rules]
status: stable
generated:
  by: claude-code/sonnet-5.5
  at: "2026-12-15T12:00:00Z"
sources:
  - id: src
    resource: /src/pachimud/character/
---
# Creature e Character

**Scopo.** `character/` contiene la base comune `Creature` (giocatori e mob), il giocatore `Character` e la logica di regole che
li riguarda (tick, tiro salvezza, livelli, equipaggiamento, pensione, luce, lingue, prompt). Persistenza: vedi
[/modules/character-persistence.md](/modules/character-persistence.md); classi e razze: [/modules/character-classes-races.md](/modules/character-classes-races.md).
Il `Mob` (`mob/mob.py`) estende `Creature`: [/modules/mob.md](/modules/mob.md).

## File chiave

| file | ruolo | simboli |
|---|---|---|
| `creature.py` | dataclass base (`Syncable`): statistiche, PF/mana/mov, posizione, `affects`, followers, cavalcatura, messaggi, morte | `Creature`, funzioni di controllo `is_mob`/`is_player`/`has_skills` (TypeGuard: dopo il controllo i tipi vedono i campi di `Mob` o di `Character`; a runtime guardano `is_mob` / `skill_percentages`, quindi reggono i sostituti dei test), `.t()`, `.tell()`, `.message()`, `.qrm()`, `.move_to_room()`, `.take_damage()`, `.die()`, `.detach()`, `.follow()`, `.is_affected()` |
| `character.py` | `Character(Creature)`: campi persistiti, tetto contatori, salvataggio | `Character`, `cap_counter`, `MAX_COUNTER`, `_PERSISTED_COLLECTIONS` |
| `enums.py` | `Sex`, `Position` (IntEnum; `DEAD`..`STANDING`, `FIGHTING`) | |
| `regen.py` | tick: effetti, fame/sete, veleno, sanguinamento, rigenerazione | `tick_character`, `tick_mob`, `tick_affects`, `bleed` (percentuali da `balance.character.regen_percent`) |
| `saving.py` | tiro salvezza e immortalita' | `saves_spell`, `apply_saving_throw`, `is_immortal`, `max_level`; la scala dei livelli sta in `balance.levels` (`tables/balance.yaml`: `max_mortal` 50, `creator` 52, `saint` 53, `demigod` 54, `implementor` 59, `max_immortal` 60; `low_immortal` = `max_mortal + 1`) |
| `leveling.py` | esperienza e livelli per classe | `gain_exp`, `gain_level`, `advance_level`, `lose_level`, `death_level_loss`, `change_class`, `exp_for` |
| `creation.py` | personaggio nuovo: punteggi, PF/mana/mov iniziali, nomi vietati | `assign_stats`, `start_hit_points`, `mana_limit`, `move_limit`, `forbidden_name`, `NamesFile` |
| `equipment.py` | `wear`/`remove`: scelta slot, restrizioni, applicazione `APPLY_*` | `wear`, `remove`, `restriction`, `apply_item`, `unapply_item`, `equip_bonus`, `EquipmentFile` |
| `rent.py` | pensione dell'equipaggiamento | `evaluate`, `start`, `apply_on_login`, `RentOffer` |
| `ability_tables.py` | tabelle dei punteggi (`tables/ability_scores.yaml`) | `AbilityTables`, `load_ability_tables` (in `srv.ability_tables`) |
| `progression.py` | hole di morte, rinascita, tetto PE di gruppo, furia e distanza di livello del gruppo (`tables/progression.yaml`) | `ProgressionTables`, `progression_of`, `band_value` (in `srv.progression`) |
| `preferences.py` | impostazioni `imposto` nella lista `preferences` | `FLAGS`, `is_on`, `set_on`, `flee_percent`, `flees_now` |
| `prompt.py` | prompt a maschera (`%h`...) | `expand`, `mask_for`, `PRESETS`, `DEFAULT`; token estendibili da `hooks.PROMPT_TOKENS` |
| `speech.py` | lingue `lang_<nome>` come skill | `understands`, `spoken`, `language_tag`, `starting_language` |
| `look.py`, `compose.py` | come si vede una creatura; messaggi a folla composti una volta per lingua | `room_lines`, `affect_lines`, `object_mark_ids` (i marcatori di un oggetto, usati anche dal GMCP), `Composed.text` |
| `light.py`, `soundproof.py`, `entry_rules.py`, `riding.py`, `control.py` | luce/buio, silenzio, flag di stanza all'ingresso, cavalcare, `switch` degli immortali | `is_dark`, `check_soundproof`, `apply_entry_rules`, `ride_check`, `take_control`/`release_control` |
| `body.py`, `carry.py`, `category.py`, `ego.py`, `hides.py`, `banking.py`, `liquids.py` | altezza/peso/eta', capacita' di trasporto, categoria di `who`, scontro d'ego, pelli di `tan`, costi bancari, liquidi (`tables/liquids.yaml`) | |
| `world.py` | solo tipo `World` (= `PachimudServer`) per `Creature.srv` | |

## Flussi e invarianti

- `Creature.srv` e `.player` sono `None` fuori dal gioco (test, link dead): `t()` senza player ritorna la chiave (salvo mob con trigger `act`).
  `message()` va al player o, per un mob con `triggers`, a `trigger.engine.act`. Per testi su azioni altrui usare `tell_about`/`qrm`.
- `Creature.room` e' una property su `current_room_vnum` (`VOID_ROOM` se manca `srv`); il setter registra in `room.characters_present`.
- `move_to_room`: `trig.leave` -> `room.enter` -> `apply_entry_rules` (puo' uccidere) -> `show_room` -> `engine.greet` -> `quest.state.on_enter`;
  i seguaci (solo se in piedi e con `direction`) camminano con `command.movement.move`, cavalcatura e cavaliere con `move_to_room`.
- `die()`: `saved_by_room` (stanza `NO_DEATH`) e `hooks.death_no_hole` / `emit("death")`; poi `make_corpse`. Un giocatore (o `Character` link dead) rinasce
  in `srv.start_room` con 1 PF (meta' dei massimali fino a `respawn.one_hp_above`), perde esperienza (`death_hole`) e livelli
  (`death_level_loss`), perde gli effetti non `eq:`; un mob esce da `mob_manager.mobs` e dalla stanza. Import in funzione per rompere cicli (`fight`, `hooks`, `skill`).
- Effetti: `affects` = nome -> tick residui, `affect_mods` = cosa ha cambiato (per `skill.effects.revert_affect`); le chiavi `eq:<slot>` sono degli
  oggetti indossati e sopravvivono alla morte. `is_affected(flag)` considera anche `permanent_affects` del mob, `affects` della classe e `affected_by` della razza.
- Classi: `class_levels` (multiclasse; `levels` ricade su `class_id`/`level`). `ensure_body` collega `race`, `player_class`, `class_defs` e riempie altezza/peso/PF/mana/mov mancanti.
- Gruppo: solo i campi `group_name`/`grouped`/`followers`/`following` stanno qui (`follow`, `unfollow`, `detach`); i comandi di gruppo sono in `command/`
  (`group_name`/`grouped` usati in `command/misc.py`, `command/fight.py`, `fight/combat.py`).
- Tick (`server/tick.py::Ticker.tick_characters`, ogni `pulse_tick`): prima `tick_mob` per i mob, poi `tick_character` per i giocatori e i link dead.
  `tick_character` ritorna chiavi di messaggio `tick.*` e `skill:<id>.wear_off|expiring`. Rigenerazione ~10% del massimo scalato da posizione e da
  `Room.heal_rate`/`mana_rate`; niente recupero con flag `NO_REGAIN`; veleno = `poison_ticks` + `poison_strength` (forza restituita alla fine o alla morte).
- Tiro salvezza: `saves_spell` tira d20 contro la tabella `saving_throws` della prima classe per `magic_order`; i mob partono da `max(20 - livello, 2)`
  (tabella di classe solo con `mob_saving_throws.enable` in config). Livello > `balance.levels.max_mortal` = immortale (non subisce danni, salva sempre).
- Esperienza: `gain_exp` divide per numero di classi (doppio al livello 1), non supera `exp_for(level+2) - 1` (serve la gilda: `gain_level`); `advance_level`
  calcola PF (`hp_gain` + bonus Cos / classi), pratiche (`balance.character.max_practices`=100), mana e movimento massimi.
- Pensione: `rent.start` segna `rented_at`/`rent_cost`; `apply_on_login` addebita i giorni, ripristina dopo 12h, toglie gli effetti dopo 24h, vende tutto se non si paga
  (prima oro, poi banca).
- Limiti su `Character.__setattr__`: `gold`, `bank_gold`, `experience`, `quest_points` restano in `0..MAX_COUNTER` (2**31-1, colonna INTEGER); ogni set imposta `dirty`.

## Punti di estensione
- `hooks.PROMPT_TOKENS` (`@prompt_token`), `hooks.CHARACTER_STATES` (stato per personaggio), `CHARACTER_DELETERS`, `death_rule`/`death_save`/`pvp_allowed`/`quit_blocker`.
- YAML: `tables/ability_scores.yaml`, `tables/balance.yaml` (`str_carry`, commissioni della banca), `tables/progression.yaml`, `tables/equipment.yaml`, `tables/liquids.yaml`, `tables/names.yaml` (nomi vietati), classi e razze a strati.
- Capacita' di classe (`abilities:`) al posto degli id: [/modules/character-classes-races.md](/modules/character-classes-races.md).

## Test
`tests/test_creature.py`, `test_creation.py`, `test_leveling.py`, `test_equipment.py`, `test_wear_characterization.py`, `test_rent.py`, `test_tick.py`, `test_stats.py`,
`test_look.py`, `test_settings.py`, `test_memorize.py`, `test_advanced_spells.py` (`saves_spell`), `test_traps.py`, `test_wiz_god.py` (`take_control`).

## Collegamenti
[/modules/character-persistence.md](/modules/character-persistence.md), [/modules/server.md](/modules/server.md), [/modules/fight.md](/modules/fight.md),
[/modules/skill.md](/modules/skill.md), [/modules/command-core.md](/modules/command-core.md), [/features/mounts.md](/features/mounts.md), [/features/quests.md](/features/quests.md).
Docs: `docs/estendere.md`, `docs/contenuti.md`.


[^src]: character/creature.py, character.py, models.py, ext_state.py, regen.py, saving.py, leveling.py, equipment.py, rent.py, creation.py, preferences.py, prompt.py, control.py, compose.py, enums.py, progression.py, ability_tables.py e docstring dei moduli restanti; server/tick.py, hooks.py.
