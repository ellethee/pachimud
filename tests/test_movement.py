

from typing import Any  # noqa: E402


def test_movement_cost_media_dei_terreni_volo_e_barca() -> None:
    """`need_movement`: media dei terreni, volo 1 (+2 al chiuso), barca nell'acqua profonda 1."""
    from types import SimpleNamespace as NS

    from pachimud.command.movement import movement_cost
    from pachimud.zone.room.enums import SectorType as S

    def ch(here: S, flying: bool = False, boat: bool = False) -> Any:
        inv = [NS(proto=NS(object_type="BOAT"))] if boat else []
        return NS(mounted_on=None, is_affected=lambda f: flying and f == "FLYING", room=NS(sector_type=here), inventory=inv)

    to = lambda s, flags=(): NS(sector_type=s, flags=list(flags))  # noqa: E731
    assert movement_cost(ch(S.CITY), to(S.MOUNTAIN)) == (2 + 6) // 2  # type: ignore[arg-type]
    assert movement_cost(ch(S.CITY, flying=True), to(S.INSIDE, ["INDOORS"])) == 3  # type: ignore[arg-type]
    assert movement_cost(ch(S.WATER_NOSWIM, boat=True), to(S.WATER_NOSWIM)) == 1  # type: ignore[arg-type]


def test_movement_cost_nuovi_settori() -> None:
    """I nuovi settori hanno un costo (nuvola come l'aria) e `MOVEMENT_LOSS` copre ogni `SectorType`."""
    from pachimud.command.movement import MOVEMENT_LOSS
    from pachimud.zone.room.enums import SectorType as S

    assert len(MOVEMENT_LOSS) == len(S)
    assert [S.CLOUD, S.TUNDRA, S.FORTRESS, S.ICE_WATER, S.BEACH, S.JUNGLE] == [13, 14, 15, 16, 17, 18]
    assert MOVEMENT_LOSS[S.CLOUD] == MOVEMENT_LOSS[S.FLYING]


def test_cloud_fall() -> None:
    """Senza volo la nuvola fa cadere nella stanza sotto; col volo no."""
    from types import SimpleNamespace as NS

    from pachimud.command.movement import cloud_fall
    from pachimud.zone.room.enums import Direction, SectorType as S

    def make(flying: bool) -> Any:
        log: list[str] = []
        below = NS(sector_type=S.FIELD)
        room = NS(sector_type=S.CLOUD, exits={Direction.DOWN: NS(target_room=below, target_vnum=7)})
        ch = NS(mounted_on=None, room=room, is_affected=lambda f: flying, t=lambda k, **_: k, message=log.append,
                move_to_room=lambda v: log.append(f"move{v}"), take_damage=lambda n: log.append(f"dmg{3 <= n <= 18}"))
        return ch, log

    ch, log = make(False)
    cloud_fall(ch)
    assert log[1:] == ["move7", "commands.movement.move.fall.landed", "dmgTrue"]
    ch, log = make(True)
    cloud_fall(ch)
    assert log == []
