"""Injection dei parametri `Annotated[T, Arg]` dei comandi."""

from types import SimpleNamespace
from typing import Annotated, cast

import pytest

from pachimud.command.injection import Arg, inject
from trap_helpers import _as_player, _take_setup
from pachimud.config.paths import PACKAGED_DEFINITIONS
from pachimud.object.schema.loader_object import ContainerProto


class FakeChar:
    def __init__(self) -> None:
        self.sent: list[str] = []
        self.name = "Bo"

    def t(self, key: str, **kw) -> str:
        return f"{key}:{kw}"

    def message(self, text: str) -> None:
        self.sent.append(text)


Thing = Annotated[str, Arg(lambda ch, w: {"orco": "ORCO"}.get(w), "not_found")]


def cmd(character, target: Thing, *rest: str):
    """Comando di prova."""
    return target, rest


def test_resolves_and_passes_rest() -> None:
    assert inject(cmd, "cmd")(FakeChar(), "Orco", "x", "y") == ("ORCO", ("x", "y"))


def test_missing_or_unknown_target_sends_message_without_calling() -> None:
    ch = FakeChar()
    assert inject(cmd, "cmd")(ch, "drago") is None
    assert inject(cmd, "cmd")(ch) is None
    assert ch.sent == ["not_found:{'name': 'drago'}", "cmd.help.usage:{}"]


def test_plain_command_is_untouched() -> None:
    def plain(character, *args: str): ...

    assert inject(plain, "plain") is plain


def test_optional_arg_is_none_when_missing_and_unknown_word_is_an_error() -> None:
    maybe = Annotated[str | None, Arg(lambda ch, w: {"orco": "ORCO"}.get(w), "not_found", optional=True)]

    def look(character, target: maybe = None, *rest: str):  # pyright: ignore[reportInvalidTypeForm]
        """Prova."""
        return target

    ch = FakeChar()
    assert inject(look, "look")(ch) is None and ch.sent == []
    assert inject(look, "look")(ch, "orco") == "ORCO"
    assert inject(look, "look")(ch, "drago") is None and ch.sent == ["not_found:{'name': 'drago'}"]


def test_with_player_skips_mobs() -> None:
    """Un comando con `WithPlayer` non parte se il personaggio non ha un giocatore."""
    from pachimud.command.args import WithPlayer

    calls: list[str] = []

    def cmd(character: WithPlayer, *_: str) -> None:
        calls.append(character.name)

    wrapped = inject(cmd, "cmd")
    mob = SimpleNamespace(name="mob", player=None)
    pg = SimpleNamespace(name="pg", player=object())
    wrapped(mob)  # type: ignore[arg-type]
    wrapped(pg)  # type: ignore[arg-type]
    assert calls == ["pg"]


def test_take_item_is_injected_and_moves_the_object(make_object) -> None:
    from types import SimpleNamespace as NS

    from pachimud.character.creature import Creature
    from pachimud.command.actions_objects import take_cmd
    from pachimud.zone.room.room import Room

    said: list[str] = []
    obj = make_object(keywords="spada", short_description="una spada")
    c = Creature(name="Bo", strength=18, dexterity=18)
    c.player = NS(t=lambda key, **kw: key, send_message=said.append)  # type: ignore[assignment]
    room = NS(is_void=False, flags=[], objects_present=[obj], characters_present=[c], echo=lambda *a, **k: None)
    c.srv = NS(room=lambda vnum: room)  # type: ignore[assignment]
    c.current_room_vnum = 1
    take_cmd(c, "spada")  # type: ignore[call-arg]
    assert obj in c.inventory and not room.objects_present
    take_cmd(c, "nulla")  # type: ignore[call-arg]
    assert said[-1] == "commands.actions.take.player.not_found"


def test_take_all_is_refused_in_no_take_all_rooms(make_object) -> None:
    from types import SimpleNamespace as NS

    from pachimud.character.creature import Creature
    from pachimud.command.actions_objects import take_cmd

    said: list[str] = []
    obj = make_object(keywords="spada", short_description="una spada")
    c = Creature(name="Bo", strength=18, dexterity=18)
    c.player = NS(t=lambda key, **kw: key, send_message=said.append)  # type: ignore[assignment]
    room = NS(is_void=False, flags=["NO_TAKE_ALL"], objects_present=[obj], characters_present=[c], echo=lambda *a, **k: None)
    c.srv = NS(room=lambda vnum: room)  # type: ignore[assignment]
    c.current_room_vnum = 1
    take_cmd(c, "all")  # type: ignore[call-arg]
    assert said[-1] == "commands.actions.take.player.too_greedy" and obj in room.objects_present
    take_cmd(c, "spada")  # type: ignore[call-arg]
    assert obj in c.inventory


