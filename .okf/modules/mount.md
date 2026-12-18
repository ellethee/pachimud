---
type: Module
title: Cavalcature personali (codice)
description: "Schema dello stalliere e stato delle cavalcature personali del personaggio (acquisto, richiamo, box, morte, affitto); in src/pachimud/mount/"
tags: [mount, mob, character]
status: stable
generated:
  by: claude-code/sonnet-5.5
  at: "2026-12-15T12:00:00Z"
sources:
  - id: src
    resource: /src/pachimud/mount/personal.py
---
# Cavalcature personali (struttura del codice)

Funzionalita', regole di gioco e numeri: vedi `/features/mounts.md` e `docs/cavalcature.md`. Qui solo dove sta il codice.[^src]

## File chiave
| file | ruolo | simboli |
|---|---|---|
| `mount/schema.py` | campo `stable:` del mob stalliere | `StableProto` (`mounts`, `min_ride=86`, `quest`, `name_cost`, `color_cost`, `gear`, `insurance_percent=20`, `rune_hp/rune_mv=20`, `max_runes=5`), `StableMount` (`mob`, `price`, `rent`), `HarnessItem` (`slot` saddle/barding/bags; `hp`, `mv`, `armor`, `ride`, `carry`), `balance.mounts.max_owned` (8) |
| `mount/personal.py` | logica di stato | `state`, `owned`, `active_record`, `refusal`, `find_mount`, `buy`, `stable_of`, `apply_bonuses`, `food_mods`, `feed`, `summon`, `rent`, `park`, `sacrifice`, `on_death`, `on_second`, `on_hour`, `display_name`; costanti `COLORS`, `RESTORE_SECONDS=1800`, `balance.mounts.flee_percent` (25), `FOOD="MOUNT_FOOD"`, `balance.mounts.permanent_ticks`, prefisso locale `P="mounts"` |
| `command/mounts.py` | comando `steed` (alias YAML) e sottocomandi `_list/_call/_dismiss/_name/_equipment/_insurance/_rent/_feed/_color/_stats/_sacrifice/_approve/_reject`; `tie` | |
| `command/mounts.py::stable_sales` | intercettatore di `list`/`buy` quando in stanza c'e' un mob libero con `stable:` | |

## Flussi e invarianti
- **Stato**: `Character.personal_mounts` (colonna JSON, `character/models.py`) = `{"owned": [record], "active": indice|None}`; record `{mob, name, color, dead, hp, mv, parked, food, gear, insured, ...}`. `state()` crea le chiavi al primo uso. La cavalcatura in gioco e' `Character.active_mount` (solo memoria): un `Mob` seguace con `mount_owner` (nome del padrone). Una cavalcatura **in affitto** e' lo stesso `Mob` ma senza record (`Mob.rent_price > 0`).
- Il mob del prototipo ha il flag `PERSONAL_MOUNT` (flag mob); i bonus dei finimenti vivono in `Mob.ride_bonus`, `Mob.carry_bonus`, `Mob.tied_by` (`tie`).
- **`park(ch)`**: salva hp/mv/cibo/ora nel record, fa scendere il cavaliere (`character.riding.fall_off`), azzera `active_mount`/`active` PRIMA di `mob.extract.extract_mob` (altrimenti `detach` rientrerebbe), poi toglie il mob. Dopo `RESTORE_SECONDS` dal congedo la cavalcatura torna al massimo.
- **Morte**: `character/creature.py` importa `on_death` e `park`; `on_death`: se assicurata (`record["insured"]`) torna alla stalla con finimenti e l'assicurazione si consuma, altrimenti il record diventa `dead` senza finimenti ne' cibo (da riacquistare).
- **Eventi**: `personal.py` si iscrive a `second` (`on_second`: sotto il 25% PF in combattimento fugge) e `hour` (`on_hour`: paga `rent_price` o torna alla stalla) via `weather.events.subscribe` (quindi vive al solo import del modulo).
- `_owner(mob)` trova il padrone tra connessi e link dead (`_players`).
- Rune: `extras/runes/commands.py` usa `personal` (estensione opzionale `runes`, `rune_hp/rune_mv/max_runes` dello stalliere).

## Punti di estensione
`stable:` nel YAML del mob stalliere (prezzi, finimenti, quest richiesta); estensione `runes`.

## Persistenza
`characters.personal_mounts` (JSON). Nessuna tabella propria.

## Test
`tests/test_mounts.py`, `tests/test_mounts_db.py`.

## Collegamenti
`/features/mounts.md`, `/modules/mob.md`, `/modules/character.md`, `/modules/weather.md` (eventi), `/modules/spec.md`; `docs/cavalcature.md`.

[^src]: mount/schema.py, mount/personal.py; command/mounts.py, character/models.py (intestazioni)
