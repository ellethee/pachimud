from pachimud.character import ego
from pachimud.character.character import Character
from pachimud.character import equipment as eq
from pachimud.character.creature import Creature
from pachimud.character.preferences import is_on
from pachimud.character.look import object_marks
from pachimud.character.saving import is_immortal
from pachimud.common.helpers.target import DropGold
from pachimud.fight.combat import group_members
from pachimud.hooks import TAKE_REFUSALS
from pachimud.object.object import Object, make_money
from pachimud.object.trap import check_get, check_inside
from pachimud.zone.room.flag_helpers import room_has_flag

from .args import MultipleCarried, MultipleItem, MultiPutCarries

from .registry import COMMANDS, command
from pachimud.common.helpers.numbers import is_uint
from pachimud.trigger import engine
from pachimud.common.helpers.target import get_character_target

GROUP = "actions"
GROUP_DESCRIPTION = "Azioni"


def _take_nothing(character: Creature, target: MultipleItem) -> None:
    """Niente da prendere: i messaggi per un contenitore vuoto, senza l'oggetto o senza niente da prendere."""
    container = target.container
    if container is not None and target.all:
        character.message(character.t("commands.actions.take.player.container_empty", container=container.short_description))
    elif container is not None and target.name:
        character.message(
            character.t("commands.actions.take.player.not_contained", container=container.short_description, name=target.name)
        )
    elif container is None and target.all:
        character.message(character.t("commands.actions.take.player.nothing_to_take"))


def _take_refused(character: Creature, item: Object, container: Object | None, params: dict[str, str]) -> bool:
    """Le ragioni per cui questo oggetto non si prende (barbaro, clan, `TAKE`, regole delle estensioni, ego); avvisa e ritorna vero se lo rifiuta."""
    if eq.barbarian_refuses(character, item):  # il barbaro rifiuta gli oggetti magici
        character.qrm(to_me="commands.actions.take.player.barbarian", to_room="commands.actions.take.room.barbarian", params=params)
        return True
    key = None
    if eq.clan_refuses(character, item):  # oggetto di un altro clan
        key = "clan"
    elif not item.can_take:  # non si raccoglie
        key = "fail"
    elif (key := next(filter(None, (refuse(character, item, container) for refuse in list(TAKE_REFUSALS.values()))), None)) is not None:
        pass  # una regola di un'estensione (la materia prima del mercato: serve `market collect`)
    elif ego.refuses_gift(character, item):  # scontro di ego
        key = "ego"
    if key is not None:
        character.message(character.t(f"commands.actions.take.player.{key}", **params))
    return key is not None


def _move_taken(character: Creature, item: Object, container: Object | None, params: dict[str, str]) -> None:
    """Sposta l'oggetto preso (le monete vanno nella borsa) e dice cosa e' successo."""
    money = item.proto.object_type == "MONEY"
    (character.room.objects_present if container is None else container.contents).remove(item)
    if money:  # le monete vanno nella borsa, non in inventario
        character.gold += item.gold
    else:
        character.take(item, check=False)  # limiti gia' controllati sopra
    suffix = "" if container is None else "_from"
    character.qrm(
        to_me=f"commands.actions.take.player.done{suffix}",
        to_room=f"commands.actions.take.room.done{suffix}",
        params=params,
    )
    if not money and item.is_reforged and (item.proto.min_level or 0) >= 11 and not item.state.get("reforge_counted"):  # ASSISTENTE FABBRO: una volta per oggetto
        from pachimud import objectives

        item.state["reforge_counted"] = True
        objectives.add(character, "oggetti_riforgiati")
    if money:
        if container is not None and container.is_corpse and not container.state.get("pc"):  # NABABBO: monete proprie di un mob
            from pachimud import objectives

            objectives.add(character, "mob_corpse_gold", item.gold)
        character.message(character.t("commands.actions.take.player.money_one" if item.gold == 1 else "commands.actions.take.player.money_many", amount=item.gold))
        if container is not None and container.is_corpse and is_on(character, "autodivisione") and len(group_members(character)) > 1:
            COMMANDS["split"](character, str(item.gold))  # `imposto autodivisione`: le monete del cadavere al gruppo


