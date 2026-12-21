# Update Log

## 2026-12-21
* **Update**: GMCP words of `Clan.War`/`Clan.Joust` (`gmcp_states`, `gmcp_stages`), transport boarding words (`words.transport.<kind>`) and the NPC dialogue system prompt and language name (`dialogue.*` catalog keys; `Dialogue` takes an `i18n` getter) moved out of Python; `CORPSE_PREFIX` and the pre-0.1.4 corpse fallbacks removed (modules/npc.md, transport.md, extra-clanwar.md).
* **Update**: leftover numbers of `command/` moved out: `balance.skills.teacher_margin`, `limits.mount_name_max`, `presentation.reception.rare` (checked by `validate`), `max_condition` for `quaff`/`restore`, and the `params:` of `steal`, `ration`, `disguise`, `first_aid` (modules/config.md, command-world.md).
* **Update**: per-spell numbers of `skill/builtin_handlers.py`, `drain.py`, `followers.py`, `conjuring.py`, `object_spells.py`, `advanced_spells.py` moved to the `params:` of each spell YAML, read with the new `LoaderSkill.param` (modules/skill.md).
* **Update**: mob `breath_cost` is optional (default `balance.combat.breath_cost`), object rarity thresholds are `balance.objects.rare_rent`/`legendary_rent`, the default board `min_remove_level` is `balance.levels.low_immortal`; `server/` numbers reviewed and kept (protocol, colour tables, named operational limits) (modules/fight.md, object.md).
* **Update**: the numbers of the psionic powers (mana, failure mana, waits, durations, margins) moved from `extras/psionic/commands.py` and `powers.py` to the `params:` block of each skill YAML, read with `skill_param`; `blast` keeps its potency/damage formula in code; the SIGNORE DELLA GUERRA thresholds are in `tables/clanwar.yaml` and `black_feast` uses `balance.character.max_condition` (modules/extra-psionic.md, extra-clanwar.md).
* **Update**: `consider` weights and detail percentages, the title input limit, `prompt` immortal-only presets and the safe-box objective level moved from `command/players.py`, `consider.py`, `bank.py` to `balance` and `tables/presentation.yaml`; `who` rank uses `character/category.py` (modules/config.md).
* **Update**: `look` height/build ladders (`presentation.build`), satiety/drunkenness thresholds, vial capacity, `run` limits, `junk` newbie exp and `pray` bonus moved from `command/equipment.py`, `explore.py`, `misc.py` to `balance` and `tables/presentation.yaml` (modules/config.md).
* **Update**: the numbers of the class skills in `command/class_skills.py` (bellow, doorbash, quivering palm, heroic rescue, blessing, lay on hands) moved to the `params:` block of each skill YAML, read with `skill_param`; the 350 threshold uses `balance.alignment.good` (modules/command-combat.md).
* **Update**: in `command/` the learning cap of `learn_from_mistake` and the inline `< 95`/`< 90` thresholds come from `learn_cap(ch)` (`balance.combat.learn_caps`), not from numbers written in each skill (modules/fight.md).
* **Update**: `character/` reads start gold/experience/maximums, the level-loss divisor, initial hunger/thirst, `ANTI_*` and ego alignment thresholds and the adept/max-mortal levels from `balance` (modules/config.md, character.md).
* **Update**: `skill/` reads the charm duration (`balance.skills.follow_*`, one `charm_duration` in `skill/followers.py`), the study steps (`skills.study_levels`), alignment and rank thresholds from `balance`; `learn_from_mistake` takes an optional `cap` (modules/config.md, skill.md).
* **Update**: the numeric rules of `fight/` (position hit-point thresholds, `learn_from_mistake` caps, group exp bonus/window/level gap, berserk, exp penalty level, fixed breath minimum/cost, corpse ticks) and the adept level 41 (eight places) moved to `balance.combat`/`balance.objects`/`balance.levels.adept` and `tables/progression.yaml` (modules/config.md, character.md).
* **Update**: the fixed combat maps (`ELEMENTS`/`ATTACK_ELEMENTS` of `fight/immunity.py`, breath protections and object damage, `PEACEFUL_DAMAGE`, trap damage kinds, `_NO_EGO_TYPES`) moved to `balance.combat` and `balance.character.no_ego_types`; `validate` checks the names (modules/config.md).
* **Update**: command sub-command words/synonyms moved from Python tuples to `locales/<lang>/words.yaml` (`words.<area>.<id>`), resolved by `Translator.words`/`pick` across all loaded languages (modules/i18n.md).
* **Update**: the level scale moved from constants in `character/saving.py` to `balance.levels` (`tables/balance.yaml`); `pachimud.api.IMPLEMENTOR` is gone and the clan/runes admin commands set `min_level: 59` in their `commands/*.yaml`; account/character name lengths are in `balance.limits`; `_NO_TELEPORT` and `WARNING` are defined once (modules/character.md, modules/config.md, modules/extra-clan.md, modules/extra-runes.md).

