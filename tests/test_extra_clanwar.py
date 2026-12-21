"""Estensione `pachimud.extras.clanwar`: impostazioni, dichiarazione, risposta, inizio, punti nelle due modalita', fine, tabella e migrazione; spenta, niente."""

import asyncio
import importlib
import sqlite3
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from fakes import NS
from typing import Any, cast

import pytest
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from pachimud import registries
from pachimud.character.character import Character
from pachimud.database import migrate
from pachimud.database.base import Base
from pachimud.extras import clanwar as extension_module
from pachimud.extras.clanwar import service as war
from pachimud.extras.clanwar.settings import Settings

T0 = datetime(2026, 12, 14, 12, 0, tzinfo=UTC)


def run(coro: Any) -> Any:
    return asyncio.run(coro)


@pytest.fixture(autouse=True)
def extension() -> Iterator[None]:
    """L'estensione accesa per il test; a fine test i registri tornano come prima e le guerre in memoria si svuotano."""
    snap = registries.snapshot()
    importlib.reload(importlib.import_module("pachimud.extras.clanwar.commands"))
    extension_module.register()
    yield
    registries.restore(snap)
    war.WARS.clear()


def _pg(world: Any, room: Any, name: str, tag: str, military: int = 10) -> Character:
    pl = type("Pl", (), {"language": "en", "t": lambda s, k, **a: k + "".join(f" {v}" for v in a.values()), "send_message": lambda s, m: None,
                         "tell": lambda s, *lines: None})()
    c = Character(srv=world, name=name, hit_points_current=5, hit_points_max=10, player=cast(Any, pl))
    c.room, c.clan_id, c.clan_military = room, tag, military
    world.pcs[name] = NS(character=c)
    return c


