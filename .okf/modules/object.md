---
type: Module
title: Oggetti, trappole e danno all'equipaggiamento
description: "Prototipi YAML (unione discriminata per object_type), istanze Object, trappole, danno/marcimento degli oggetti; in src/pachimud/object/"
tags: [object, trap, equipment, schema]
status: stable
generated:
  by: claude-code/sonnet-5.5
  at: "2026-12-15T12:00:00Z"
sources:
  - id: src
    resource: /src/pachimud/object/object.py
---
# Oggetti, trappole e danno all'equipaggiamento

**Scopo**: `object/` definisce il prototipo condiviso di un oggetto (Pydantic, sola lettura), l'istanza `Object` (prototipo + override + stato), le trappole e il deterioramento di oggetti indossati/a terra.[^src]

## File chiave
| file | ruolo | simboli |
|---|---|---|
| `object/schema/loader_object.py` | schema YAML (`obj*.yaml`) | `ObjectBaseProto` (`extra="forbid"`), un modello per tipo (`WeaponProto`, `ArmorProto`, `ContainerProto`, `DrinkConProto`, `FoodProto`, `MountFoodProto`, `TrapProto`, `BoardProto`, `PortalProto`, `CorpseProto`, `GenericProto`...), `ObjectProto` (Annotated union, discriminatore `object_type`), `LoaderObjectsFile` |
| `object/schema/extra_fields.py` | campi YAML aggiunti dalle estensioni | `OBJECT_FIELDS`, `object_field(name, model)`, `unregister_object_field` |
| `object/object.py` | istanza e oggetti "creati" | `Object` (slots, `eq=False`), `proto_as(TrapProto)` (il prototipo col suo tipo, per i tipi: non controlla a runtime), `from_proto`, `to_json`/`from_json`, `make_money/scrap_pile/corpse_object/mushroom/goodberry/light_ball/portal/recall_scroll/mail_letter`, costanti `*_VNUM` (negative, da `created.VNUMS`) |
| `object/created.py` | oggetti creati dal gioco: tabella `tables/created_objects.yaml`, vnum negativi, lettura dei salvataggi fino alla 0.1.4 | `VNUMS`, `proto`, `text`, `saved_key`; testi per lingua con `common/helpers/local_text.py` (`LocalText`, `text_for`) |
| `object/manager.py` | registro | `ObjectManager` (`objects_protos`, `objects` = `WeakValueDictionary`, `get_new_instance`, `load_zone_objects`, `get_next_instance_id`) |
| `object/trap.py` | trappole | `check_get`, `check_inside`, `check_move`, `trigger`, `remove_trap`, `apply_poison`, `cure_poison`, `balance.objects.trap_sleep_ticks` (12) |
| `object/damage.py` | danni agli oggetti e marcimento | `damage_stuff`, `item_save`, `decay_scraps`, `decay_all`, `ITEM_SAVE_THROWS`, `balance.objects.scrap_ticks` (20) |
| `object/enums.py` | `ObjectType` (numeri stile ITEM_*), `ObjectWearPosition` (slot di indossamento) | |