def _take_item(character: Creature, item: Object, container: Object | None, any_trigger: bool, weighed: bool) -> bool:
    """Prende un oggetto; ritorna vero se tutto il comando si deve fermare (trappola, contenitore, troppa roba in mano)."""
    params = {"object": item.short_description, "player": character.name}
    if container is not None:
        params["container"] = container.short_description
    if container is None:  # trappole: `get all` fa scattare qualunque trappola carica
        if check_get(character, item, any_trigger=any_trigger):
            return True
    elif check_inside(character, container):
        return True
    if _take_refused(character, item, container, params):
        return False
    money = item.proto.object_type == "MONEY"
    if not money and character.carried_number + 1 > character.max_carry_number:  # il contenuto di un contenitore non conta
        character.message(character.t("commands.actions.take.player.too_items", **params))
        return True  # troppa roba in mano ferma tutto
    if not money and not weighed and character.carried_weight + item.weight > character.max_carry_weight:
        character.message(character.t("commands.actions.take.player.too_heavy", **params))
        return False  # un oggetto troppo pesante non ferma gli altri
    from pachimud.trigger import engine

    if not money and engine.fire_block(item, "get", character, item=item, room=character.room):  # trigger `get`: `block` lo ferma
        return False
    _move_taken(character, item, container, params)
    return False


@command("take")
def take_cmd(character: Creature, target: MultipleItem, *_: str) -> None:
    """Prende uno o piu' oggetti dalla stanza o, con un secondo argomento, da un contenitore
    (`take spada sacco`). `target` e' `(items, container, all)`: l'injection gestisce parola mancante e non trovato."""
    items, container, wants_all = target.items, target.container, target.all
    if wants_all and "NO_TAKE_ALL" in (f.upper() for f in character.room.flags):
        character.message(character.t("commands.actions.take.player.too_greedy"))
        return
    if not items:  # contenitore errato: ha gia' avvisato il resolver; il resto lo diciamo qui (messaggi)
        _take_nothing(character, target)
        return
    if container is None and len(items) > 1 and target.name.lower() != "all" and any(i.is_corpse for i in items):
        character.message(character.t("commands.actions.take.player.one_corpse"))
        return
    # un contenitore che porti gia' (e non e' `NO_WEIGHT`) pesa gia' col suo contenuto: spostarlo in inventario non cambia il peso
    carried = container is not None and any(container is o for o in character.inventory)
    weighed = container is not None and carried and not container.no_weight
    for item in items:
        if _take_item(character, item, container, target.name.lower() == "all", weighed):
            return


@command("put")
def put_cmd(character: Creature, target: MultiPutCarries, *_: str) -> None:
    """Mette un oggetto in un contenitore."""
    items, box, wants_all = target.items, target.container, target.all
    if box is None or not items:  # contenitore errato: ha gia' avvisato il resolver; `all` senza corrispondenze: qui
        if box is not None and wants_all:
            character.message(character.t("common.no_object_found", name="all"))
        return
    for item in items:
        params = {
            "object": item.short_description,
            "player": character.name,
            "container": box.short_description,
        }
        if item.no_drop:  # maledetto
            character.message(character.t("commands.actions.put.player.no_drop", **params))
            continue
        if item.has_extra("NO_CONTAINERS"):  # `NO CONTENITORI`
            character.message(character.t("commands.actions.put.player.no_container", **params))
            continue
        if item is box:  # `put all sacco` salta il sacco; `put sacco sacco` lo dice
            if not wants_all:
                character.message(character.t("commands.actions.put.player.itself", **params))
                return
            continue
        if box.weight + item.weight >= getattr(box.proto, "max_weight", 0):  # ci sta se la somma e' `<`
            character.message(character.t("commands.actions.put.player.too_full", **params))
            return
        if item not in character.inventory:
            character.message(character.t("commands.actions.put.player.not_carried", **params))
            continue

        if engine.fire_block(item, "put", character, item=item, room=character.room, item2=box, holder=character):  # trigger `put`: `$P` e' il contenitore
            continue
        box.contents.append(item)
        character.inventory.remove(item)
        character.qrm(
            to_me="commands.actions.put.player.done",
            to_room="commands.actions.put.room.done",
            params=params,
        )