def test_resolver_with_several_words_consumes_them_and_optional_ones_may_be_missing() -> None:
    from types import SimpleNamespace as NS

    from pachimud.command.injection import Arg, inject

    seen: list[tuple] = []

    def resolve(character, first: str, second: str = "") -> str | None:
        seen.append((first, second))
        return None if first == "nulla" else f"{first}+{second}"

    said: list[str] = []
    c = NS(player=object(), message=said.append, t=lambda key, **kw: key)

    def cmd(character, target: Annotated[str, Arg(resolve, "nf")], *rest: str) -> list:
        return [target, rest]

    f = inject(cmd, "cmd")
    assert f(c, "A", "b", "extra") == ["a+b", ("extra",)]  # due parole consumate, minuscole, il resto avanza
    assert f(c, "A") == ["a+", ()]  # il secondo parametro ha un default: facoltativo
    assert f(c, "nulla") is None and said[-1] == "nf"  # None = non trovato
    assert f(c) is None and said[-1] == "cmd.help.usage"  # parola obbligatoria mancante


def test_take_from_container_searches_only_inside_it(make_object) -> None:
    from types import SimpleNamespace as NS

    from pachimud.character.creature import Creature
    from pachimud.command.actions_objects import take_cmd
    from pachimud.object.object import Object
    from pachimud.object.schema.loader_object import ContainerProto

    said: list[str] = []
    inside = make_object(vnum=2, keywords="spada", short_description="una spada")
    outside = make_object(vnum=3, keywords="spada", short_description="un'altra spada")
    bag = Object(ContainerProto(vnum=4, keywords="sacco", short_description="un sacco", long_description="x", object_type="CONTAINER", wear_flags=["TAKE"]))
    bag.contents.append(inside)
    c = Creature(name="Bo", strength=18, dexterity=18)
    c.player = NS(t=lambda key, **kw: key, send_message=said.append)  # type: ignore[assignment]
    room = NS(is_void=False, flags=[], objects_present=[outside, bag], characters_present=[c], echo=lambda *a, **k: None)
    c.srv = NS(room=lambda vnum: room)  # type: ignore[assignment]
    c.current_room_vnum = 1
    take_cmd(c, "spada", "sacco")  # type: ignore[call-arg]
    assert c.inventory == [inside] and not bag.contents and outside in room.objects_present
    take_cmd(c, "spada", "nulla")  # type: ignore[call-arg]
    assert said[-1] == "common.no_such_container"
    take_cmd(c, "spada", "spada")  # type: ignore[call-arg]
    assert said[-1] == "common.not_container"


def test_take_from_closed_or_worn_container_is_refused(make_object) -> None:
    from pachimud.command.actions_objects import take_cmd
    from pachimud.object.enums import ObjectWearPosition

    c, _, bag, sword, said = _take_setup(make_object, flags=["CLOSED"])
    take_cmd(c, "spada", "sacco")  # type: ignore[call-arg]
    assert said[-1] == "commands.actions.take.player.must_open" and bag.contents == [sword]

    c, _, bag, sword, said = _take_setup(make_object, carried=True)
    c.inventory.remove(bag)
    c.equipped[next(iter(ObjectWearPosition))] = bag  # lo indossa
    take_cmd(c, "spada", "sacco")  # type: ignore[call-arg]
    assert said[-1] == "common.container_worn" and bag.contents == [sword]


def test_take_from_carried_container_skips_weight_check_unless_no_weight(make_object) -> None:
    from pachimud.command.actions_objects import take_cmd

    # spada pesantissima ma gia' nel carico (borsa in inventario, peso che conta): si sposta senza controllo
    c, _, bag, sword, said = _take_setup(make_object, carried=True, strength=1)
    sword.proto.weight = 10_000  # type: ignore[misc]
    take_cmd(c, "spada", "sacco")  # type: ignore[call-arg]
    assert sword in c.inventory

    # borsa magica NO_WEIGHT: il contenuto non pesa, uscirne aggiunge peso e il limite vale
    c, _, bag, sword, said = _take_setup(make_object, flags=["NO_WEIGHT"], carried=True, strength=1)
    sword.proto.weight = 10_000  # type: ignore[misc]
    take_cmd(c, "spada", "sacco")  # type: ignore[call-arg]
    assert said[-1] == "commands.actions.take.player.too_heavy" and bag.contents == [sword]
    assert bag.weight == 1