## Flussi e invarianti
- **Prototipo vs istanza**: il prototipo non si modifica mai; `Object._get(name)` legge prima `overrides` poi il prototipo (oggetti unici: `short_description`, `weight`, `armor_class`...). `state` e' lo stato mutevole (`charges`, `hours`, `decay`, `wear`, `portal_to`, `gold`...). `trigger_vars` solo in memoria. Le proprieta' (`is_corpse`, `is_container`, `has_extra`, `can_take`...) leggono da qui.
- **Registro debole**: `ObjectManager.objects` e `Zone.objects` sono `WeakValueDictionary`: un oggetto sparisce da solo quando nessuno lo tiene. Non contare su di essi per "tutti gli oggetti": `ZoneManager._count_objects` scandisce stanze, mob e giocatori.
- **Persistenza `to_json`**: `{vnum, overrides, state, contents}` annidato. `from_json` chiede a `created.saved_key` se la voce e' un oggetto creato dal gioco (vnum negativo, o un salvataggio vecchio); un contenuto con vnum sconosciuto e' saltato, uno di primo livello solleva `ValueError`.
- **Estensioni**: `_take_extension_fields` (validatore `before`) sposta i campi registrati con `object_field` in `proto.ext[nome]`; un'estensione spenta lascia il campo come chiave sconosciuta (`validate: unknown-key`).
- **Campi dichiarati ma inerti**: `durability`, `material` (commenti nello schema: "dichiarato, senza effetti"); `rarity` e' derivata da `rent` (`balance.objects.rare_rent` 5000, `legendary_rent` 20000). `scripts` (non `triggers`, che nelle trappole sono le direzioni) sono i trigger d'oggetto (`get`, `drop`, `wear`, `give`).
- **Trappole** (`TrapProto`: `triggers`, `damage`, `level`, `charges`): `check_get` (da `command/actions_objects.py`, scatta se `OBJECT` nei triggers o con `any_trigger` per `get all`), `check_inside` (contenitori), `check_move` (da `command/movement.py`: trappola `MOVE` + direzione; chi cavalca subisce la cavalcatura, il passo e' annullato). `trigger` toglie una carica (`state["charges"]`); con `ROOM` colpisce tutti i presenti. `no_hassle` salta tutto. Effetti: danni fisici/elementali `3*level` (`_damage` passa da `fight.immunity.pre_proc_dam`, santuario dimezza, tiro `petri` dimezza; immortali 0), `sleep`, `poison` (immunita' razziale/oggetti), `teleport` (stanza casuale del mondo escluse `PRIVATE/TUNNEL/NO_SUMMON/NO_MAGIC`).
- **Danno oggetti**: `damage_stuff` (chiamata dalle trappole) rovina tutto cio' che si porta (elementale, se `amount >= randint(1,50)`) o un solo slot a caso (colpi fisici sopra soglia `blunt`>10, `slash`>30; `pierce` mai, di proposito). `item_save` usa flag `BRITTLE/IMMUNE/RESISTANT`, affect `SAVING_SPELL/SAVE_ALL` e `ITEM_SAVE_THROWS[ObjectType-1]`. Armatura: `overrides["armor_class"]` cala, distrutta sotto 0; arma: `state["wear"]` riduce le facce del dado, distrutta a 0 (si ripara dal fabbro). Distrutto -> `make_scrap_pile` nella stanza.
- **Marcimento**: `Ticker` chiama `decay_all(zone_manager.rooms.values(), mobs+giocatori)` (vedi `server/tick.py`). `_rot` decrementa `state["decay"]`: a terra tutto cio' che ha `decay` (resti, portali, cadaveri), addosso/dentro contenitori solo i cadaveri; il contenuto si riversa nella stanza o nel contenitore.

## Punti di estensione
`object_field` (campi YAML), `ObjectProto` union (nuovo tipo = nuovo modello + `ObjectType`), flag `extra_flags` da `tables/flags.yaml`, `spec` d'oggetto, `scripts` (trigger), `tables/created_objects.yaml` per gli oggetti creati dal gioco.

## Persistenza
Nessuna tabella propria: `to_json` finisce in inventari/equipaggiamento dei personaggi (`/modules/character.md`) e in `room_objects` (`/modules/zone.md`).

## Test
`tests/test_object.py`, `test_object_protos.py`, `test_object_spells.py`, `test_traps.py` (+ `trap_helpers.py`), `test_equipment.py`, `test_save_room.py`.

## Collegamenti
`/modules/zone.md`, `/modules/mob.md`, `/modules/trigger.md`, `/modules/character.md`, `/modules/fight.md`, `/modules/shop.md`; `docs/contenuti.md`, `docs/estendere.md`.

[^src]: object/object.py, manager.py, trap.py, damage.py, enums.py, schema/loader_object.py, schema/extra_fields.py (lettura mirata); server/tick.py, command/actions_objects.py, command/movement.py (chiamanti)
