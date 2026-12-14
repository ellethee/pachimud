"""F11.3, prestazioni: cache dei reset, età sfalsate e tetto dei reset, flag in cache, giri dei mob cooperativi."""

from types import SimpleNamespace as NS
from typing import Any

import pytest

from pachimud.config.schema.pachimud import MobsConfig, PerformanceConfig
from pachimud.fight import combat
from pachimud.mob import behavior
from pachimud.zone.enums import ZoneResetMode
from pachimud.zone.manager import ZoneManager
from pachimud.zone.zone import Zone, ZoneResetMob


def test_i_flag_dei_mob_sono_in_cache_e_seguono_i_cambi() -> None:
    mob = NS(is_mob=True, flags=["stay-zone", "sentinel"])
    assert behavior._flags(mob) == {"STAY_ZONE", "SENTINEL"}
    assert behavior._flags(mob) is behavior._flags(mob)  # stesso oggetto: nessuna ricostruzione
    mob.flags.append("scavenger")  # un cambio di flag cambia la chiave della cache
    assert "SCAVENGER" in behavior._flags(mob)


def _manager(lifespan: int, count: int, cap: int) -> ZoneManager:
    """Un `ZoneManager` con `count` zone `ALWAYS` senza giocatori e il tetto di reset `cap`."""
    zm = ZoneManager(srv=NS(cfg=NS(performance=PerformanceConfig(max_zone_resets_per_minute=cap))))  # type: ignore[arg-type]
    zm.zones = {v: Zone(vnum=v, rooms={1: NS(characters_present=[])}, lifespan_minutes=lifespan,  # type: ignore[arg-type]
                        reset_mode=ZoneResetMode.ALWAYS) for v in range(count)}
    return zm


def test_le_zone_non_resettano_tutte_nello_stesso_minuto_e_c_e_un_tetto(monkeypatch: pytest.MonkeyPatch) -> None:
    done: list[int] = []
    monkeypatch.setattr(ZoneManager, "reset_zone", lambda self, zone, first=False: done.append(zone.vnum))
    zm = _manager(lifespan=4, count=8, cap=2)
    per_minute: list[int] = []
    for _ in range(12):
        before = len(done)
        zm.update_zones()
        per_minute.append(len(done) - before)
    assert max(per_minute) <= 2  # tetto
    assert set(done) == set(range(8))  # ogni zona e' stata resettata, anche quelle rimandate dal tetto
    assert per_minute[0] == 0  # eta' iniziali sfalsate: non partono tutte da 0 e non scadono insieme


async def test_il_ticker_cede_il_loop_fra_un_reset_e_l_altro(monkeypatch: pytest.MonkeyPatch) -> None:
    """F12.4: i reset del minuto (ognuno scandisce gli oggetti del mondo) non fermano i giocatori tutti insieme."""
    import asyncio

    from pachimud.server.tick import Ticker

    order: list[str] = []
    monkeypatch.setattr(ZoneManager, "reset_zone", lambda self, zone, first=False: order.append(f"reset {zone.vnum}"))
    zm = _manager(lifespan=1, count=3, cap=0)
    ticker = Ticker.__new__(Ticker)
    ticker.server = NS(zone_manager=zm)  # type: ignore[assignment]

    async def player() -> None:
        for _ in range(3):
            order.append("comando")
            await asyncio.sleep(0)

    await ticker.update_zones()  # il primo minuto invecchiano soltanto
    await asyncio.gather(ticker.update_zones(), player())
    assert order == ["reset 0", "comando", "reset 1", "comando", "reset 2", "comando"]


def test_senza_tetto_si_resetta_tutto(monkeypatch: pytest.MonkeyPatch) -> None:
    done: list[int] = []
    monkeypatch.setattr(ZoneManager, "reset_zone", lambda self, zone, first=False: done.append(zone.vnum))
    zm = _manager(lifespan=1, count=5, cap=0)
    zm.update_zones()
    zm.update_zones()
    assert sorted(done) == [0, 1, 2, 3, 4]


class _FakeMob:
    """Un mob che regge un riferimento debole (`zone.mobs` e' un `WeakValueDictionary`)."""

    def __init__(self, vnum: int, instance_id: int) -> None:
        self.vnum, self.instance_id, self.current_room_vnum, self.inventory, self.equipped = vnum, instance_id, None, [], {}

    def move_to_room(self, vnum: int) -> None:
        self.current_room_vnum = vnum


def _reset_world(mobs: dict[int, Any], made: list[int]) -> ZoneManager:
    """Un `ZoneManager` con le stanze 10 e 11 e un `mob_manager` finto che registra i mob creati in `made`."""

    class Mgr:
        def __init__(self) -> None:
            self.mobs = mobs

        def get_new_instance(self, vnum: int) -> Any:
            made.append(vnum)
            return _FakeMob(vnum, 100 + len(made))

    zm = ZoneManager(srv=NS(mob_manager=Mgr(), object_manager=NS(), pcs={}, cfg=NS()))  # type: ignore[arg-type]
    zm.rooms = {10: NS(objects_present=[]), 11: NS(objects_present=[])}  # type: ignore[assignment]
    return zm