def test_container_contents_do_not_count_as_carried_objects(make_object) -> None:
    c, _, bag, sword, _ = _take_setup(make_object, carried=True)
    assert c.carried_number == 1 and bag.weight == 11


def _fill_inventory(c, make_object) -> None:
    """Porta il personaggio al limite di oggetti trasportabili con oggetti senza peso."""
    c.inventory = [*c.inventory, *(make_object(vnum=100 + i, weight=0) for i in range(c.max_carry_number - c.carried_number))]
    assert c.carried_number == c.max_carry_number


def test_take_respects_the_number_limit_even_from_a_carried_container(make_object) -> None:
    from pachimud.command.actions_objects import take_cmd

    for carried in (False, True):  # borsa nella stanza o gia' in inventario: l'oggetto uscito conta +1 in ogni caso
        c, _, bag, sword, said = _take_setup(make_object, carried=carried)
        _fill_inventory(c, make_object)
        take_cmd(c, "spada", "sacco")  # type: ignore[call-arg]
        assert said[-1] == "commands.actions.take.player.too_items" and bag.contents == [sword], carried


def test_take_from_a_container_in_the_room_checks_the_weight(make_object) -> None:
    from pachimud.command.actions_objects import take_cmd

    c, _, bag, sword, said = _take_setup(make_object, strength=1)
    sword.proto.weight = 10_000  # type: ignore[misc]
    take_cmd(c, "spada", "sacco")  # type: ignore[call-arg]
    assert said[-1] == "commands.actions.take.player.too_heavy" and bag.contents == [sword]


def test_take_without_match_and_plain_all_in_a_normal_room(make_object) -> None:
    from pachimud.command.actions_objects import take_cmd

    c, room, bag, _, said = _take_setup(make_object)
    take_cmd(c, "nulla")  # type: ignore[call-arg]
    assert said[-1] == "commands.actions.take.player.not_found" and bag in room.objects_present
    room.objects_present.append(make_object(vnum=9, keywords="mela", short_description="una mela", weight=1))
    take_cmd(c, "all")  # type: ignore[call-arg]  # `all` da solo prende tutto
    assert len(c.inventory) == 2 and not room.objects_present
    take_cmd(c, "all")  # type: ignore[call-arg]  # stanza vuota
    assert said[-1] == "commands.actions.take.player.nothing_to_take"


def test_drop_all_is_allowed_in_no_take_all_rooms(make_object) -> None:
    from pachimud.command.actions_objects import drop_cmd

    c, room, bag, sword, said = _take_setup(make_object, carried=True)
    room.flags = ["NO_TAKE_ALL"]
    drop_cmd(c, "all.sacco")  # type: ignore[call-arg]
    assert bag in room.objects_present and not c.inventory
    assert "commands.actions.take.player.too_greedy" not in said


def test_take_with_quantifiers_from_room_and_container(make_object) -> None:
    from pachimud.command.actions_objects import take_cmd

    c, room, bag, sword, said = _take_setup(make_object)
    bag.contents.append(make_object(vnum=5, keywords="spada", short_description="un'altra spada", weight=1))
    take_cmd(c, "all.spada", "sacco")  # type: ignore[call-arg]
    assert len(c.inventory) == 2 and not bag.contents  # `all.xxx` dal contenitore

    c, room, bag, sword, said = _take_setup(make_object)
    room.objects_present[:] = [make_object(vnum=6 + i, keywords="mela", short_description="una mela", weight=1) for i in range(3)]
    take_cmd(c, "2*mela")  # type: ignore[call-arg]
    assert len(c.inventory) == 2 and len(room.objects_present) == 1  # `N*xxx`: solo le prime N

    c, room, bag, sword, said = _take_setup(make_object)
    room.flags = ["NO_TAKE_ALL"]
    take_cmd(c, "all.spada", "sacco")  # type: ignore[call-arg]
    assert said[-1] == "commands.actions.take.player.too_greedy" and bag.contents == [sword]  # il flag vale anche col contenitore


