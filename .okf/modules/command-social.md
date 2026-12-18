---
type: Module
title: "Comandi: sociale, informazioni e sessione"
description: "Comandi di canali, posta, bacheche, social, giocatori, stati, sessione, quest, obiettivi, locanda e varie; src/pachimud/command."
tags: [command, social, channels, mail, info]
status: stable
generated:
  by: claude-code/sonnet-5.5
  at: "2026-12-15T12:00:00Z"
sources:
  - id: src
    resource: /src/pachimud/command/
---
# Comandi: sociale, informazioni, sessione

**Scopo**: comunicazione, informazioni sul personaggio e sul gioco, gestione della sessione, progressione [^src]. Meccanismo comune in [command-core](/modules/command-core.md).

## File chiave

| file (GROUP) | ruolo | simboli |
|---|---|---|
| `channels.py` (channels) | canali | `shout` (costa `balance.channels.shout_cost`=10), `gossip` (zona), `auction`, `commune` (immortali), `whisper`, `ask`, `noshout`, `sending`; `refuse_listener` (dorme, `notell`, link dead, sordo). Interruttori `nogossip`/`noauction`/... sono `type: toggle` in `commands/channels.yaml` |
| `socials.py` (socials) | dire e rispondere | `tell`, `reply`, `say` (nella lingua parlata: storpia se la si conosce poco), `emote`, `speak`, `echo`, `room_message`, `find_tell_target`, `npc_answer` (dialoghi `npc.dialogue`) |
| `mail.py` (mail, async) | posta | `mail`, `check`, `receive`; serve mob `postmaster: true`; `balance.mail.stamp_price`=150, `balance.mail.min_level`=2, `balance.mail.max_size`=4000; store in `pachimud.messages.mail` |
| `boards.py` (boards) | bacheche | `write` (async), interceptor `board_commands` (davanti a una bacheca `look`/`read`/`remove` sono suoi); `MAX_NOTE_LENGTH`=1024; store `messages.boards.store` |
| `players.py` (players) | giocatori | `who`, `whozone`, `where`, `title`, `save` (async), `whois` (async), `alias` + `expand_alias` (alias `0`-`9`), `prompt`, `is_legend` |
| `stats.py` (stats) | schede | `attribute`, `score`, `status`, `stat` (livelli alti), `stat_lines`, `age_months` |
| `general.py` (general) | comandi semplici | `stop`, `land`, `light`, `compare`, `colors`, `channels`, `followers`, `experience`; `move_to_tail` + `NAMES` |
| `misc.py` (misc) | varie | `commands` (13 categorie via `catalog`), `world`, `levels`, `report`, `bug/idea/typo`, `qui`, `leave`, `junk`, `split`, `gtell`, `gwho`, `stopfight`, `highfive`, `insult`, `pray`, `telepathy`, `run`, `set`, `guard`, `vis` |
| `poses.py` (misc) | `pose` | `load_poses` da `definitions/tables/poses.yaml` + `poses.<lingua>.yaml` (fallback inglese) |
| `session.py` (session) | sessione | `quit`, `afk` (qualunque comando toglie l'afk, in `server/player.py`) |
| `language.py` (settings) | lingua messaggi | `language` (async; alias `lingua` in `settings.yaml`) |
| `leveling.py` (leveling) | `gain` | sale di livello dal maestro di gilda (`character/leveling.guildmaster_in_room`) |
| `quests.py` (quest) | quest e missioni | `quest`, `mission`, `legends` (async); logica `quest/state.py`, `quest/missions.py` |
| `objectives.py` (objectives) | obiettivi di profilo | `objectives` (con nome confronta con un altro giocatore); logica `objectives/` |
| `reception.py` (reception) | vedi [command-world](/modules/command-world.md) | `offer rent forcerent` |
| `weather.py`, `shapes.py` | `time`/`weather`, `return`/`breath` | vedi [command-world](/modules/command-world.md), [command-combat](/modules/command-combat.md) |

## Flussi e invarianti

- Tutti i testi vanno nei cataloghi `commands.<gruppo>.<nome>.*` (it + en); `socials.room_message` traduce per ogni destinatario. I nomi italiani sono alias in `commands/aliases.it.yaml`.
- `tell`/`whisper`/`ask` passano da `refuse_listener`; `gossip` e' di zona, `shout` e' globale; `noshout <giocatore>` e' un potere degli dei.
- I comandi **async** (mail, write, save, whois, language, legends, forcerent) fanno I/O DB: il dispatcher li attende (`inspect.isawaitable`).
- `alias 0-9`: `expand_alias(line)` e' chiamata dal ciclo di `server/player.py` prima del parse; `!` ripete l'ultimo comando.
- `general.py`: i comandi stanno in coda al registro (`move_to_tail`) cosi' i nomi italiani/abbreviazioni non rubano `li` -> `list`.
- `quit` esce senza link dead; `qui` e' solo un avviso ("scrivi quit per intero").
- `pose` usa le colonne mago/chierico/ladro/guerriero delle classi con `poses:`.
- `help` e `commands` sono nel [nucleo](/modules/command-core.md).

## Punti di estensione
Canali e toggle in `commands/channels.yaml`; pose in `tables/poses*.yaml`; postmaster/receptionist come flag di mob; quest/objectives in YAML dei loro pacchetti ([quests](/features/quests.md)); messaggi in `locales/<lingua>/`.

## Persistenza
Posta e bacheche in `pachimud.messages` (`mail`, `boards.store`); alias, prompt, titolo, `afk`, preferenze sul personaggio (`character/models.py`); lingua sul `Player`.

## Test
`test_socials.py`, `test_boards_mail.py`, `test_general_commands.py`, `test_commands_misc.py`, `test_misc_commands.py`, `test_stats.py`, `test_quest_commands.py`, `test_rent.py`, `test_peaceful_commands.py`, `test_help_topics.py`, `test_extended_texts.py`.

## Collegamenti
[command-core](/modules/command-core.md), [server](/modules/server.md), [character](/modules/character.md), [quests](/features/quests.md), [favor](/features/favor.md), [gmcp-italian](/features/gmcp-italian.md).

[^src]: channels.py, socials.py, mail.py, boards.py, players.py, stats.py, general.py, misc.py, poses.py, session.py, language.py, leveling.py, quests.py, objectives.py, reception.py, definitions/commands/channels.yaml, server/player.py.
