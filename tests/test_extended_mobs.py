"""Mob estesi: posizione di default, clan, mob rumoroso."""

from typing import Any

from test_mob_alive import mob, player, world  # noqa: F401 - `world` e' una fixture

from pachimud.character.enums import Position
from pachimud.fight import combat, hatred
from pachimud.mob import behavior
from pachimud.mob.mob import Mob
from pachimud.mob.schema.loader_mob import LoaderMob, MobNoise


def _proto(**extra: Any) -> LoaderMob:
    return LoaderMob(vnum=1, keywords="x", short_description="x", long_description="x", detailed_description="x", level=1, thac0=20,
                     armor_class=0, hp_dice="1d1+1", damage_dice="1d1+0", **extra)


def test_la_posizione_di_default_vale_alla_nascita_e_dopo_il_combattimento() -> None:
    assert Mob.from_proto(_proto()).position == Position.STANDING
    sleeper = Mob.from_proto(_proto(position="sleeping"))
    assert sleeper.position == Position.SLEEPING and sleeper.default_position == Position.SLEEPING
    sleeper.position = Position.FIGHTING
    combat.stop_fighting(sleeper)
    assert sleeper.position == Position.SLEEPING


def test_il_clan_e_un_testo_e_zero_lo_toglie() -> None:
    assert _proto(clan_id=2011).clan_id == "2011" and _proto(clan_id=0).clan_id is None and _proto().clan_id is None


def test_i_mob_dello_stesso_clan_non_si_attaccano_ne_si_odiano(world: Any) -> None:  # noqa: F811
    boss = mob(world, name="Capo", flags=["META_AGG"], race_id="dragon", clan_id="9")
    friend, other = mob(world, name="Amico", race_id="elf", clan_id="9"), mob(world, name="Altro", race_id="elf", clan_id="10")
    assert friend not in behavior.aggression_targets(boss) and other in behavior.aggression_targets(boss)
    assert not hatred.add_hated(boss, friend) and hatred.add_hated(boss, other)
    assert behavior.mob_friend(boss, friend) and not behavior.mob_friend(boss, other)


def test_il_mob_rumoroso_fa_sentire_vicino_e_lontano(world: Any, monkeypatch: Any) -> None:  # noqa: F811
    loud = mob(world, noise=MobNoise(near="Vicino!", far="Lontano!"))
    near, far = player(world, 1, name="A"), player(world, 2, name="B")
    monkeypatch.setattr(behavior, "randint", lambda lo, hi: 1)
    assert behavior.noise(loud)
    assert near.said == ["Vicino!"] and far.said == ["Lontano!"]
    monkeypatch.setattr(behavior, "randint", lambda lo, hi: 100)
    assert not behavior.noise(loud) and not behavior.noise(mob(world))