def _drop_gold(character: Creature, amount: int) -> None:
    """`drop <n> monete`: posa `amount` monete d'oro come mucchio a terra."""
    if amount <= 0:
        character.message(character.t("commands.actions.drop.player.gold_zero"))
    elif character.gold < amount:
        character.message(character.t("commands.actions.drop.player.not_enough_gold"))
    elif room_has_flag(character.room, "NO_DROPPING"):  # `NOPOSO`
        character.message(character.t("commands.actions.drop.player.no_floor", object=character.t("commands.actions.drop.other.coins", amount=amount)))
    else:
        character.gold -= amount
        key = "coin" if amount == 1 else "coins"
        character.room.objects_present.append(make_money(amount, character.t(f"commands.actions.drop.other.{key}", amount=amount)))
        character.qrm(
            to_me=f"commands.actions.drop.player.{key}",
            to_room=f"commands.actions.drop.room.{key}",
        )


@command("drop")
def drop_cmd(character: Creature, target: MultipleCarried, *_: str) -> None:
    """Lascia uno o piu' oggetti nella stanza, oppure `drop <n> monete`. `drop all` da' un solo messaggio."""
    if isinstance(target, DropGold):
        _drop_gold(character, target.amount)
        return
    if not target.items:  # gia' avvisato dal resolver, o `all` con l'inventario vuoto
        if target.all:
            character.message(character.t("commands.actions.drop.player.nothing_to_drop"))
        return
    every_thing = target.name.lower() == "all"  # `all` da solo: un messaggio per tutto
    dropped = False
    for item in target.items:
        params = {"object": item.short_description, "player": character.name}
        if item not in character.inventory:
            character.message(character.t("commands.actions.drop.player.not_carried", **params))
            return
        if item.no_drop and not is_immortal(character):  # gli immortali possono posarlo
            character.message(character.t("commands.actions.drop.player.fail", **params))
            continue
        if room_has_flag(character.room, "NO_DROPPING") or item.has_extra("NO_FLOOR"):  # `NOPOSO` e `NO POSO`
            character.message(character.t("commands.actions.drop.player.no_floor", **params))
            continue

        if engine.fire_block(item, "drop", character, item=item, room=character.room):  # trigger `drop`: `block` lo ferma
            continue
        character.inventory.remove(item)
        character.room.objects_present.append(item)
        dropped = True
        if not every_thing:
            character.qrm(
                to_me="commands.actions.drop.player.done",
                to_room="commands.actions.drop.room.done",
                params=params,
            )
    if every_thing and dropped:
        character.qrm(to_me="commands.actions.drop.player.all_done", to_room="commands.actions.drop.room.all_done")


def _link_players(giver: Creature, receiver: Creature) -> None:
    """Fra due giocatori il passaggio si salva in una transazione sola (`Character.link_for_save`): un crash non lo lascia a meta'."""
    if isinstance(giver, Character) and isinstance(receiver, Character):
        giver.link_for_save(receiver)


