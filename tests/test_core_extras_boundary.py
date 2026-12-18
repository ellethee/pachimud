"""Il nucleo non importa `pachimud.extras`; le tabelle `ext_*` seguono le estensioni accese (`model_module`)."""

import ast
import importlib
import sqlite3
import subprocess
import sys
from pathlib import Path


from pachimud.database import migrate

SRC = Path(__file__).parent.parent / "src" / "pachimud"
EXT = ("runes", "necromancer", "invasion", "market", "bounty", "challenge", "favor", "dragonlore", "casino")


def test_nucleo_non_importa_extras_ne_packs() -> None:
    """Nessun modulo fuori da `extras/` e `packs/` ha un `import`/`from` di `pachimud.extras` o `pachimud.packs` (le stringhe nei docstring non contano)."""
    bad: list[str] = []
    for path in SRC.rglob("*.py"):
        if path.relative_to(SRC).parts[0] in ("extras", "packs"):
            continue
        for node in ast.walk(ast.parse(path.read_text())):
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module or ""] if isinstance(node, ast.ImportFrom) else []
            if any(n.split(".")[:2] in (["pachimud", "extras"], ["pachimud", "packs"]) for n in names):
                bad.append(f"{path.relative_to(SRC)}:{getattr(node, 'lineno', 0)}")
    assert not bad, bad


def _schema(url: str) -> dict[str, list[tuple[str, bool]]]:
    """Tabelle `ext_*` di un DB SQLite con colonne (nome, nullable)."""
    con = sqlite3.connect(url.removeprefix("sqlite+aiosqlite:///"))
    names = [r[0] for r in con.execute("select name from sqlite_master where type='table' and name like 'ext\\_%' escape '\\'")]
    return {t: sorted((c[1], not c[3]) for c in con.execute(f"pragma table_info({t})")) for t in names}


def test_init_con_estensioni_accese_come_la_catena_alembic(tmp_path: Path) -> None:
    """`db init` con le estensioni con tabella accese crea le stesse `ext_*` di `alembic upgrade head`.

    In un processo a parte: gli altri test spengono le estensioni con `unregister_module`, che toglie le `ext_*` da `Base.metadata` e un
    nuovo `register()` non le rimette."""
    code = (
        "import importlib, sys\n"
        "from alembic import command\n"
        "from pachimud.database import migrate\n"
        f"for n in {EXT!r}: importlib.import_module(f'pachimud.extras.{{n}}').register()\n"
        "migrate.init(f'sqlite+aiosqlite:///{sys.argv[1]}/init.db')\n"
        "command.upgrade(migrate.alembic_config(f'sqlite+aiosqlite:///{sys.argv[1]}/chain.db'), 'head')\n"
    )
    subprocess.run([sys.executable, "-c", code, str(tmp_path)], check=True, capture_output=True)
    init_url, chain_url = (f"sqlite+aiosqlite:///{tmp_path / n}.db" for n in ("init", "chain"))
    assert sorted(_schema(init_url)) == sorted(f"ext_{n}" for n in EXT)
    assert _schema(init_url) == _schema(chain_url)


def test_init_con_estensioni_spente_non_crea_ext(tmp_path: Path) -> None:
    """Senza estensioni caricate `db init` crea solo il nucleo (in un processo a parte: i test precedenti hanno gia' registrato le tabelle)."""
    path = tmp_path / "off.db"
    code = "import sys; from pachimud.database import migrate; migrate.init(f'sqlite+aiosqlite:///{sys.argv[1]}')"
    subprocess.run([sys.executable, "-c", code, str(path)], check=True, capture_output=True)
    assert _schema(f"sqlite+aiosqlite:///{path}") == {}
    assert sqlite3.connect(path).execute("select count(*) from sqlite_master where name='player_character'").fetchone() == (1,)


def test_upgrade_con_estensione_accesa_ha_la_sua_tabella(tmp_path: Path) -> None:
    """`upgrade` con `runes` accesa lascia `ext_runes` (la catena la crea, poi `create_all` controlla le mancanti)."""
    importlib.import_module("pachimud.extras.runes").register()
    url = f"sqlite+aiosqlite:///{tmp_path / 'u.db'}"
    migrate.upgrade(url)
    assert "ext_runes" in _schema(url)