def test_take_with_nested_containers(make_object) -> None:
    from pachimud.command.actions_objects import take_cmd
    from pachimud.object.object import Object
    from pachimud.object.schema.loader_object import ContainerProto

    c, room, bag, sword, said = _take_setup(make_object)
    chest = Object(ContainerProto(vnum=7, keywords="baule", short_description="un baule", long_description="x", object_type="CONTAINER", wear_flags=["TAKE"], weight=5))
    chest.contents.append(bag)  # il sacco (con la spada) sta nel baule, che e' nella stanza
    room.objects_present[:] = [chest]
    take_cmd(c, "spada", "sacco")  # type: ignore[call-arg]
    assert said[-1] == "common.no_such_container" and bag.contents == [sword]  # solo contenitori di primo livello

    take_cmd(c, "sacco", "baule")  # type: ignore[call-arg]  # il sacco esce dal baule col suo contenuto
    assert c.inventory == [bag] and bag.contents == [sword] and c.carried_weight == 11 and c.carried_number == 1


def test_drop_all_drops_everything_carried(make_object) -> None:
    from pachimud.command.actions_objects import drop_cmd

    c, room, bag, sword, said = _take_setup(make_object, carried=True)
    c.inventory.append(make_object(vnum=9, keywords="mela", short_description="una mela", weight=1))
    drop_cmd(c, "all")  # type: ignore[call-arg]
    assert not c.inventory and len(room.objects_present) == 2


def test_look_resolver_orders_and_look_in(make_object) -> None:
    from pachimud.command.explore import look
    from pachimud.common.helpers.target import LookInside, LookMissing, get_look_target

    c, room, bag, sword, said = _take_setup(make_object, carried=True)
    assert get_look_target(c, "sacco") is bag  # inventario
    assert get_look_target(c, "at", "sacco") is bag
    inside = get_look_target(c, "in", "sacco")
    assert isinstance(inside, LookInside) and inside.box is bag
    assert get_look_target(c, "in") == LookMissing("in") and get_look_target(c, "in", "nulla") is None
    look(c, "in", "sacco")  # type: ignore[call-arg]
    assert said[-1] == "commands.explore.look.player.container_contents"
    c.inventory.append(sword)
    look(c, "in", "spada")  # type: ignore[call-arg]
    assert said[-1] == "commands.explore.look.player.not_container"


def test_put_capacity_itself_and_all_skips_the_container(make_object) -> None:
    from pachimud.command.actions_objects import put_cmd

    c, _, bag, sword, said = _take_setup(make_object, carried=True)
    bag.contents.clear()
    cast(ContainerProto, bag.proto).max_weight = 12  # sacco pesa 1, spada 10: 1 + 10 < 12
    c.inventory.append(sword)
    put_cmd(c, "spada", "sacco")  # type: ignore[call-arg]
    assert bag.contents == [sword] and c.inventory == [bag]
    c.inventory.append(make_object(vnum=5, keywords="ascia", short_description="un'ascia", weight=5))
    put_cmd(c, "ascia", "sacco")  # type: ignore[call-arg]
    assert said[-1] == "commands.actions.put.player.too_full" and len(bag.contents) == 1
    put_cmd(c, "sacco", "sacco")  # type: ignore[call-arg]
    assert said[-1] == "commands.actions.put.player.itself"
    put_cmd(c, "all", "sacco")  # type: ignore[call-arg]
    assert bag in c.inventory and bag not in bag.contents


def test_put_container_errors_say_one_thing_and_floor_container_works(make_object) -> None:
    from pachimud.command.actions_objects import put_cmd

    c, room, bag, sword, said = _take_setup(make_object, flags=["CLOSED"])  # sacco chiuso a terra
    bag.contents.clear()
    cast(ContainerProto, bag.proto).max_weight = 50
    c.inventory.append(sword)
    put_cmd(c, "spada", "nulla")  # type: ignore[call-arg]
    assert said == ["common.no_such_container"]  # un solo messaggio
    said.clear()
    put_cmd(c, "spada", "sacco")  # type: ignore[call-arg]
    assert said == ["commands.actions.put.player.closed"] and not bag.contents
    bag.state["closed"] = False
    put_cmd(c, "spada", "sacco")  # type: ignore[call-arg]  # il sacco e' nella stanza, non in inventario
    assert bag.contents == [sword] and not c.inventory