@pytest.fixture
def world(fake_world: Any, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """Un mondo con due clan (`aa`: Ada del Cerchio e Bo; `bb`: Cy del Cerchio e Di) e le scritture sul DB annotate."""
    w, room, _ = fake_world
    w.pcs, w.cfg, w.start_room = {}, NS(extension_settings={}), 1
    w.i18n = NS(t=lambda k, **a: k + "".join(f" {v}" for v in a.values()))
    saved: list[tuple[str, int]] = []

    async def save(srv: Any, war_: Any, ended: bool = False) -> None:
        war_.id = war_.id or len(saved) + 1
        saved.append((war_.state, war_.score.get(war_.host, 0)))

    async def never(*a: Any) -> bool:
        return False

    monkeypatch.setattr(war, "_save", save)
    monkeypatch.setattr(war, "recently_ended", never)
    monkeypatch.setattr(war, "_spawn", lambda coro: run(coro))
    monkeypatch.setattr(war, "now", lambda: T0)
    rewards: list[tuple[str, int]] = []

    async def reward(srv: Any, tag: str, delta: int, note: str) -> None:
        rewards.append((tag, delta))

    monkeypatch.setattr(war, "_reward", reward)
    pg = {n: _pg(w, room, n, t, m) for n, t, m in (("Ada", "aa", 1), ("Bo", "aa", 10), ("Cy", "bb", 2), ("Di", "bb", 10))}
    return {"world": w, "pg": pg, "saved": saved, "rewards": rewards, "mp": monkeypatch}


def _active(w: dict[str, Any], hours: int = 48) -> Any:
    ada, cy = w["pg"]["Ada"], w["pg"]["Cy"]
    assert run(war.propose(ada, "bb", hours)) is None
    assert run(war.answer(cy, True)) is None
    war_ = war.WARS[0]
    w["mp"].setattr(war, "now", lambda: T0 + timedelta(hours=hours, seconds=1))
    war.update(w["world"])
    assert war_.state == "active"
    return war_


def test_impostazioni_di_serie_e_campi_sconosciuti() -> None:
    s = Settings()
    assert (s.mode, s.accept_hours, s.start_hours, s.start_tolerance, s.duration_hours, s.glory_win, s.glory_loss, s.cooldown_hours) == ("pk", 24, 48, 4, 24, 20, 10, 72)
    with pytest.raises(ValidationError):
        Settings.model_validate({"mode": "altro"})
    with pytest.raises(ValidationError):
        Settings.model_validate({"colore": 1})


def test_le_soglie_del_signore_della_guerra_vengono_dalla_tabella() -> None:
    """Punteggio e uccisioni per l'obiettivo SIGNORE DELLA GUERRA stanno in `tables/clanwar.yaml`, non nel servizio."""
    assert (war.balance.warlord_total, war.balance.warlord_single) == (800, 20)


def test_la_dichiarazione_vuole_il_cerchio_di_guerra_un_altro_clan_e_ore_valide(world: dict[str, Any]) -> None:
    pg = world["pg"]
    assert run(war.propose(pg["Bo"], "bb", 48)) == "level"
    assert run(war.propose(pg["Ada"], "aa", 48)) == "self"
    assert run(war.propose(pg["Ada"], "bb", 53)) == "hours"
    assert run(war.propose(pg["Ada"], "bb", 43)) == "hours"
    assert run(war.propose(pg["Ada"], "bb", 52)) is None
    assert run(war.propose(pg["Cy"], "aa", 48)) == "busy"


def test_pausa_dopo_una_guerra(world: dict[str, Any]) -> None:
    async def yes(*a: Any) -> bool:
        return True

    world["mp"].setattr(war, "recently_ended", yes)
    assert run(war.propose(world["pg"]["Ada"], "bb", 48)) == "cooldown" and war.WARS == []


def test_rifiuto_e_scadenza_tolgono_la_dichiarazione(world: dict[str, Any]) -> None:
    pg = world["pg"]
    assert run(war.propose(pg["Ada"], "bb", 48)) is None
    assert run(war.answer(pg["Di"], True)) == "level"
    assert run(war.answer(pg["Ada"], True)) == "no_offer"
    assert run(war.answer(pg["Cy"], False)) is None and war.WARS == []
    assert run(war.propose(pg["Ada"], "bb", 48)) is None
    world["mp"].setattr(war, "now", lambda: T0 + timedelta(hours=25))
    war.update(world["world"])
    assert war.WARS == [] and world["saved"][-1][0] == "expired"


def test_accettata_comincia_all_ora_e_finisce_dopo_la_durata(world: dict[str, Any]) -> None:
    w = _active(world)
    assert war.allows_pvp(world["pg"]["Ada"], world["pg"]["Cy"]) and not war.allows_pvp(world["pg"]["Ada"], world["pg"]["Bo"])
    world["mp"].setattr(war, "now", lambda: w.end_at + timedelta(seconds=1))
    war.update(world["world"])
    assert war.WARS == [] and w.state == "ended"


def test_prima_dell_inizio_niente_pkill(world: dict[str, Any]) -> None:
    pg = world["pg"]
    assert run(war.propose(pg["Ada"], "bb", 48)) is None
    assert run(war.answer(pg["Cy"], True)) is None
    assert war.WARS[0].state == "scheduled" and not war.allows_pvp(pg["Ada"], pg["Cy"])


def test_in_modalita_pk_la_morte_e_normale_e_il_punto_si_conta_all_evento(world: dict[str, Any]) -> None:
    w = _active(world)
    ada, cy = world["pg"]["Ada"], world["pg"]["Cy"]
    assert war.saver(cy, ada) is False and cy.hit_points_current == 5
    war.on_death(cy, ada)
    assert w.score == {"aa": 1, "bb": 0}


def test_in_modalita_safe_chi_muore_torna_alla_stanza_iniziale_a_pf_pieni(world: dict[str, Any]) -> None:
    world["world"].cfg.extension_settings = {"clanwar": {"mode": "safe"}}
    w = _active(world)
    ada, cy = world["pg"]["Ada"], world["pg"]["Cy"]
    moved: list[int] = []
    world["mp"].setattr(Character, "move_to_room", lambda self, vnum, *a: moved.append(vnum))
    war.on_death(cy, ada)
    assert w.score == {"aa": 0, "bb": 0}  # in safe la morte non passa dall'evento
    assert war.saver(cy, ada) is True and cy.hit_points_current == 10 and moved == [1] and w.score == {"aa": 1, "bb": 0}


def test_morte_di_chi_non_e_in_guerra_o_dello_stesso_clan_non_vale(world: dict[str, Any]) -> None:
    w = _active(world)
    ada, bo = world["pg"]["Ada"], world["pg"]["Bo"]
    war.on_death(bo, ada)
    war.on_death(ada, None)
    war.on_death(world["pg"]["Cy"], NS())
    assert w.score == {"aa": 0, "bb": 0}


def test_fine_vince_chi_ha_piu_punti_gloria_e_pareggio(world: dict[str, Any]) -> None:
    w = _active(world)
    w.score = {"aa": 3, "bb": 1}
    war.finish(world["world"], w)
    assert sorted(world["rewards"]) == [("aa", 20), ("bb", -10)]
    world["rewards"].clear()
    w2 = war.War(9, "aa", "bb", "active", T0, T0, T0, {"aa": 2, "bb": 2})
    war.finish(world["world"], w2)
    assert sorted(world["rewards"]) == [("aa", 0), ("bb", 0)]


def test_promemoria_al_login_e_riga_di_stato(world: dict[str, Any]) -> None:
    pg = world["pg"]
    assert war.stats_line(pg["Ada"]) is None
    assert run(war.propose(pg["Ada"], "bb", 48)) is None
    assert war.stats_line(pg["Ada"])[0] == "status_offer"  # type: ignore[index]
    war.remind(pg["Cy"])  # non solleva nulla


def test_pacchetto_gmcp_clan_war(world: dict[str, Any]) -> None:
    pg = world["pg"]
    assert war.gmcp_info(NS(character=pg["Ada"])) == {"in_corso": 0, "stato": "nessuna", "clan": "aa", "avversario": "", "punti": 0, "punti_avversario": 0, "minuti": 0}
    assert run(war.propose(pg["Ada"], "bb", 48)) is None
    offer = war.gmcp_info(NS(character=pg["Cy"]))
    assert offer["stato"] == "offerta" and offer["clan"] == "BB" and offer["avversario"] == "AA" and offer["in_corso"] == 0 and offer["minuti"] == 48 * 60


@pytest.fixture
def db() -> Any:
    """Un DB in memoria con la tabella delle guerre."""
    engine = create_async_engine("sqlite+aiosqlite://")
    factory = async_sessionmaker(engine, expire_on_commit=False)

    async def setup() -> None:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

    run(setup())
    from contextlib import asynccontextmanager

    @asynccontextmanager
    async def get_session():
        async with factory() as session:
            yield session

    return NS(get_session=get_session, cfg=NS(extension_settings={}))


def test_le_guerre_vive_si_scrivono_e_si_ricaricano_all_avvio(db: Any) -> None:
    w = war.War(0, "aa", "bb", "active", T0, T0, T0 + timedelta(hours=24), {"aa": 2, "bb": 1})
    run(war._save(db, w))
    assert w.id == 1
    w.score["aa"] = 3
    w.kills["Ada"] = 3
    run(war._save(db, w))
    war.WARS.clear()
    run(war.load_wars(db))
    assert [(x.id, x.state, x.score, x.kills) for x in war.WARS] == [(1, "active", {"aa": 3, "bb": 1}, {"Ada": 3})]
    ended = war.War(0, "aa", "bb", "ended", T0, T0, T0)
    run(war._save(db, ended, ended=True))
    war.WARS.clear()
    run(war.load_wars(db))
    assert len(war.WARS) == 1


def test_pausa_letta_dal_db(db: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(war, "now", lambda: T0)
    run(war._save(db, war.War(0, "aa", "bb", "ended", T0, T0, T0), ended=True))
    assert run(war.recently_ended(db, "bb", "aa", Settings())) is True
    monkeypatch.setattr(war, "now", lambda: T0 + timedelta(hours=73))
    assert run(war.recently_ended(db, "bb", "aa", Settings())) is False
    assert run(war.recently_ended(db, "aa", "cc", Settings())) is False


def test_migrazione_e_modelli_danno_le_stesse_colonne(tmp_path: Path) -> None:
    from alembic import command

    init_url, chain_url = (f"sqlite+aiosqlite:///{tmp_path / n}.db" for n in ("init", "chain"))
    migrate.init(init_url)
    command.upgrade(migrate.alembic_config(chain_url), "head")

    def cols(url: str) -> list[tuple[str, bool]]:
        con = sqlite3.connect(url.removeprefix("sqlite+aiosqlite:///"))
        return sorted((c[1], not c[3]) for c in con.execute("pragma table_info(clan_war)"))

    assert cols(init_url) == cols(chain_url) and len(cols(init_url)) == 11


def test_la_migrazione_aggiunge_kills_a_una_tabella_vecchia(tmp_path: Path) -> None:
    from alembic import command

    url = f"sqlite+aiosqlite:///{tmp_path / 'old.db'}"
    cfg = migrate.alembic_config(url)
    command.upgrade(cfg, "d1a6b2c4e8f3")
    con = sqlite3.connect(tmp_path / "old.db")
    con.execute("drop table clan_war")  # `upgrade` crea le tabelle mancanti dopo la catena: la rifaccio com'era prima della colonna
    con.execute("create table clan_war (id integer primary key, host varchar not null)")
    con.execute("insert into clan_war (id, host) values (1, 'aa')")
    con.commit()
    command.upgrade(cfg, "head")
    assert con.execute("select kills from clan_war").fetchall() == [("{}",)]
    command.downgrade(cfg, "d1a6b2c4e8f3")
    assert "kills" not in [c[1] for c in con.execute("pragma table_info(clan_war)")]


def test_le_parole_del_pacchetto_gmcp_vengono_dalla_tabella(world: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    """`Clan.War.stato` legge le parole da `tables/clanwar.yaml` (`gmcp_states`): chi le cambia nel suo mondo cambia il pacchetto."""
    balance = war.balance  # quella del servizio: altri test ricaricano i moduli dell'estensione
    assert set(balance.gmcp_states) == {"none", "offer", "scheduled", "active"}
    monkeypatch.setitem(balance.gmcp_states, "none", "none")
    assert war.gmcp_info(NS(character=world["pg"]["Ada"]))["stato"] == "none"
