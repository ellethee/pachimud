"""Fixture condivise dai test."""

import asyncio
import itertools
import socket
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import yaml
from sqlalchemy.ext.asyncio import AsyncEngine

import testdb

from pachimud.zone.room.room import VOID_ROOM

from pachimud.object.object import Object
from pachimud.object.schema.loader_object import GenericProto


@pytest.fixture(autouse=True)
def _close_async_engines(monkeypatch: pytest.MonkeyPatch):
    """Chiude a fine test gli `AsyncEngine` che il test non ha chiuso: i loro thread di `aiosqlite` restavano vivi, e quando la
    connessione veniva raccolta davanti a un loop gia' chiuso comparivano gli avvisi `Event loop is closed` (attribuiti a un test a caso)."""
    engines: list[AsyncEngine] = []
    original = AsyncEngine.__init__

    def tracked(self: AsyncEngine, *args: Any, **kwargs: Any) -> None:
        original(self, *args, **kwargs)
        engines.append(self)

    monkeypatch.setattr(AsyncEngine, "__init__", tracked)
    yield
    for engine in engines:
        try:
            asyncio.run(engine.dispose())
        except RuntimeError:  # un test async con il loop ancora in corsa: lo chiude il suo codice
            pass


@pytest.fixture(autouse=True)
def _no_global_weather():
    """Il meteo e' globale: un test che avvia un server lo imposta con l'ora vera e i test dopo vedrebbero buio o luce a seconda
    dell'ora in cui girano. Ogni test parte (e finisce) senza meteo."""
    from pachimud.weather import set_weather

    set_weather(None)
    yield
    set_weather(None)


@pytest.fixture(autouse=True)
def _default_text_language():
    """La lingua predefinita dei testi per lingua e' globale e la imposta il server: ogni test parte da quella di serie."""
    from pachimud.common.helpers.local_text import LocalText

    LocalText.default_language = "it"
    yield
    LocalText.default_language = "it"


@pytest.fixture(autouse=True)
def _packaged_tables():
    """I cataloghi di `tables/` sono globali: un test che avvia un server (o applica uno strato) li lascia con i suoi strati. Prima e dopo
    ogni test sono quelli di serie: il nucleo e il pacchetto `classic` (che porta, per esempio, `skill_apply`)."""
    from pachimud.config import tables
    from pachimud.packs.classic import definitions_path

    roots = [tables.PACKAGED_DEFINITIONS, *definitions_path]
    if tables.current_roots() != roots:
        tables.apply_tables(roots)
    yield
    if tables.current_roots() != roots:
        tables.apply_tables(roots)


@pytest.fixture(autouse=True)
def _isolated_global_state():
    """Registro dei comandi e logging sono globali: un test che li cambia (`reload_commands`, `apply_logging_config`, comandi di
    prova) non deve far fallire i test che girano dopo. Prima e dopo ogni test se ne salva e ripristina lo stato."""
    import logging
    import sys

    from pachimud.command import discover_commands
    from pachimud.command.registry import COMMANDS, GROUPS

    discover_commands()  # tutti i moduli importati: lo stato salvato e' completo
    modules = {n: dict(m.__dict__) for n, m in sys.modules.items() if n.startswith("pachimud.command") and m is not None}
    commands, groups = dict(COMMANDS), {k: (d, list(c)) for k, (d, c) in GROUPS.items()}
    root = logging.getLogger()
    root_state = (root.level, list(root.handlers))
    loggers = {n: (lg.level, lg.propagate, lg.disabled, list(lg.handlers)) for n, lg in logging.root.manager.loggerDict.items()
               if isinstance(lg, logging.Logger)}
    yield
    for name, namespace in modules.items():  # `reload_commands` riesegue i moduli: si rimettono quelli di prima
        module = sys.modules.get(name)
        if module is not None and module.__dict__ != namespace:
            module.__dict__.clear()
            module.__dict__.update(namespace)
    COMMANDS.clear()
    COMMANDS.update(commands)
    GROUPS.clear()
    GROUPS.update(groups)
    root.setLevel(root_state[0])
    root.handlers[:] = root_state[1]
    for name, lg in list(logging.root.manager.loggerDict.items()):
        if isinstance(lg, logging.Logger):
            level, propagate, disabled, handlers = loggers.get(name, (logging.NOTSET, True, False, []))
            lg.setLevel(level)
            lg.propagate, lg.disabled = propagate, disabled
            lg.handlers[:] = handlers


@pytest.fixture
def make_object() -> Callable[..., Object]:
    """Crea un `Object` generico (`TRASH`); gli argomenti sono i campi del prototipo (`vnum`, `weight`...)."""

    def make(**fields) -> Object:
        base = {"vnum": 1, "keywords": "x", "short_description": "x", "long_description": "x", "wear_flags": ["TAKE"]}
        return Object(GenericProto(object_type="TRASH", **{**base, **fields}))

    return make