def test_look_direction_wins_over_object_and_all_container_name(make_object) -> None:
    from pachimud.common.helpers.target import get_look_target
    from pachimud.zone.room.room import Direction, Exit

    c, room, bag, sword, said = _take_setup(make_object)
    helmet = make_object(vnum=6, keywords="elmo", short_description="un elmo")
    room.objects_present.append(helmet)
    assert get_look_target(c, "e") is helmet  # niente uscita a est: l'oggetto
    east = Exit(direction=Direction.EAST, target_vnum=2)
    room.exits = {Direction.EAST: east}
    assert get_look_target(c, "e") is east  # con l'uscita
    from pachimud.common.helpers.target import get_take_target

    got = get_take_target(c, "spada", "all")
    assert got is not None and got.items == [] and said[-1] == "commands.actions.take.player.one_container"


def test_not_found_name_uses_only_the_first_word_for_put(make_object) -> None:
    from pachimud.command.actions_objects import put_cmd

    c, room, bag, sword, said = _take_setup(make_object, carried=True)
    put_cmd(c, "ascia", "sacco")  # type: ignore[call-arg]
    assert said == ["common.no_object_found"]  # la chiave: il `name` non e' verificabile con t() finto


def test_object_json_roundtrip_with_contents_and_unknown_vnum(make_object) -> None:
    from pachimud.object.object import Object

    _, _, bag, sword, _ = _take_setup(make_object)  # la spada e' gia' nel sacco
    bag.state["closed"] = True
    data = bag.to_json()
    protos = {bag.vnum: bag.proto, sword.vnum: sword.proto}

    def new(vnum: int) -> Object:
        if vnum not in protos:
            raise ValueError(vnum)
        return Object(protos[vnum])

    copy = Object.from_json(data, new)
    assert copy.state == {"closed": True} and [o.vnum for o in copy.contents] == [2]
    data["contents"].append({"vnum": 999, "overrides": {}, "state": {}, "contents": []})
    assert len(Object.from_json(data, new).contents) == 1  # il vnum sconosciuto e' saltato


def test_character_inventory_json_is_serializable_and_tracks_changes(make_object) -> None:
    import json

    from pachimud.character.character import Character
    from pachimud.object.enums import ObjectWearPosition

    c, _, bag, sword, _ = _take_setup(make_object, carried=True)
    ch = Character(name="Bo")
    ch.inventory = [bag]
    ch.equipped[ObjectWearPosition.HANDS] = sword
    data = ch.inventory_to_json()
    assert json.loads(json.dumps(data))[1]["worn"] == "HANDS"
    before = ch._collections_state()
    bag.contents.clear()  # modifica in place: il salvataggio se ne accorge
    assert ch._collections_state() != before


def test_take_checks_take_flag_weight_and_empty_container(make_object) -> None:
    from pachimud.command.actions_objects import drop_cmd, put_cmd, take_cmd

    c, room, bag, sword, said = _take_setup(make_object, strength=3)  # forza bassa: poco peso
    heavy = make_object(vnum=7, keywords="incudine", short_description="un'incudine", weight=500)
    light = make_object(vnum=8, keywords="piuma", short_description="una piuma", weight=1)
    fixed = make_object(vnum=9, keywords="statua", short_description="una statua", weight=1, wear_flags=[])
    room.objects_present[:] = [heavy, fixed, light]
    take_cmd(c, "all")  # type: ignore[call-arg]
    assert c.inventory == [light]  # l'incudine pesa troppo e la statua non si prende, ma la piuma si'
    assert "commands.actions.take.player.too_heavy" in said and "commands.actions.take.player.fail" in said
    room.objects_present[:] = [bag]
    bag.contents.clear()
    take_cmd(c, "all", "sacco")  # type: ignore[call-arg]
    assert said[-1] == "commands.actions.take.player.container_empty"
    take_cmd(c, "spada", "sacco")  # type: ignore[call-arg]
    assert said[-1] == "commands.actions.take.player.not_contained"
    take_cmd(c, "all", "all")  # type: ignore[call-arg]
    assert said[-1] == "commands.actions.take.player.all_from_all"
    cursed = make_object(vnum=10, keywords="anello", short_description="un anello", extra_flags=["NODROP"])
    c.inventory.append(cursed)
    drop_cmd(c, "anello")  # type: ignore[call-arg]
    assert said[-1] == "commands.actions.drop.player.fail" and cursed in c.inventory
    cast(ContainerProto, bag.proto).max_weight = 50
    put_cmd(c, "anello", "sacco")  # type: ignore[call-arg]
    assert said[-1] == "commands.actions.put.player.no_drop" and not bag.contents