@command("give")
def give_cmd(character: Creature, *words: str) -> None:
    """`give <oggetto> <chi>` o `give <n> coins <chi>`: passa un oggetto o delle monete a un'altra creatura nella stanza."""

    ch = character
    if len(words) < 2:
        ch.message(ch.t("commands.actions.give.player.what"))
        return
    if is_uint(words[0]):
        _give_coins(ch, int(words[0]), *words[1:])
        return
    item = next((o for o in ch.inventory if any(k.startswith(words[0].lower()) for k in o.keywords.lower().split())), None)
    if item is None:
        ch.message(ch.t("commands.actions.give.player.not_found"))
    elif (victim := get_character_target(ch, words[1])) is None:
        ch.message(ch.t("commands.actions.give.player.no_one"))
    elif item.no_drop and not is_immortal(ch):
        ch.message(ch.t("commands.actions.give.player.no_drop"))
    elif eq.barbarian_refuses(victim, item):  # il barbaro rifiuta gli oggetti magici
        if victim.is_awake:
            victim.message(victim.t("commands.actions.give.player.barbarian", object=item.short_description, giver=ch.name))
            ch.room.echo("commands.actions.give.room.barbarian", exclude=[victim], actor=victim, player=victim.name, object=item.short_description)
        else:
            ch.message(ch.t("commands.actions.give.player.asleep", victim=victim.name, object=item.short_description))
    elif ego.refuses_gift(victim, item):  # scontro di ego
        if victim.is_awake:
            victim.message(victim.t("commands.actions.give.player.ego_victim", object=item.short_description))
            ch.room.echo("commands.actions.give.room.ego", exclude=[victim], actor=victim, player=victim.name, giver=ch.name, object=item.short_description)
        else:
            ch.message(ch.t("commands.actions.give.player.asleep", victim=victim.name, object=item.short_description))
    elif victim is ch:
        ch.message(ch.t("commands.actions.give.player.ok"))
    elif not victim.can_carry_number(item):
        ch.message(ch.t("commands.actions.give.player.full_hands", victim=victim.name))
    elif not victim.can_carry_weight(item):
        ch.message(ch.t("commands.actions.give.player.too_heavy", victim=victim.name, object=item.short_description))
    else:
        ch.inventory.remove(item)
        victim.inventory.append(item)
        _link_players(ch, victim)
        ch.message(ch.t("commands.actions.give.player.done", victim=victim.name, object=item.short_description))
        victim.message(victim.t("commands.actions.give.player.received", giver=ch.name, object=item.short_description))
        ch.room.echo("commands.actions.give.room.done", exclude=[ch, victim], actor=ch, player=ch.name, victim=victim.name, object=item.short_description)
        if victim.is_mob and victim.is_awake:

            engine.fire(victim, "give", ch, item=item)  # trigger `give`

        engine.fire(item, "give", ch, item=item, room=ch.room)  # trigger `give` dell oggetto


def _give_coins(ch: Creature, amount: int, *words: str) -> None:
    """`give <n> coins <chi>`: un immortale non perde le sue monete."""

    if not words or not words[0].lower().startswith(("coin", "monet")):
        ch.message(ch.t("commands.actions.give.player.eh"))
    elif amount <= 0:
        ch.message(ch.t("commands.actions.give.player.bad_amount"))
    elif ch.gold < amount and not is_immortal(ch):
        ch.message(ch.t("commands.actions.give.player.no_gold"))
    elif len(words) < 2:
        ch.message(ch.t("commands.actions.give.player.coins_who"))
    elif (victim := get_character_target(ch, words[1])) is None:
        ch.message(ch.t("commands.actions.give.player.no_one"))
    else:
        if not is_immortal(ch):
            ch.gold -= amount
        victim.gold += amount
        _link_players(ch, victim)
        ch.message(ch.t("commands.actions.give.player.coins_done", victim=victim.name, amount=amount))
        victim.message(victim.t("commands.actions.give.player.coins_received", giver=ch.name, amount=amount))
        ch.room.echo("commands.actions.give.room.coins", exclude=[ch, victim], actor=ch, player=ch.name, victim=victim.name)
        if victim.is_mob and victim is not ch and victim.is_awake:

            engine.fire(victim, "bribe", ch, str(amount))  # trigger `bribe`: `$t` e' l'importo


@command("inventory")
def inventory_cmd(chr: Creature, *_: str) -> None:
    """Mostra l'inventario del personaggio."""
    if not chr.inventory:
        chr.message(chr.t("commands.actions.inventory.player.empty"))
        return
    inventory_list = "\r\n".join(f"- {item.short_description}{object_marks(chr, item)}" for item in chr.inventory)
    chr.message(chr.t("commands.actions.inventory.player.list", items=inventory_list))
