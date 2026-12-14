"""advance, snoop, switch, string, show, silence e wizlock (immortali)."""

from types import SimpleNamespace as NS
from typing import Any, cast

from pachimud.character.character import Character
from pachimud.character.control import release_control, take_control
from pachimud.character.leveling import exp_for
from pachimud.command.shapes import return_cmd
from pachimud.command.wiz_god import advance, show, silence, snoop, string_cmd, switch, unsnoop, wizlock
from pachimud.mob.mob import Mob
from pachimud.object.object import Object
from pachimud.object.schema.loader_object import GenericProto
from pachimud.server.login import Login
from pachimud.server.player import Player

from test_leveling import make


class FakePlayer:
    """Giocatore finto: traduce restituendo la chiave e ricorda cosa riceve e chi spia chi."""

    def __init__(self) -> None:
        self.said: list[str] = []
        self.puppet: Any = None
        self.snooping: Any = None
        self.snoop_by: Any = None
        self.language = "en"
        self.character: Any = None

    def t(self, key: str, **kw: Any) -> str:
        return key

    def send_message(self, text: str) -> None:
        self.said.append(text)

    def tell(self, *lines: str) -> None:
        self.said.extend(lines)

    def stop_snoop(self) -> None:
        Player.stop_snoop(cast(Any, self))


def god(world: Any, room: Any, level: int = 59, name: str = "God") -> tuple[Character, FakePlayer]:
    player = FakePlayer()
    c = Character(name=name, srv=world, class_levels={"warrior": level}, player=cast(Any, player), hit_points_current=10, hit_points_max=10)
    c.room = room
    player.character = c
    return c, player


def test_advance_porta_un_giocatore_al_livello_e_rifiuta_i_casi_sbagliati(fake_world: Any) -> None:
    world, room, _ = fake_world
    victim, said = make("human", "warrior")
    victim.room = room
    victim.name = "Bo"
    ch, _p = god(world, room)
    advance(ch, "bo", "w", "3")
    assert victim.levels["warrior"] == 3 and victim.experience >= (exp_for(victim, "warrior", 3) or 0) and "commands.wiz.advance.victim" in said
    advance(ch, "bo", "w", "2")
    assert victim.levels["warrior"] == 3  # "Can't diminish"
    advance(ch, "bo", "t", "5")  # classe che non ha
    assert victim.levels == {"warrior": 3}
    mortal, _q = god(world, room, level=30, name="Mortal")
    advance(mortal, "bo", "w", "10")  # sotto IMPLEMENTOR
    assert victim.levels["warrior"] == 3


def test_snoop_regole(fake_world: Any) -> None:
    world, room, _ = fake_world
    world.pcs, world.mobs = {}, {}
    boss, bp = god(world, room, level=56, name="Boss")
    low, lp = god(world, room, level=10, name="Low")
    peer, pp = god(world, room, level=56, name="Peer")
    world.pcs = {i: NS(character=c) for i, c in enumerate((boss, low, peer))}
    snoop(boss, "peer")
    assert bp.snooping is None  # livello pari: "You failed."
    snoop(boss, "low")
    assert bp.snooping is lp and lp.snoop_by is bp
    snoop(peer, "low")
    assert pp.snooping is None  # gia' spiato: "Busy already."
    snoop(boss, "boss")  # su se' stessi smette
    assert bp.snooping is None and lp.snoop_by is None
    snoop(boss, "low")
    unsnoop(boss)
    assert lp.snoop_by is None
    mortal, _m = god(world, room, level=30, name="Mortal")
    snoop(mortal, "low")
    assert lp.snoop_by is None  # i mortali non possono


def test_lo_snoop_inoltra_output_e_si_scioglie_alla_chiusura() -> None:
    def real(name: str) -> Player:
        p = object.__new__(Player)
        p.writer = cast(Any, NS(write=lambda text, name=name: out.setdefault(name, []).append(text), close=lambda: None))
        p.reader = cast(Any, NS(feed_eof=lambda: None))
        p.server = cast(Any, NS(pcs={}))
        return p

    out: dict[str, list[str]] = {}
    spy, victim = real("spy"), real("victim")
    spy.snooping, victim.snoop_by = victim, spy
    victim.write("Ciao\n")
    assert out["victim"] == ["Ciao\r\n"] and out["spy"] == ["% Ciao\r\n"]  # il testo arriva col `% ` davanti
    spy.write("privato")  # chi spia non e' spiato: niente catene
    assert "% privato" not in out["victim"]
    victim.close()
    assert spy.snooping is None and victim.snoop_by is None


