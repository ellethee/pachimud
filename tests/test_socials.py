"""Social, canali, who/where/title/alias/prompt."""

from fakes import NS
from typing import Any

from pachimud.character.character import Character
from pachimud.character.enums import Position
from pachimud.character.prompt import expand
from pachimud.command import channels, players
from pachimud.command.registry import COMMANDS
from pachimud.config.paths import PACKAGED_DEFINITIONS
from pachimud.config.presentation import presentation
from pachimud.packs.classic import definitions_path as CLASSIC_DEFINITIONS
from pachimud.social import load_socials, register_socials, run_social


def person(room: Any, name: str, srv: Any, lang: str = "it", **kw: Any) -> tuple[Character, list[str]]:
    """Un giocatore finto: raccoglie quel che riceve (`message` e `tell`), `t` restituisce chiave e parametri."""
    got: list[str] = []
    player = NS(language=lang, server=srv, t=lambda key, **a: f"{key} {a}" if a else key,
                send_message=got.append, tell=lambda *lines: got.extend(lines), writelines=lambda *l: got.extend(l), send_gmcp=lambda *a, **k: None)
    c = Character(srv=srv, name=name, hit_points_current=10, hit_points_max=10, mana_current=20, mana_max=20,
                  move_current=20, move_max=20, player=player, **kw)
    c.room = room
    srv.pcs[name] = NS(character=c)
    return c, got


def world(fake_world: Any) -> tuple[Any, Any, Any]:
    w, room, other = fake_world
    w.pcs, w.mobs, w.cfg = {}, {}, NS(default_language="en", server_name="Test")
    w.dialogue = NS(can_reply=lambda mob: False)
    room.name, other.name = "Uno", "Due"
    return w, room, other


def test_i_social_si_caricano_e_hanno_le_due_lingue() -> None:
    socials = load_socials([PACKAGED_DEFINITIONS, *CLASSIC_DEFINITIONS])
    assert len(socials) >= 100
    for name, social in socials.items():
        assert social.text("no_arg", "it") and social.text("no_arg", "en"), name
        assert set(social.messages["it"]) == set(social.messages["en"]), name


def test_social_senza_bersaglio_con_bersaglio_e_assente(fake_world: Any) -> None:
    w, room, _ = world(fake_world)
    a, said_a = person(room, "Alfa", w, lang="en")
    b, said_b = person(room, "Beta", w, lang="it")
    smile = load_socials([PACKAGED_DEFINITIONS, *CLASSIC_DEFINITIONS])["smile"]
    run_social(a, smile, ())
    assert said_a == ["You smile happily."] and said_b == ["Alfa sorride felice."]
    said_a.clear()
    said_b.clear()
    run_social(a, smile, ("Beta",))
    assert said_a == ["You smile at Beta."] and said_b == ["Alfa ti sorride."]
    said_a.clear()
    run_social(a, smile, ("Nessuno",))
    assert said_a == ["There is no one by that name around."]


def test_social_non_sovrascrive_i_comandi_veri() -> None:
    from pachimud.command import discover_commands

    discover_commands()
    before = COMMANDS["shake"] if "shake" in COMMANDS else None
    count = register_socials(load_socials([PACKAGED_DEFINITIONS, *CLASSIC_DEFINITIONS]))
    assert count >= 100 and "smile" in COMMANDS and COMMANDS["smile"].group == "social_actions"
    assert COMMANDS.get("shake") is before or before is None


def test_shout_costa_e_gossip_e_di_zona(fake_world: Any) -> None:
    w, room, far = world(fake_world)
    zone_a, zone_b = NS(), NS()
    room.zone, far.zone = zone_a, zone_b
    a, said_a = person(room, "Alfa", w)
    b, said_b = person(far, "Beta", w)
    channels.gossip(a, "ciao")
    assert said_b == []  # un'altra zona non sente il gossip
    channels.shout(a, "ciao")
    assert any("shout.other.said" in line for line in said_b) and a.mana_current == 10 and a.move_current == 10
    said_b.clear()
    b.preferences.append("deaf")
    channels.shout(a, "ancora")
    assert said_b == []
    a.mana_current = 5
    channels.shout(a, "stanco")
    assert any("shout.errors.tired" in line for line in said_a)


def test_tell_globale_notell_e_dorme(fake_world: Any) -> None:
    from pachimud.command.socials import tell

    w, room, far = world(fake_world)
    zone = NS()
    room.zone = far.zone = zone
    a, said_a = person(room, "Alfa", w)
    b, said_b = person(far, "Beta", w)
    tell(a, "Beta", "ciao")
    assert any("tell.target.message" in line for line in said_b)
    b.preferences.append("notell")
    said_a.clear()
    tell(a, "Beta", "ciao")
    assert any("channels.errors.notell" in line for line in said_a)
    b.preferences.clear()
    b.position = Position.SLEEPING
    said_a.clear()
    tell(a, "Beta", "ciao")
    assert any("errors.sleeping" in line for line in said_a)