def test_look_in_and_at_without_target_ask_what(make_object) -> None:
    from pachimud.command.explore import look

    c, _, _, _, said = _take_setup(make_object)
    look(c, "in")  # type: ignore[call-arg]
    assert said[-1] == "commands.explore.look.errors.in_what"
    look(c, "at")  # type: ignore[call-arg]
    assert said[-1] == "commands.explore.look.errors.at_what"


def test_drop_all_gives_one_message_and_gold_can_be_dropped_and_taken(make_object) -> None:
    from pachimud.command.actions_objects import drop_cmd, take_cmd

    c, room, bag, sword, said = _take_setup(make_object, carried=True)
    c.inventory.append(make_object(vnum=5, keywords="ascia", short_description="un'ascia", weight=5))
    c.player.t = lambda key, **kw: key  # type: ignore[union-attr]
    drop_cmd(c, "all")  # type: ignore[call-arg]
    assert not c.inventory and len(room.objects_present) == 2
    assert said.count("commands.actions.drop.player.all_done") == 1 and "commands.actions.drop.player.done" not in said
    drop_cmd(c, "all")  # type: ignore[call-arg]
    assert said[-1] == "commands.actions.drop.player.nothing_to_drop"
    c.gold = 50
    drop_cmd(c, "500", "monete")  # type: ignore[call-arg]
    assert said[-1] == "commands.actions.drop.player.not_enough_gold" and c.gold == 50
    drop_cmd(c, "20", "monete")  # type: ignore[call-arg]
    assert c.gold == 30 and room.objects_present[-1].gold == 20
    drop_cmd(c, "spada", "altro")  # type: ignore[call-arg]
    assert said[-1] == "commands.actions.drop.player.cant"
    take_cmd(c, "monete")  # type: ignore[call-arg]
    assert c.gold == 50 and not c.inventory and len(room.objects_present) == 2


def test_look_object_extra_description_and_drinkcon(make_object) -> None:
    from pachimud.command.explore import look
    from pachimud.common.helpers.target import get_look_target
    from pachimud.object.object import Object
    from pachimud.object.schema.loader_object import DrinkConProto, ExtraDescriptionProto

    c, room, bag, sword, said = _take_setup(make_object)
    sword.proto.extra_descriptions = [ExtraDescriptionProto(keywords="rune", text="Rune antiche.")]
    room.objects_present.append(sword)
    extra = get_look_target(c, "rune")
    assert extra is not None and extra.text == "Rune antiche."  # type: ignore[union-attr]
    flask = Object(DrinkConProto(vnum=11, keywords="fiasca", short_description="una fiasca", long_description="x",
                                 object_type="DRINKCON", capacity=10, units=0, liquid="wine"))
    c.inventory.append(flask)
    look(c, "in", "fiasca")  # type: ignore[call-arg]
    assert said[-1] == "commands.explore.look.player.drink_empty"
    flask.state["units"] = 5
    look(c, "in", "fiasca")  # type: ignore[call-arg]
    assert said[-1] == "commands.explore.look.player.drink_full"


def test_one_corpse_at_a_time_and_gold_pile_survives_save_and_load(make_object) -> None:
    from pachimud.command.actions_objects import take_cmd
    from pachimud.object.object import MONEY_VNUM, Object, make_money
    from pachimud.object.schema.loader_object import ContainerProto

    def corpse(vnum: int) -> Object:
        return Object(ContainerProto(vnum=vnum, keywords="corpse cadavere", short_description="un cadavere", long_description="x",
                                     object_type="CONTAINER", wear_flags=["TAKE"], corpse=True))

    c, room, bag, sword, said = _take_setup(make_object, strength=18)
    room.objects_present[:] = [corpse(20), corpse(21)]
    take_cmd(c, "all.cadavere")  # type: ignore[call-arg]
    assert said[-1] == "commands.actions.take.player.one_corpse" and not c.inventory
    take_cmd(c, "cadavere")  # type: ignore[call-arg]
    assert len(c.inventory) == 1  # uno solo si puo'
    pile = make_money(30, "30 monete d'oro")
    data = pile.to_json()
    assert data["vnum"] == MONEY_VNUM
    copy = Object.from_json(data, lambda v: (_ for _ in ()).throw(ValueError(v)))
    assert copy.gold == 30 and copy.short_description == "30 monete d'oro"


