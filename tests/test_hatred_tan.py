"""L'odio dei mob, `disguise` e `tan`."""

from fakes import NS, stock_skills
from typing import Any

from test_ranged import scene  # noqa: F401 - fixture: un arciere e un orco

from pachimud.character import hides
from pachimud.command import field_skills
from pachimud.command.field_skills import disguise_cmd, tan_cmd
from pachimud.fight import combat, hatred
from pachimud.fight.corpse import make_corpse_object
from pachimud.object.object import Object
from pachimud.object.schema.loader_object import ArmorProto


def test_add_hated_hates_e_rem_hated(scene: Any) -> None:  # noqa: F811
    ch, orc = scene.ch, scene.orc
    orc.room = ch.room
    ch.room.characters_present.extend([ch, orc])
    assert not hatred.hates(orc, ch)
    assert hatred.add_hated(orc, ch) and hatred.hates(orc, ch)
    assert hatred.add_hated(orc, ch) and len(orc.hated) == 1  # non si aggiunge due volte
    assert not hatred.add_hated(ch, orc) and not hatred.add_hated(orc, orc)  # un giocatore non odia, e non ci si odia da soli
    assert hatred.rem_hated(orc, ch) and not hatred.hates(orc, ch) and not hatred.rem_hated(orc, ch)


def test_un_giocatore_si_riconosce_dopo_il_rientro_per_nome(scene: Any) -> None:  # noqa: F811
    from pachimud.character.character import Character

    ch, orc = scene.ch, scene.orc
    orc.room = ch.room
    ch.room.characters_present.extend([ch, orc])
    hatred.add_hated(orc, ch)
    again = Character(srv=scene.world, name="Arciere")
    again.room = ch.room
    assert hatred.hates(orc, again)
    assert not hatred.hates(orc, Character(srv=scene.world, name="Altro"))


def test_chi_e_odiato_viene_attaccato_con_piu_di_meta_vita(scene: Any, monkeypatch: Any) -> None:  # noqa: F811
    ch, orc = scene.ch, scene.orc
    orc.room = ch.room
    ch.room.characters_present.extend([ch, orc])
    hits: list[Any] = []
    monkeypatch.setattr(combat, "hit", lambda a, b, *r: hits.append((a, b)))
    assert not hatred.hatred_tick(orc) and not hits  # non odia nessuno
    hatred.add_hated(orc, ch)
    assert hatred.hatred_tick(orc) and hits == [(orc, ch)]
    orc.hit_points_current = orc.hit_points_max // 2  # a meta' vita o meno non si accanisce
    assert not hatred.hatred_tick(orc)
    orc.hit_points_current = orc.hit_points_max
    ch.room.flags = ["PEACEFUL"]
    hits.clear()
    assert hatred.hatred_tick(orc) and not hits  # in una stanza pacifica lo sfida a uscire


def test_chi_colpisce_un_mob_viene_odiato_e_chi_esce_dal_gioco_e_dimenticato(scene: Any) -> None:  # noqa: F811
    ch, orc, world = scene.ch, scene.orc, scene.world
    orc.room = ch.room
    ch.room.characters_present.extend([ch, orc])
    world.mob_manager = NS(mobs={1: orc})
    combat.damage(ch, orc, 1)
    assert hatred.hates(orc, ch)
    ch.detach()
    assert not hatred.hates(orc, ch)


def test_tan_da_pelli_e_armature_secondo_razza_e_livello() -> None:
    assert hides.hide_for("human") == ("human", True) and hides.hide_for("dragon") == ("dragon", False)
    assert hides.hide_for("razza-che-non-esiste") == ("leather", False)
    assert hides.armor_values(20, True, "jacket", 0) == (6, 3)  # 20/2/10 = 1 a tutti e due, poi +5/+2
    assert hides.armor_values(60, False, "boots", 1) == (5, 6)  # 6/6, il ranger +1 al bonus (`tan_bonus`), poi -1/-1
    assert hides.armor_values(5, False, "helmet", 0) == (0, 0)  # mai sotto zero


def test_tan_ricava_un_oggetto_dal_cadavere_una_volta_sola(scene: Any, monkeypatch: Any, stock_classes: dict) -> None:  # noqa: F811
    ch = scene.ch
    ch.class_levels, ch.class_defs = {"warrior": 5}, {"warrior": stock_classes["warrior"]}
    ch.skill_percentages = {"tan": 100}
    jacket = Object(ArmorProto(vnum=68, object_type="ARMOR", keywords="x", short_description="una giacca", long_description="l",
                               wear_flags=["TAKE", "ABOUT"]))
    scene.world.object_manager = NS(get_new_instance=lambda vnum: jacket)
    corpse = make_corpse_object("un lupo", "lupo", 5)
    corpse.state.update(race="human", level=20)
    ch.room.objects_present.append(corpse)
    monkeypatch.setattr(field_skills, "randint", lambda lo, hi: 1)
    monkeypatch.setattr(field_skills, "set_wait", lambda *a: None)
    tan_cmd(ch, "cadavere", "jacket")
    assert jacket in ch.inventory and jacket.overrides["armor_class"] == 6 and jacket.overrides["affects"] == {"ARMOR": -3}
    assert corpse.state["level"] == 0
    tan_cmd(ch, "cadavere", "jacket")
    assert scene.said[-1] == "skill:tan.errors.nothing_left"
    ch.class_levels, ch.class_defs = {"mage": 5}, {"mage": stock_classes["mage"]}
    tan_cmd(ch, "cadavere", "jacket")
    assert scene.said[-1] == "skill:tan.errors.class"


def test_disguise_una_volta_al_giorno_e_fa_dimenticare_chi_sei(scene: Any, monkeypatch: Any) -> None:  # noqa: F811
    ch, orc, world = scene.ch, scene.orc, scene.world
    orc.room = ch.room
    ch.room.characters_present.extend([ch, orc])
    world.mob_manager = NS(mobs={1: orc})
    world.skill_manager = NS(skills=stock_skills())
    ch.skill_percentages = {"disguise": 100}
    hatred.add_hated(orc, ch)
    orc.hunting = ch
    monkeypatch.setattr(field_skills, "randint", lambda lo, hi: 1)
    disguise_cmd(ch)
    assert not hatred.hates(orc, ch) and orc.hunting is None and ch.affects["DISGUISE"] == 24
    disguise_cmd(ch)
    assert scene.said[-1] == "skill:disguise.errors.once"


def test_disguise_senza_abilita_da_messaggio_ed_effetto(scene: Any, monkeypatch: Any) -> None:  # noqa: F811
    """`disguise` esclude solo i mob: senza l'abilita' il tiro fallisce sempre, niente
    allenamento, ma il messaggio e l'effetto di 24 ore ci sono."""
    ch = scene.ch
    scene.world.skill_manager = NS(skills=stock_skills())
    ch.skill_percentages = {}
    monkeypatch.setattr(field_skills, "randint", lambda lo, hi: 1)
    disguise_cmd(ch)
    assert scene.said[-1] == "skill:disguise.player.try" and ch.affects["DISGUISE"] == 24 and not ch.skill_percentages.get("disguise")
