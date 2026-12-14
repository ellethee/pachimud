"""Note, bacheche e posta: `write`, `read`/`remove`/`look` davanti a una bacheca, `mail`/`check`/`receive`."""

import asyncio
from contextlib import asynccontextmanager
from types import SimpleNamespace as NS
from typing import Any, cast

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

import pachimud.messages.models  # noqa: F401
from pachimud.character.character import Character
from pachimud.command import boards as boards_cmd
from pachimud.command import mail as mail_cmd_mod
from pachimud.command.explore import look_at
from pachimud.database.base import Base
from pachimud.messages import mail as mailbox
from pachimud.messages.boards import store
from pachimud.object.object import MAIL_VNUM, Object
from pachimud.object.schema.loader_object import BoardProto, GenericProto


def obj(kind: Any, **kw: Any) -> Object:
    return Object(GenericProto(vnum=kw.pop("vnum", 1), object_type=kind, keywords=kw.pop("keywords", "x"),
                               short_description=kw.pop("short", "una cosa"), long_description="l", **kw))


def board(**kw: Any) -> Object:
    return Object(BoardProto(vnum=3099, object_type="BOARD", keywords="bacheca", short_description="una bacheca",
                             long_description="l", **kw))


@pytest.fixture
def srv():
    """Un server finto con un DB SQLite in memoria (le tabelle dei messaggi)."""
    engine = create_async_engine("sqlite+aiosqlite://")
    asyncio.run(_create(engine))
    factory = async_sessionmaker(engine, expire_on_commit=False)

    @asynccontextmanager
    async def get_session():
        async with factory() as session:
            yield session

    rooms: dict[int, Any] = {}
    return NS(get_session=get_session, cfg=NS(server_name="Test"), rooms=rooms, room=lambda vnum: rooms[vnum])


async def _create(engine: Any) -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


def person(srv: Any, room: Any, name: str, texts: list[str | None] | None = None, **kw: Any) -> tuple[Character, list[str]]:
    said: list[str] = []
    asked = list(texts or [])

    async def edit_text(intro: str, max_length: int = 2048) -> str | None:
        return asked.pop(0) if asked else None

    pl = NS(language="en", t=lambda k, **a: " ".join([k, *(v for v in a.values() if isinstance(v, str) and v.startswith("commands."))]), send_message=said.append, tell=lambda *lines: said.extend(lines), edit_text=edit_text)
    c = Character(srv=cast(Any, srv), name=name, player=cast(Any, pl), **kw)
    c.room = room
    return c, said


@pytest.fixture
def room(srv: Any) -> Any:
    srv.rooms[1] = NS(vnum=1, is_void=False, characters_present=[], objects_present=[], echo=lambda *a, **k: None)
    return srv.rooms[1]


def test_write_nota_con_penna_e_si_legge(srv: Any, room: Any) -> None:
    c, said = person(srv, room, "Bo", ["Ciao mondo"])
    paper, pen = obj("NOTE", keywords="pergamena"), obj("PEN", keywords="penna")
    c.inventory.extend([paper, pen])
    asyncio.run(boards_cmd.write_cmd(c, "pergamena", "penna"))
    assert paper.text == "Ciao mondo" and paper.state["text"] == "Ciao mondo"
    asyncio.run(boards_cmd.write_cmd(c, "pergamena", "penna"))  # c'e' gia' scritto sopra
    assert said[-1] == "commands.boards.errors.already_written"
    look_at(c, paper)
    assert "Ciao mondo" in said
    asyncio.run(boards_cmd.write_cmd(c, "penna", "pergamena"))  # al contrario: la penna non e' un foglio
    assert said[-1].startswith("commands.boards.errors.not_pen")
    assert Object.from_json(paper.to_json(), lambda v: paper).text == "Ciao mondo"  # si salva con l'oggetto


def test_bacheca_scrivere_leggere_e_togliere(srv: Any, room: Any, monkeypatch: Any) -> None:
    room.objects_present.append(board())
    c, said = person(srv, room, "Bo", ["Il testo", "Un altro"])
    asyncio.run(boards_cmd.write_cmd(c))  # senza titolo
    assert said[-1] == "commands.boards.write.no_title"
    asyncio.run(boards_cmd.write_cmd(c, "Primo", "titolo"))
    asyncio.run(store(srv).ensure_loaded(srv))
    msgs = store(srv).messages("3099")
    assert [m.title for m in msgs] == ["Primo titolo"] and msgs[0].author == "Bo" and msgs[0].text == "Il testo"
    # davanti alla bacheca `read 1` e `look bacheca` sono suoi
    def cmd(name: str) -> Any:
        return NS(name=name)

    read, look = cmd("read"), cmd("look")
    assert boards_cmd.board_commands(c, read, ["1"]) and "Il testo" in said
    assert boards_cmd.board_commands(c, look, ["bacheca"]) and any("1 : " in s or s.startswith("1  :") for s in said)
    assert not boards_cmd.board_commands(c, look, ["spada"])  # un altro look passa oltre
    assert not boards_cmd.board_commands(c, cmd("remove"), ["1"])  # un mortale non toglie (e `remove` e' anche dell'equipaggiamento)
    monkeypatch.setattr(boards_cmd, "max_level", lambda ch: 60)

    async def remove() -> None:
        assert boards_cmd.board_commands(c, cmd("remove"), ["1"])
        await asyncio.sleep(0.05)  # il DB lo cancella un task a parte

    asyncio.run(remove())
    assert store(srv).messages("3099") == []
    store(srv).boards.clear()
    store(srv).loaded = False
    asyncio.run(store(srv).ensure_loaded(srv))
    assert store(srv).messages("3099") == []  # e' sparito anche dal DB


