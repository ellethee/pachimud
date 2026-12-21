"""GMCP degli effetti (`Char.Effects`) e delle abilita' (`Char.Skills`)."""

import asyncio
from typing import Any

from fakes import NS as SimpleNamespace
from gmcp_helpers import make_player

from pachimud.server.gmcp import gmcp_router
from pachimud.server.gmcp.sync import sync
from pachimud.skill.manager import SkillManager
from pachimud.skill.schema.loader_skill import LoaderSkill


def _prepared() -> tuple[Any, Any, list]:
    """Un giocatore italiano con due voci: la magia `bless` (mette l'effetto `BLESS`) e l'abilita' `kick`."""
    player, ch, _ = make_player()
    player.language = "it"
    player.server.i18n = SimpleNamespace(t=lambda key, lang, **a: f"<{key}>")
    player.server.cfg = SimpleNamespace(default_language="en")
    manager = SkillManager(SimpleNamespace(cfg=SimpleNamespace(definition_roots=[])))
    manager.skills = {
        "bless": LoaderSkill(skill_id="bless", kind="spell", name="bless", description="Benedice.", affects=["BLESS"],
                             messages={"name": {"it": "benedizione", "en": "blessing"}}),
        "kick": LoaderSkill(skill_id="kick", kind="skill", name="kick", description="Un calcio."),
        "fireball": LoaderSkill(skill_id="fireball", kind="spell", name="fireball", description="Non la conosce."),
    }
    player.server.skill_manager = manager
    ch.srv = player.server
    ch.known_skill_ids = ["bless"]
    ch.skill_percentages = {"bless": 80, "kick": 45}
    return player, ch, player.writer.sent


def test_gli_effetti_partono_interi_poi_solo_la_differenza() -> None:
    player, ch, sent = _prepared()
    sync(player)
    assert sent == []  # il client non ha chiesto `Char.Effects`
    player.gmcp_supports = {"char.effects"}
    ch.affects["BLESS"] = 5
    ch.affects["POISON"] = 9
    sync(player)
    assert sent == [("Char.Effects.List", {"effects": [
        {"id": "bless", "name": "benedizione", "expiring": False}, {"id": "poison", "name": "poison", "expiring": False}]})]
    sent.clear()
    ch.affects["BLESS"] = 4  # un tick in meno: i tick non si mandano
    sync(player)
    assert sent == []
    ch.affects["BLESS"] = 1
    del ch.affects["POISON"]
    ch.affects["SLEEP"] = 3
    sync(player)
    assert sent == [("Char.Effects.Add", {"id": "sleep", "name": "sleep", "expiring": False}),
                    ("Char.Effects.Update", {"id": "bless", "name": "benedizione", "expiring": True}),
                    ("Char.Effects.Remove", {"id": "poison", "name": "poison", "expiring": False})]


def test_la_richiesta_degli_effetti_rimanda_la_lista_intera() -> None:
    player, ch, sent = _prepared()
    ch.affects["BLESS"] = 5
    assert asyncio.run(gmcp_router.dispatch("Char.Effects.Get", None, player))
    assert [n for n, _ in sent] == ["Char.Effects.List"]


def test_le_abilita_si_chiedono_per_gruppo_e_per_voce() -> None:
    player, ch, sent = _prepared()
    asyncio.run(gmcp_router.dispatch("Char.Skills.Get", None, player))
    assert sent == [("Char.Skills.Groups", [{"id": "spell", "name": "<gmcp.skill_group.spell>"}, {"id": "skill", "name": "<gmcp.skill_group.skill>"}])]
    sent.clear()
    asyncio.run(gmcp_router.dispatch("Char.Skills.Get", {"Group": "spell"}, player))
    assert sent == [("Char.Skills.List", {"group": "spell", "list": ["benedizione"], "desc": ["Benedice."], "ids": ["bless"], "learned": [80]})]
    sent.clear()
    asyncio.run(gmcp_router.dispatch("Char.Skills.Get", {"group": "skill", "name": "kick"}, player))  # conosciuta solo con la percentuale
    assert sent == [("Char.Skills.Info", {"group": "skill", "skill": "kick", "info": "Un calcio."})]
    sent.clear()
    for request in ({"group": "spell", "name": "fireball"}, {"group": "altro"}, {"group": "skill", "name": "nonesiste"}):
        asyncio.run(gmcp_router.dispatch("Char.Skills.Get", request, player))
    assert sent == []  # non la conosce, gruppo o voce inesistenti