def test_reset_zone_non_rilegge_i_yaml_se_sono_gia_caricati(monkeypatch: pytest.MonkeyPatch) -> None:
    zm = _reset_world({}, [])
    loads: list[int] = []

    def load(zone: Zone) -> None:
        loads.append(zone.vnum)
        zm.resets_loaded[zone.vnum] = id(zone)

    monkeypatch.setattr(ZoneManager, "load_zone_resets", lambda self, zone: load(zone))
    monkeypatch.setattr("pachimud.trigger.engine.zone_event", lambda *a, **k: None)
    zone = Zone(vnum=7)
    zm.reset_zone(zone)
    zm.reset_zone(zone)
    assert loads == [7]  # una sola lettura
    zm.reset_zone(Zone(vnum=7))  # una `Zone` ricreata da `load_zones` non ha i reset: si leggono
    assert loads == [7, 7]


def test_i_conteggi_dei_mob_sono_per_vnum_e_per_stanza(monkeypatch: pytest.MonkeyPatch) -> None:
    made: list[int] = []
    zm = _reset_world({1: NS(vnum=5, current_room_vnum=10, inventory=[], equipped={}), 2: NS(vnum=5, current_room_vnum=11, inventory=[], equipped={})}, made)
    monkeypatch.setattr("pachimud.trigger.engine.zone_event", lambda *a, **k: None)
    zone = Zone(vnum=3)
    zone.resets.mobs.extend([
        ZoneResetMob(mob_vnum=5, max_existing=3, room_vnum=10, room_limit=1),  # nella 10 ce n'e' gia' uno: no
        ZoneResetMob(mob_vnum=5, max_existing=3, room_vnum=11, room_limit=2),  # 2 nel mondo, 1 nella 11: si
        ZoneResetMob(mob_vnum=5, max_existing=3, room_vnum=11, room_limit=2),  # ora sono 3 nel mondo: no
    ])
    zm.resets_loaded[3] = id(zone)
    zm.reset_zone(zone)
    assert made == [5]


def test_il_giro_dei_mob_cede_il_loop_ogni_500(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("pachimud.fight.ranged.charge_tick", lambda srv: None)
    monkeypatch.setattr("pachimud.trigger.engine.world_random", lambda srv: None)
    monkeypatch.setattr("pachimud.trigger.engine.new_pulse", lambda: None)
    monkeypatch.setattr("pachimud.spec.pulse", lambda srv: None)
    monkeypatch.setattr("pachimud.fight.hatred.hatred_tick", lambda mob: None)
    mobs = {i: NS(is_dead=True, room=NS(is_void=True), player=None, fighting=None, name=str(i), flags=[], following=None)
            for i in range(1200)}
    srv = NS(mobs=mobs, pcs={}, linkdead={}, cfg=NS(mobs=MobsConfig()))
    # tre giri sui 1200 mob (vivi, odio, aggressivita'), due cessioni ciascuno
    assert sum(1 for _ in combat.mobile_steps(srv)) == 6  # type: ignore[arg-type]


def test_sleep_empty_zones_ferma_solo_i_mob_delle_zone_vuote(monkeypatch: pytest.MonkeyPatch) -> None:
    moved: list[str] = []
    monkeypatch.setattr(behavior, "wander", lambda mob: moved.append(mob.name) or False)
    monkeypatch.setattr(behavior, "scavenge", lambda mob: False)
    monkeypatch.setattr(behavior, "noise", lambda mob: False)
    monkeypatch.setattr(behavior, "is_free", lambda mob, room=None: True)
    monkeypatch.setattr("pachimud.trigger.engine.fire", lambda *a, **k: False)
    monkeypatch.setattr("pachimud.spec.run", lambda *a, **k: False)
    cfg = MobsConfig(sleep_empty_zones=True)

    def mob(name: str, zone: int) -> Any:
        room = NS(is_void=False, zone_id=zone, characters_present=[])
        return NS(name=name, is_dead=False, room=room, player=None, fighting=None, fired_triggers=set(), current_room_vnum=1)

    behavior._live(mob("sveglio", 1), cfg, frozenset({1}))
    behavior._live(mob("dorme", 2), cfg, frozenset({1}))
    behavior._live(mob("sempre", 2), MobsConfig(), None)  # default: vivono sempre
    assert moved == ["sveglio", "sempre"]


def test_il_round_di_combattimento_cede_il_loop(monkeypatch: pytest.MonkeyPatch) -> None:
    """F12.4: il round cede dopo `VIOLENCE_SLICE` secondi di lavoro (qui 0: prima di ogni creatura); `perform_violence` lo esaurisce."""
    monkeypatch.setattr(combat, "VIOLENCE_SLICE", 0.0)
    srv = NS(mobs={i: NS(fighting=None) for i in range(3)}, pcs={}, linkdead={})
    assert sum(1 for _ in combat.violence_steps(srv)) == 3  # type: ignore[arg-type]
    combat.perform_violence(srv)  # type: ignore[arg-type]