@pytest.fixture
def fake_world():
    """`(mondo, stanza 1, stanza 2)` senza server: stanze minime che registrano chi entra e chi esce."""
    from fakes import NS as SimpleNamespace
    from fakes import races, stock_skills

    def make(vnum: int):
        room = SimpleNamespace(vnum=vnum, is_void=False, characters_present=[], objects_present=[], echo=lambda *a, **k: None)

        def enter(critter, direction=None):
            if critter in room.characters_present:
                return None
            critter.room = room  # lo aggiunge a `characters_present`
            return room

        room.enter = enter
        return room

    rooms = {1: make(1), 2: make(2)}
    world = SimpleNamespace(room=lambda vnum: rooms.get(vnum, VOID_ROOM), start_room=2, race_manager=SimpleNamespace(races=races()),
                             skill_manager=SimpleNamespace(skills=stock_skills()))
    return world, rooms[1], rooms[2]


_PACKAGED_CLASSES: dict = {}


@pytest.fixture(autouse=True)
def _real_classes_for_stub_characters(monkeypatch: pytest.MonkeyPatch):
    """I personaggi dei test nascono con `class_levels` ma senza `class_defs` (li riempie `ensure_body` col server vero): le capacita'
    delle classi (`abilities`, `cast_order`) si leggono da li', quindi si collegano le classi di serie come farebbe il server."""
    from pachimud.character.character import Character
    from pachimud.character.classes.base_class import BaseClass
    from fakes import stock_class_files

    if not _PACKAGED_CLASSES:
        _PACKAGED_CLASSES.update({cid: BaseClass.load_from_yaml(p) for cid, p in stock_class_files().items()})
    original = Character.__init__

    def init(self, *args, **kwargs) -> None:  # noqa: ANN002, ANN003
        original(self, *args, **kwargs)
        if not self.class_defs:
            self.class_defs = {c: _PACKAGED_CLASSES[c] for c in self.class_levels if c in _PACKAGED_CLASSES}

    monkeypatch.setattr(Character, "__init__", init)


@pytest.fixture
def stock_classes(_real_classes_for_stub_characters: None) -> dict:
    """Le classi di serie per id: per le creature finte (o i livelli cambiati dopo la creazione) che devono avere le regole della
    classe (`class_defs`)."""
    return _PACKAGED_CLASSES


REPO = Path(__file__).parent.parent


def free_port() -> int:
    """Una porta TCP libera su localhost."""
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@pytest.fixture
def make_cfg(tmp_path: Path) -> Callable[..., Path]:
    """Scrive in `tmp_path` una config derivata da `pachimud.yaml.example` (SQLite di prova, porta libera, definizioni di serie,
    nessun `pachimud.yaml` locale necessario) e ne restituisce il percorso; gli argomenti sono chiavi che sovrascrivono."""

    def make(**overrides) -> Path:
        cfg = yaml.safe_load((REPO / "pachimud.yaml.example").read_text())
        cfg.update({"database_url": f"sqlite+aiosqlite:///{tmp_path / 'test.db'}", "definition_path": str(REPO / "definitions"),
                    "port": free_port()}, **overrides)
        path = tmp_path / "pachimud-test.yaml"
        path.write_text(yaml.safe_dump(cfg, allow_unicode=True))
        return path

    return make


@pytest.fixture
def cfg_path(make_cfg: Callable[..., Path]) -> Path:
    """Config di prova di serie (vedi `make_cfg`)."""
    return make_cfg()


def pytest_configure(config: pytest.Config) -> None:
    """Un `PACHIMUD_TEST_DATABASE_URL` sbagliato ferma tutto prima del primo test (i test svuotano quel database)."""
    if testdb.TEST_DATABASE_URL and (problem := testdb.url_problem(testdb.TEST_DATABASE_URL)):
        raise pytest.UsageError(problem)


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """Marca `postgres` ogni test che usa il database dei test (`empty_db`, `db_url`): con `PACHIMUD_TEST_DATABASE_URL` gira su
    PostgreSQL (`pytest -m postgres`)."""
    for item in items:
        if "empty_db" in getattr(item, "fixturenames", ()):
            item.add_marker(pytest.mark.postgres)


@pytest.fixture
def empty_db(tmp_path: Path) -> Callable[[], str]:
    """Ogni chiamata l'URL di un database vuoto: SQLite, un file nuovo in `tmp_path`; con `PACHIMUD_TEST_DATABASE_URL`, quel
    PostgreSQL svuotato (lo stesso URL: il database restituito prima non c'e' piu')."""
    count = itertools.count()
    return lambda: testdb.empty_database(tmp_path / f"db{next(count)}.db")


@pytest.fixture
def db_url(empty_db: Callable[[], str]) -> str:
    """L'URL di un database vuoto (vedi `empty_db`)."""
    return empty_db()
