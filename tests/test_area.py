"""`area lista` e `area info` sono comandi del nucleo (senza nessuna estensione); `area_info` lascia rispondere un'estensione al posto della zona."""

from types import SimpleNamespace as NS
from typing import Any

from pachimud import registries
from pachimud.command.registry import COMMANDS
from pachimud.hooks import AREA_INFOS, area_info
from pachimud.zone.zone import Zone, ZoneResetMode

from test_mob_alive import player, world  # noqa: F401 - fixture


def test_area_is_a_core_command(world: Any) -> None:  # noqa: F811
    """Lista (senza le zone `prototypes_only`), info della zona, uso e hook di un'estensione."""
    registries.unregister_module("pachimud.extras.wild")  # un altro test puo' averla accesa: i registri sono globali
    zone = Zone(zone_id="z", vnum=3, name="Borgo", builder="Ann", reset_mode=ZoneResetMode.EMPTY, civilized=True)
    world.srv.zone_manager = NS(zones={3: zone, 9: Zone(zone_id="p", vnum=9, name="Proto", prototypes_only=True)})
    hero = player(world, 1)
    area = COMMANDS["area"]
    area(hero, "lista")
    assert hero.said[0].startswith("commands.explore.area.list.header") and "Borgo" in hero.said[1] and "Proto" not in " ".join(hero.said) and len(hero.said) == 2
    hero.said.clear()
    area(hero)
    assert hero.said == ["commands.explore.area.usage"]
    hero.said.clear()
    hero.room.zone = None
    area(hero, "info")
    assert hero.said == ["commands.explore.area.info.none"]
    hero.said.clear()
    hero.room.zone = zone
    area(hero, "i")
    assert hero.said == ["commands.explore.area.info.zone", "commands.explore.area.info.level", "commands.explore.area.info.reset.empty",
                         "commands.explore.area.info.language.common", "commands.explore.area.info.author"]
    hero.said.clear()
    snap = dict(AREA_INFOS)
    try:
        area_info(lambda ch: ["risposta dell'estensione"])
        area(hero, "info")
        assert hero.said == ["risposta dell'estensione"]
    finally:
        AREA_INFOS.clear()
        AREA_INFOS.update(snap)