def test_switch_return_e_morte_del_mob(fake_world: Any) -> None:
    world, room, _ = fake_world
    ch, player = god(world, room, level=54)
    mob = Mob(is_mob=True, name="orco", keywords="orco", level=5, srv=world, hit_points_current=5, hit_points_max=5)
    mob.room = room
    world.mobs = {1: mob}
    switch(ch, "orco")
    assert player.puppet is mob and mob.player is player and ch.player is None  # il corpo resta inerte
    return_cmd(mob)
    assert player.puppet is None and mob.player is None and ch.player is player
    switch(ch, "orco")
    mob.die()  # un mob comandato che muore riporta l'immortale al suo corpo
    assert player.puppet is None and ch.player is player and "commands.wiz.switch.died" in player.said
    other = Mob(is_mob=True, name="lupo", keywords="lupo", level=60, srv=world)
    other.room = room
    world.mobs = {2: other}
    weak, wp = god(world, room, level=54, name="Weak")
    switch(weak, "lupo")
    assert wp.puppet is None  # "much more powerful"
    take_control(wp, other)
    assert release_control(other) and not release_control(other)


async def test_string_su_mob_oggetto_e_giocatore(fake_world: Any) -> None:
    world, room, _ = fake_world
    world.pcs, world.mobs = {}, {}
    ch, player = god(world, room, level=53)
    mob = Mob(is_mob=True, name="orco", keywords="orco", short_description="un orco", srv=world)
    mob.room = room
    room.characters_present.append(mob)
    obj = Object(GenericProto(vnum=7, object_type="TRASH", keywords="sasso", short_description="un sasso", long_description="Un sasso."))
    room.objects_present.append(obj)
    await string_cmd(ch, "char", "orco", "short", "un", "orco", "enorme")
    assert mob.short_description == "un orco enorme" and mob.name == "un orco enorme"
    await string_cmd(ch, "obj", "sasso", "short", "un", "sasso", "liscio")
    assert obj.short_description == "un sasso liscio" and obj.proto.short_description == "un sasso"  # solo l'istanza
    other, _o = god(world, room, level=10, name="Mortal")
    await string_cmd(ch, "char", "mortal", "name", "Altro")
    assert other.name == "Mortal"  # il nome di un giocatore non si cambia
    await string_cmd(ch, "char", "mortal", "title", "il", "prode")
    assert other.title == "il prode"
    await string_cmd(ch, "char", "orco", "title", "x")
    assert "commands.wiz.string.mob_title" in player.said


def test_show_zone_mob_e_stanze(fake_world: Any) -> None:
    world, room, _ = fake_world
    ch, player = god(world, room, level=52)
    zone = NS(vnum=3, name="Zona di prova", lifespan_minutes=30, bottom_vnum=300, top_vnum=399, rooms={300: object()}, reset_mode=NS(name="ALWAYS"))
    world.zone_manager = NS(zones={3: zone}, rooms={300: NS(flags=["DEATH"], sector_type=NS(name="CITY"), name="Una stanza")}, ages={3: 4})
    world.mobs = {}
    world.mob_manager = NS(mobs_protos={301: NS(keywords="orco verde"), 500: NS(keywords="lupo")}, mobs={})
    world.object_manager = NS(objects_protos={})
    show(ch, "zones")
    assert "    3 Zona di prova" in player.said[-1] and "always" in player.said[-1]
    show(ch, "mobiles", "3")
    assert "301" in player.said[-1] and "500" not in player.said[-1]
    show(ch, "rooms", "death")
    assert "Una stanza" in player.said[-1]
    show(ch, "mobiles", "99")
    assert "commands.wiz.show.badzone" in player.said[-1]
    mortal, mp = god(world, room, level=30, name="Mortal")
    show(mortal, "zones")
    assert not any("Zona di prova" in line for line in mp.said)


def test_silence_e_wizlock_commutano_e_wizlock_chiude_il_login(fake_world: Any) -> None:
    world, room, _ = fake_world
    ch, player = god(world, room, level=54)
    world.silence, world.wizlock, world.wizlock_message = False, False, ""
    silence(ch)
    assert world.silence is True
    silence(ch)
    assert world.silence is False
    wizlock(ch, "on", "Torniamo", "presto")
    assert world.wizlock and world.wizlock_message == "Torniamo presto"
    told: list[str] = []
    login = object.__new__(Login)
    login.p = cast(Any, NS(server=world, tell=told.append))
    login.t = lambda key, **kw: key  # type: ignore[method-assign]
    mortal, _m = god(world, room, level=10, name="Mortal")
    assert login.locked(mortal) and login.locked() and told[0] == "Torniamo presto"
    assert not login.locked(ch)  # gli immortali entrano
    wizlock(ch, "off")
    assert not world.wizlock and not login.locked(mortal)
    low, lp = god(world, room, level=10, name="Low")
    wizlock(low, "on")
    assert not world.wizlock  # i mortali non possono


def test_actor_e_il_mob_comandato_poi_il_personaggio() -> None:
    p = object.__new__(Player)
    p.character = cast(Any, NS(name="God"))
    assert p.actor is p.character
    mob = NS(name="orco")
    p.puppet = mob
    assert p.actor is mob  # `look` e movimento mostrano la stanza del mob