def test_who_where_title_alias(fake_world: Any) -> None:
    w, room, _ = world(fake_world)
    a, said_a = person(room, "Alfa", w, title="il bravo", experience=1, level=25)
    b, _ = person(room, "Beta", w)
    b.afk = True
    players.who(a)
    text = "\n".join(said_a)
    assert "Alfa" in text and "Beta" in text and "who.afk" in text and "count" in text
    said_a.clear()
    players.where(a, "Beta")
    assert "Beta" in "\n".join(said_a)
    players.alias(a, "1", "kill", "orc")
    players.alias(a, "2", "1", "x")  # un alias dentro un alias
    assert a.aliases == {"1": "kill orc"}
    assert players.expand_alias(a, "1 goblin") == "kill orc goblin" and players.expand_alias(a, "look") == "look"
    players.title(a, "il Grande")
    assert a.title == "il Grande"


def test_prompt_maschera_e_preset(fake_world: Any) -> None:
    w, room, _ = world(fake_world)
    a, _said = person(room, "Alfa", w)
    assert expand(a, "H:%h/%H M:%m %% %g") == "H:10/10 M:20 % 0"
    players.prompt(a, "5")
    assert a.prompt == presentation.prompt.presets[5]
    players.prompt(a, "H:%h>")
    assert a.prompt == "H:%h>"


def test_where_cerca_gli_oggetti_solo_dai_santi_in_su(fake_world: Any, make_object: Any) -> None:
    w, room, _ = world(fake_world)
    w.rooms = {1: room}
    god, said = person(room, "Dio", w, level=53)
    mortal, said_m = person(room, "Mortale", w, level=10)
    sword = make_object(keywords="spada sword", short_description="una spada")
    mortal.inventory.append(sword)
    players.where(god, "spada")
    assert len(said) == 1 and said[0].startswith("[ 1] una spada") and "where.carried" in said[0] and "'who': 'Mortale'" in said[0]
    players.where(mortal, "spada")
    assert len(said_m) == 1 and said_m[0].startswith("commands.players.where.none")


def test_sending_serve_l_abilita_costa_mana_e_arriva_lontano(fake_world: Any, monkeypatch: Any) -> None:
    w, room, far = world(fake_world)
    a, said_a = person(room, "Alfa", w)
    b, said_b = person(far, "Beta", w)
    w.skill_manager = NS(skills={})
    channels.sending(a, "Beta", "ciao")
    assert said_a[-1].startswith("skill:sending.errors.unskilled")
    a.skill_percentages["messenger"] = 100
    monkeypatch.setattr("pachimud.command.channels.randint", lambda lo, hi: 1)  # `channels` importa `randint` direttamente
    channels.sending(a, "Beta", "ciao")
    assert "skill:sending.target.received" in said_b[-1] and "skill:sending.player.sent" in said_a[-1] and a.mana_current == 15
    b.preferences.append("notell")
    channels.sending(a, "Beta", "ciao")
    assert "errors.notell" in said_a[-1]
    a.mana_current = 4
    channels.sending(a, "Beta", "ciao")
    assert "errors.mana" in said_a[-1]
    a.mana_current = 15
    channels.sending(a)  # senza bersaglio ne' testo: uso, e il mana non si tocca
    assert "errors.usage" in said_a[-1] and a.mana_current == 15


def test_prompt_nome_e_posizione(fake_world: Any) -> None:
    """`%I` (nome) e `%p` (posizione)."""
    w, room, _ = world(fake_world)
    a, _said = person(room, "Alfa", w)
    assert expand(a, "%I %p").startswith("Alfa prompt.position.standing")


def test_i_canali_mandano_anche_comm_channel_text(fake_world: Any) -> None:
    """GMCP: chi parla e chi ascolta ricevono `Comm.Channel.Text` (talker, canale, riga senza colori), `tell` col nome dell'altro."""
    w, room, _ = world(fake_world)
    a, _ = person(room, "Alfa", w)
    b, _ = person(room, "Beta", w)
    sent: list[tuple[str, str, dict[str, str]]] = []
    for who in (a, b):
        who.player.send_gmcp = lambda package, data=None, force=False, who=who: sent.append((who.name, package, data))  # type: ignore[attr-defined]
    COMMANDS["say"](a, "ciao", "a", "tutti")
    COMMANDS["tell"](a, "beta", "psst")
    texts = [(n, d["channel"], d["talker"]) for n, p, d in sent if p == "Comm.Channel.Text"]
    assert texts == [("Beta", "say", "Alfa"), ("Alfa", "say", "Alfa"), ("Beta", "tell Alfa", "Alfa"), ("Alfa", "tell Beta", "Alfa")]
    sent.clear()
    COMMANDS["whisper"](a, "beta", "segreto")
    COMMANDS["ask"](b, "alfa", "come")
    texts = [(n, d["channel"], d["talker"]) for n, p, d in sent if p == "Comm.Channel.Text"]
    assert texts == [("Beta", "whisper Alfa", "Alfa"), ("Alfa", "whisper Beta", "Alfa"), ("Alfa", "ask Beta", "Beta"), ("Beta", "ask Alfa", "Beta")]