def test_carta_e_penna_in_mano_valgono_anche_davanti_a_una_bacheca(srv: Any, room: Any) -> None:
    room.objects_present.append(board())
    c, _ = person(srv, room, "Bo", ["Nota privata"])
    paper = obj("NOTE", keywords="pergamena")
    c.inventory.extend([paper, obj("PEN", keywords="penna")])
    asyncio.run(boards_cmd.write_cmd(c, "pergamena", "penna"))
    assert paper.text == "Nota privata"
    asyncio.run(store(srv).ensure_loaded(srv))
    assert store(srv).messages("3099") == []  # niente messaggio in bacheca: il testo e' sulla nota


def test_i_messaggi_della_bacheca_restano_nel_db(srv: Any, room: Any) -> None:
    async def go() -> list[str]:
        s = store(srv)
        await s.add(srv, "avvisi", "Bo", "T", "testo")
        s.boards.clear()
        s.loaded = False
        await s.ensure_loaded(srv)  # come dopo un riavvio
        return [m.text for m in s.messages("avvisi")]

    assert asyncio.run(go()) == ["testo"]


def test_bacheca_letta_dopo_un_errore_del_db_non_raddoppia_i_messaggi(srv: Any) -> None:
    """Se la prima lettura fallisce (il DB non risponde) e intanto qualcuno scrive, la lettura successiva non aggiunge una seconda
    copia del messaggio gia' in memoria."""
    working = srv.get_session
    calls = {"n": 0}

    def flaky() -> Any:
        calls["n"] += 1
        if calls["n"] == 1:
            raise OSError("DB giu'")
        return working()

    srv.get_session = flaky

    async def go() -> list[str]:
        s = store(srv)
        await s.ensure_loaded(srv)  # fallisce: si riprova al prossimo accesso
        await s.add(srv, "avvisi", "Bo", "T", "testo")
        await s.ensure_loaded(srv)
        return [m.text for m in s.messages("avvisi")]

    assert asyncio.run(go()) == ["testo"]


def test_posta_spedire_controllare_e_ritirare(srv: Any, room: Any, monkeypatch: Any) -> None:
    async def real_name(_: Any, name: str) -> str | None:
        return name.capitalize() if name.lower() == "alfa" else None

    saved: list[str] = []

    async def save_instance(self: Any) -> bool:
        saved.append(self.name)
        return True

    monkeypatch.setattr(mailbox, "real_name", real_name)
    monkeypatch.setattr(Character, "save_instance", save_instance)
    clerk = NS(postmaster=True, short_description="il postino")
    room.characters_present.append(clerk)
    bo, said = person(srv, room, "Bo", ["Una lettera"], class_levels={"warrior": 5}, gold=200)
    alfa, said_a = person(srv, room, "Alfa", class_levels={"warrior": 5})
    asyncio.run(mail_cmd_mod.mail_cmd(bo, "nessuno"))
    assert "commands.mail.speech.unknown" in said[-1]
    asyncio.run(mail_cmd_mod.mail_cmd(bo, "alfa"))
    assert bo.gold == 50  # 150 monete di francobollo
    asyncio.run(mail_cmd_mod.check_cmd(alfa))
    assert "commands.mail.speech.waiting" in said_a[-1]
    asyncio.run(mail_cmd_mod.receive_cmd(alfa))
    letter = alfa.inventory[0]
    assert letter.vnum == MAIL_VNUM and "Una lettera" in letter.text and "commands.mail.letter" in letter.text
    asyncio.run(mail_cmd_mod.receive_cmd(alfa))  # niente piu' posta
    assert "commands.mail.speech.none" in said_a[-1] and len(alfa.inventory) == 1
    poor, said_p = person(srv, room, "Pov", ["x"], class_levels={"warrior": 5}, gold=10)
    asyncio.run(mail_cmd_mod.mail_cmd(poor, "alfa"))
    assert "commands.mail.speech.no_money" in said_p[-1]
    room.characters_present.remove(clerk)
    asyncio.run(mail_cmd_mod.check_cmd(alfa))  # senza impiegato non si fa nulla
    assert said_a[-1] == "commands.mail.errors.not_here"


def test_posta_il_francobollo_si_paga_prima_di_aprire_l_editor(srv: Any, room: Any, monkeypatch: Any) -> None:
    """La posta toglie le monete prima di aprire l'editor e non rimborsa: mentre scrive il giocatore
    non puo' piu' perderle (un ladro, la morte) e la lettera parte sempre; se abbandona, il francobollo e' perso."""
    async def real_name(_: Any, name: str) -> str | None:
        return "Alfa"

    monkeypatch.setattr(mailbox, "real_name", real_name)
    room.characters_present.append(NS(postmaster=True, short_description="il postino"))
    bo, said = person(srv, room, "Bo", class_levels={"warrior": 5}, gold=200)
    in_editor: list[int] = []

    async def writing(intro: str, max_length: int = 2048) -> str | None:
        in_editor.append(bo.gold)
        return "Una lettera"

    bo.player.edit_text = writing  # type: ignore[union-attr]
    asyncio.run(mail_cmd_mod.mail_cmd(bo, "alfa"))
    assert in_editor == [50] and bo.gold == 50  # 200 - 150 gia' pagati quando si apre l'editor
    assert asyncio.run(mailbox.has_mail(srv, "alfa"))

    async def gives_up(intro: str, max_length: int = 2048) -> str | None:
        return None

    bo.gold = 200
    bo.player.edit_text = gives_up  # type: ignore[union-attr]
    asyncio.run(mail_cmd_mod.mail_cmd(bo, "alfa"))
    assert bo.gold == 50  # niente rimborso