def test_immortals_can_drop_cursed_items(make_object) -> None:
    from pachimud.command.actions_objects import drop_cmd

    c, room, bag, sword, said = _take_setup(make_object)
    c = _as_player(c, room, class_levels={"mage": 51})
    cursed = make_object(vnum=10, keywords="anello", short_description="un anello", extra_flags=["NODROP"])
    c.inventory.append(cursed)
    drop_cmd(c, "anello")  # type: ignore[call-arg]
    assert cursed not in c.inventory and cursed in room.objects_present


def test_admin_commands_refuse_mortals(make_object) -> None:
    from types import SimpleNamespace as NS

    from pachimud.command.admin import reload_locale, reset_zone

    said: list[str] = []
    server = NS(reload_locales=lambda: 7)
    mortal = NS(name="Bo", level=50, levels={}, player=NS(server=server), message=said.append, t=lambda key, **kw: key)
    reload_locale(mortal)  # type: ignore[arg-type]
    reset_zone(mortal)  # type: ignore[arg-type]
    assert said == ["errors.level_required"] * 2


def test_migration_adds_affects_column(tmp_path) -> None:
    import sqlite3

    from alembic import command
    from alembic.config import Config

    db = tmp_path / "m.db"
    cfg = Config("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", f"sqlite+aiosqlite:///{db}")
    command.upgrade(cfg, "head")
    cols = {r[1] for r in sqlite3.connect(db).execute("pragma table_info(player_character)")}
    assert "affects" in cols


def test_locale_yaml_has_no_boolean_keys() -> None:
    """In YAML `on:`/`off:`/`yes:`/`no:` senza apici diventano True/False e la chiave di traduzione sparisce."""
    from pathlib import Path

    import yaml

    def bool_keys(node: object) -> list[object]:
        if not isinstance(node, dict):
            return []
        return [k for k in node if isinstance(k, bool)] + [b for v in node.values() for b in bool_keys(v)]

    files = list((PACKAGED_DEFINITIONS / "locales").rglob("*.yaml"))
    assert files  # il test non deve passare a vuoto
    for path in files:
        assert not bool_keys(yaml.safe_load(path.read_text(encoding="utf-8"))), path


def test_nohassle_is_for_immortals_and_zone_commands_reject_bad_vnum() -> None:
    from types import SimpleNamespace as NS

    from pachimud.command.admin import reload_zone, reset_zone
    from pachimud.command.registry import COMMANDS

    nohassle = COMMANDS["nohassle"]  # un comando dichiarato in YAML (`type: toggle`)

    said: list[str] = []
    prefs: list[str] = []
    room = NS(zone=None, manager=NS(zones={}))

    def player(level: int) -> NS:
        return NS(name="Bo", level=level, player=NS(), preferences=list(prefs), message=said.append, t=lambda key, **kw: key,
                  room=room, levels={}, )

    mortal, god = player(50), player(51)
    nohassle(mortal)  # type: ignore[arg-type]
    assert said == ["errors.level_required"] and not mortal.preferences
    said.clear()
    nohassle(god)  # type: ignore[arg-type]
    assert god.preferences == ["nohassle"] and said == ["commands.admin.nohassle.player.enabled"]  # la lista si riassegna (dirty tracking)
    nohassle(god)  # type: ignore[arg-type]
    assert not god.preferences
    said.clear()
    reload_zone(player(51), "abc")  # type: ignore[arg-type]
    reset_zone(player(51), "abc")  # type: ignore[arg-type]
    assert said == ["commands.admin.resetzone.errors.invalid_vnum"] * 2


def test_migration_gives_existing_characters_empty_affects(tmp_path) -> None:
    import sqlite3

    from alembic import command
    from alembic.config import Config

    db = tmp_path / "m.db"
    cfg = Config("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", f"sqlite+aiosqlite:///{db}")
    command.upgrade(cfg, "b8c3e05d2f71")
    con = sqlite3.connect(db)
    for table in ("account", "player_character"):
        cols = [r for r in con.execute(f"pragma table_info({table})") if r[3] and r[4] is None and not r[5]]
        names = ",".join(r[1] for r in cols)
        marks = ",".join("?" for _ in cols)
        con.execute(f"insert into {table} ({names}) values ({marks})", [0 if "INT" in r[2] else "x" for r in cols])
    con.commit()
    con.close()
    command.upgrade(cfg, "head")
    assert sqlite3.connect(db).execute("select affects from player_character").fetchall() == [("{}",)]