## 2026-12-18
* **Update**: the Italian GMCP profile (alignment/AC/bonus/condition/hour ladders, wear, language/slot/object-type/resistance names, buff letters, yes/no words) moved from constants in `server/gmcp/italian.py` into `tables/gmcp.yaml` (`config/gmcp.py`); protocol field names and ids stay in code (modules/config.md, server-gmcp.md).
* **Update**: races accept `disabled: true` like classes; the series names left in code (`human` fallback race, `mage`/`human`/3001 of the generators) moved to `balance.character.fallback_race` and `balance.scaffold` (modules/character-classes-races.md).
* **Update**: presentation thresholds (`consider`, `practice`, `look` health, prompt, command categories, report bands) moved from Python tuples into `tables/presentation.yaml` (`config/presentation.py`); text/number limits (login tries, notes, `help`, pages, trigger and NPC-dialogue limits) into `balance.limits`; `livectl` timeouts/rate/token length into `pachimud.yaml` (modules/config.md, command-core.md).
* **Update**: game tables moved from Python to `tables/balance.yaml` (body by size, `who` categories, regeneration by position, alignment steps, rent returns, mount colors, object blow thresholds, shop refused commands, stab weapon types, shutdown countdown, gibberish words); the language list is empty in the core and carried by `pachimud.packs.classic` (modules/config.md, character.md).
* **Update**: the moon (cycle, hours, phases), the pressure limits/thresholds and the start-up night hours moved into `tables/calendar.yaml` (`moon`, `pressure`, `night`) (modules/weather.md).
* **Update**: `start_room` has no default value in the config (required); the astral plane entrance moved from a constant to `balance.zone.astral_entrance` (empty in the core, checked by `validate`) (modules/config.md, skill-spells.md).
* **Update**: the calendar (hours/days/months/week, seasons, daylight by month, warm and low-pressure months, month messages) moved from Python constants to `tables/calendar.yaml` (`weather/calendar.py`); `validate` looks for the `weather.months/month/weekdays` texts (modules/weather.md, definitions.md).
* **Update**: 51 game numbers (bank, mail, rent, movement, combat, mobs, mounts, objects...) moved from Python constants into groups of `tables/balance.yaml` read through `balance.<group>.<field>`; the alignment thresholds (`good`/`evil`) had four copies; `PURE_CLASSES` became the class ability `pure` (modules/config.md, character.md and others).
* **Update**: the level scale (`CREATOR`, `SAINT`, `DEMIGOD`, `IMPLEMENTOR`, `MAX_IMMORT`) is defined once in character/saving.py; `MAX_OBJ_AFFECT` once in object/schema/loader_object.py (modules/character.md).
* **Update**: socials (and their Italian verbs) moved into `pachimud.packs.classic`; the core keeps a minimal seed, class `warrior` + race `human`, so it starts alone (modules/packs-classic.md, definitions.md, social.md).
* **Update**: classes, 16 playable races, `polymorph` table and the `summons`/`survival` zones moved from the core into `pachimud.packs.classic` (modules/packs-classic.md, modules/definitions.md).
* **Update**: new concept modules/packs-classic.md: the 234 stock skills and what names them (skill commands, race `class_skills`, `skill_apply`, `blessing_steps`) moved out of the core into the content pack `pachimud.packs.classic`.
* **Update**: docs/howto/ has four more pages (mob, oggetto, abilita, comando), built on `pachimud new` and checked with `validate --strict`.
* **Update**: new concept modules/extra-psionic.md (class Psionico and mental powers moved to an extension); balance.yaml (core numbers) and command `category` field.

## 2026-12-15
* **Update**: objectives: rewards, targets and counters for every objective; new systems (extensions casino, gather, expedition, dragonlore; reforging in invasion; rejuvenate spell; objective combos; haste tracking). New concepts modules/extra-{casino,gather,expedition,dragonlore}.md.
* **Update**: modules/ aligned after fixes: removed dead code (BaseSkill, LoadableDefinition, CharacterClass, ZoneCommandType), maze handler is `service.update`, tbaMUD/etemud docstrings rewritten.
* **Creation**: modules/ (49 concepts, one per package or group of `src/pachimud/` packages: command, character, server, config, database, skill, fight, spec, content, migrations, tests, zone/object/mob, quest, trigger, extras). Written from code by parallel agents; doc/code anomalies found are not fixed here.
* **Update**: PROXY protocol v1/v2 (protocols.proxy_protocol_from) and docs/scelte-di-progetto.md (design choices closed).
* **Update**: new concept features/gmcp-italian.md (Char.Stats, Room.Chars/Objs, Shop.Objs, Char.Look, MP.Event, Config.Layout, Clan.War/Joust, Char.Eq wear details).

## 2026-12-14
* **Update**: new concept features/triggers.md (persistent player vars, mpcall/programs, mpdelay, new MP commands and conditions).
* **Update**: new concept features/clanwar.md (clan wars, extension_settings, clan_war table).
* **Update**: new concept features/joust.md (clan jousts, death_save hook).
* **Update**: new concept features/favor.md (deities, divine favour, altar commands, trigger conditions).
* **Update**: new concept features/mazes.md (runtime mazes, mpgenerate/mpdestroy/mpclean).
* **Update**: new concept features/room-editor.md (in-game room editor, wildlink).
* **Update**: new concept features/invasions.md (siege, smith repairs, Smith's Eye).
* **Update**: mercenaries: rotating agency with generated mercenaries and the `mercenari` command.
* **Creation**: first bundle (architecture, contents, mounts, quests, mercenaries, checks).
