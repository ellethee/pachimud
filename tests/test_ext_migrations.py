"""Migrazioni `a1c5e7b3d902` (crea `ext_*` e copia) e `b7d2f4a8c613` (toglie le colonne), sul database dei test (SQLite, o PostgreSQL
con `PACHIMUD_TEST_DATABASE_URL`): dati identici, andata e ritorno."""

import sqlalchemy as sa
from alembic import command

from pachimud.database.migrate import alembic_config
from testdb import columns, insert_row, rows, run_on_db

OLD, COPY, DROP = "f4a8c2d6e1b9", "a1c5e7b3d902", "b7d2f4a8c613"
MARKET = {"points": 5, "prestige": 3, "best": 9, "stall": [{"vnum": 4}], "traded": 2, "kept": 0, "licence": None,
          "stats": {"collected": 1, "produced": 0, "bought": 0, "sold": 0}}
BOUNTY = {"hunters": [{"id": 1, "vnum": 7, "amount": 5000, "victim": "Ann"}], "cleared": 2}
DUEL = {"wins": 3, "losses": 1, "points": 30}


def _rows(url: str, sql: str) -> list[tuple]:
    return [tuple(r.values()) for r in rows(url, sql)]


def _tables(url: str) -> set[str]:
    return set(run_on_db(url, lambda conn: sa.inspect(conn).get_table_names()))


def test_copy_then_drop_then_back(db_url: str) -> None:
    cfg = alembic_config(db_url)
    command.upgrade(cfg, OLD)

    def seed(conn: sa.Connection) -> None:
        insert_row(conn, "account", id=1, username="u", password_hash="h", is_banned=False)
        insert_row(conn, "player_character", id=10, account_id=1, name="Ricco", runes=12, souls=4, scalps=7, scalp_fraction=0.25,
                   scalps_total=9, invasions_joined=3, market=MARKET, bounty=BOUNTY, duel=DUEL)
        insert_row(conn, "player_character", id=11, account_id=1, name="Povero")  # tutti i default: nessuna riga nelle tabelle ext_*

    run_on_db(db_url, seed)

    command.upgrade(cfg, COPY)
    assert _rows(db_url, "select character_id, runes from ext_runes") == [(10, 12)]
    assert _rows(db_url, "select character_id, souls from ext_necromancer") == [(10, 4)]
    assert _rows(db_url, "select character_id, scalps, scalp_fraction, scalps_total, invasions_joined from ext_invasion") == [(10, 7, 0.25, 9, 3)]
    for table, expected in (("ext_market", MARKET), ("ext_bounty", BOUNTY), ("ext_challenge", DUEL)):
        assert _rows(db_url, f"select character_id, data from {table}") == [(10, expected)]
    assert "runes" in run_on_db(db_url, lambda conn: columns(conn, "player_character"))  # restano fino alla migrazione successiva

    command.upgrade(cfg, DROP)
    gone = {"runes", "souls", "scalps", "scalp_fraction", "scalps_total", "invasions_joined", "market", "bounty", "duel"}
    assert not gone & run_on_db(db_url, lambda conn: columns(conn, "player_character"))
    assert _rows(db_url, "select count(*) from player_character") == [(2,)]

    command.downgrade(cfg, COPY)
    row = _rows(db_url, "select runes, souls, scalps, scalp_fraction, scalps_total, invasions_joined, market, bounty, duel "
                        "from player_character where id = 10")[0]
    assert row == (12, 4, 7, 0.25, 9, 3, MARKET, BOUNTY, DUEL)
    assert _rows(db_url, "select runes, market from player_character where id = 11") == [(0, {})]

    command.downgrade(cfg, OLD)
    assert not {n for n in _tables(db_url) if n.startswith("ext_")}
    assert _rows(db_url, "select runes from player_character where id = 10") == [(12,)]
