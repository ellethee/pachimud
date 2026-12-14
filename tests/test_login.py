"""Flusso di login (`server/login.py`) con un giocatore finto che risponde a copione e un DB finto."""

import asyncio
from typing import Any, cast
from types import SimpleNamespace as NS

import pytest

from pachimud.server import login as login_module
from pachimud.account.models import Account
from pachimud.character.models import PlayerCharacter
from pachimud.server import login as login_mod
from pachimud.config.schema.pachimud import SecurityConfig
from pachimud.server.login import Login
from pachimud.server.security import Security


class FakePlayer:
    """Risponde alle domande con `answers` in ordine e registra cosa gli viene detto."""

    def __init__(self, answers: list[str | None]) -> None:
        self.answers, self.said, self.asked = list(answers), [], []
        self.language = None
        self.account = None
        self.ip = "203.0.113.9"
        self.server = NS(
            security=Security(SecurityConfig()),
            i18n=NS(languages=["en", "it"]),
            has_character=lambda name: name == "Busy",
            get_player_by_character=lambda name: NS(character=NS(name="Busy")) if name == "Busy" else None,
            wizlock=False,
            creating_names=set(),
            deleting_names=set(),
            cfg=NS(choose_attrs_priority=False),
            race_manager=NS(races={"human": NS(name="human", mob_only=False, race_id="human", description="Umani", class_max_level={}, class_choices=[], order=1)}),
            class_manager=NS(classes={"warrior": NS(name="warrior", class_id="warrior", index=2, abbreviation="Wa", variant=None, description="Guerra", attrs_priority=[])}),
        )

    def t(self, key: str, **kw) -> str:
        return f"{key}:{kw}" if kw else key

    def tell(self, *lines: str) -> None:
        self.said.extend(lines)

    async def ask(self, *prompt: str, secret: bool = False, strip: bool = True) -> str | None:
        self.asked.append((prompt, secret))
        return self.answers.pop(0) if self.answers else None

    def set_account(self, account) -> None:
        self.account = account
        self.language = account.language

    async def set_language(self, code: str) -> None:
        self.language = code
        cast(Any, self.account).language = code


class FakeAccount:
    def __init__(self, name: str = "ann", password: str = "secret1", banned: bool = False) -> None:
        self.username, self._pw, self.is_banned, self.characters, self.language = name, password, banned, [], None
        self.logins = 0

    async def touch_login(self) -> None:
        self.logins += 1

    async def check_password(self, password: str) -> bool:
        return password == self._pw

    async def set_password(self, password: str) -> None:
        self._pw = password


@pytest.fixture
def db(monkeypatch):
    """Un solo account `ann` (password `secret1`); registra creazioni."""
    state = NS(accounts={"ann": FakeAccount()}, created=[], deleted=[])

    async def get(name):
        return state.accounts.get(name)

    async def create(name, password, email=None):
        state.created.append(name)
        state.accounts[name] = FakeAccount(name, password)
        return state.accounts[name]

    async def taken(name):
        return name.lower() == "bob"

    async def delete(name, account):
        state.deleted.append(name)
        account.characters = [c for c in account.characters if c.name != name]

    monkeypatch.setattr(Account, "get_by_username", staticmethod(get))
    monkeypatch.setattr(Account, "create", staticmethod(create))
    monkeypatch.setattr(PlayerCharacter, "name_taken", staticmethod(taken))
    monkeypatch.setattr(PlayerCharacter, "delete_by_name", staticmethod(delete))
    return state


async def test_wrong_password_never_offers_account_creation(db) -> None:
    p = FakePlayer(["ann", "no", "no", "no"])
    assert await Login(p).authenticate() is None  # type: ignore[arg-type]
    assert db.created == [] and not any("create_confirm" in str(a) for a, _ in p.asked)
    assert p.said.count("login.password_invalid") == 3 and "login.too_many_tries" in p.said


async def test_passwords_are_asked_secretly(db) -> None:
    p = FakePlayer(["ann", "secret1"])
    assert await Login(p).authenticate() is db.accounts["ann"]  # type: ignore[arg-type]
    assert [secret for _, secret in p.asked] == [False, True]


async def test_new_account_needs_confirmation_matching_password_and_language(db) -> None:
    p = FakePlayer(["newbie", "n", "newbie", "y", "abc", "longenough", "other", "longenough", "longenough", "2"])
    account = await Login(p).authenticate()  # type: ignore[arg-type]
    assert account is db.accounts["newbie"] and db.created == ["newbie"]
    assert "login.password_short:{'minimum': 6}" in p.said and "login.password_mismatch" in p.said
    assert p.language == "it"


async def test_invalid_account_name_and_banned_account(db) -> None:
    db.accounts["bad"] = FakeAccount("bad", banned=True)
    p = FakePlayer(["1x", "x!", "bad"])
    assert await Login(p).authenticate() is None  # type: ignore[arg-type]
    assert p.said.count("login.account_invalid") == 2 and p.said[-1] == "login.account_banned"


async def test_menu_description_password_and_quit(db) -> None:
    account, char = db.accounts["ann"], NS(name="Zed", description="", save_to_db=None)

    async def save():
        char.saved = True

    char.save_to_db = save
    p = FakePlayer(["x", "2", "riga uno", "riga due", "@", "4", "secret1", "newpass1", "newpass1", "0"])
    p.server.linkdead, p.server.get_player_by_character = {"Zed": (char, 0)}, lambda name: None  # il personaggio e' ancora nel mondo
    assert await Login(p).menu(account, char) == "quit"  # type: ignore[arg-type]
    assert char.description == "riga uno\nriga due" and char.saved
    assert account._pw == "newpass1" and "login.menu_invalid" in p.said


async def test_menu_play_and_delete_need_confirmation(db) -> None:
    account = db.accounts["ann"]
    char = NS(name="Zed")
    account.characters = [char]
    assert await Login(FakePlayer(["c", "n", "1"])).menu(account, char) == "play"  # type: ignore[arg-type]
    assert db.deleted == []
    assert await Login(FakePlayer(["c", "y"])).menu(account, char) == "deleted"  # type: ignore[arg-type]
    assert db.deleted == ["Zed"]


async def test_a_character_waiting_for_delete_confirmation_cannot_enter_the_game(db) -> None:
    """Mentre una connessione aspetta la conferma della cancellazione, un'altra connessione dello stesso account non puo' farlo
    entrare in gioco (verrebbe cancellato dal database mentre gioca); finita la cancellazione (anche rifiutata) torna libero."""
    gate, waiting = asyncio.Event(), asyncio.Event()

    class Waiting(FakePlayer):
        async def ask(self, *prompt: str, secret: bool = False, strip: bool = True) -> str | None:
            if "delete_confirm" in str(prompt):  # alla domanda di conferma: aspetta che il test la lasci andare
                waiting.set()
                await gate.wait()
            return await super().ask(*prompt, secret=secret, strip=strip)

    account, char = db.accounts["ann"], NS(name="Zed")
    account.characters = [char]
    first, second = Waiting(["c", "n", "0"]), FakePlayer(["1", "0"])
    second.server = first.server
    task = asyncio.create_task(Login(first).menu(account, char))  # type: ignore[arg-type]
    await asyncio.wait_for(waiting.wait(), 5)
    assert first.server.deleting_names == {"zed"}
    assert await Login(second).menu(account, char) == "quit"  # type: ignore[arg-type]
    assert "login.delete_pending:{'character': 'Zed'}" in second.said
    gate.set()
    assert await task == "quit" and first.server.deleting_names == set() and db.deleted == []
    assert await Login(FakePlayer(["1"])).menu(account, char) == "play"  # type: ignore[arg-type]


async def test_character_name_rules(db) -> None:
    p = FakePlayer(["a1", "Bob", "toolongnamethatisnotallowed", None])
    assert await Login(p).create_character(db.accounts["ann"]) is None  # type: ignore[arg-type]
    assert "character.name_invalid" in p.said and "character.name_exists" in p.said


async def test_forbidden_names_are_refused_ignoring_case(db) -> None:
    """Nomi vietati: le voci di `tables/names.yaml` (intero, inizio, fine, pezzo) senza maiuscole."""
    from pachimud.character import creation

    assert creation.forbidden_name("ALL") and creation.forbidden_name("Self") and creation.forbidden_name("qualcuno")
    assert not creation.forbidden_name("Allan")  # `all` e' un nome intero, non un inizio
    p = FakePlayer(["All", "SELF", "Someone", None])
    assert await Login(p).create_character(db.accounts["ann"]) is None  # type: ignore[arg-type]
    assert p.said.count("character.name_forbidden") == 3


def test_forbidden_names_layer_adds_prefixes_suffixes_and_pieces(tmp_path) -> None:
    from pachimud.character.creation import forbidden_name
    from pachimud.config import tables
    from pachimud.config.paths import PACKAGED_DEFINITIONS
    from pachimud.content import validate_content

    (tmp_path / "tables").mkdir()
    (tmp_path / "tables" / "names.yaml").write_text("+forbidden: ['dio*', '*killer', '*merda*']\n-forbidden: [gruppo]\n", encoding="utf-8")
    tables.apply_tables([PACKAGED_DEFINITIONS, tmp_path])
    assert all(map(forbidden_name, ["Diomede", "Pkiller", "Tuamerdaccia", "All"])) and not forbidden_name("Gruppo")
    assert not forbidden_name("Adio") and not forbidden_name("Killerone")
    tables.apply_tables()
    assert not forbidden_name("Diomede") and forbidden_name("Gruppo")
    (tmp_path / "tables" / "names.yaml").write_text("forbidden: ['a*b', 'x y']\n", encoding="utf-8")
    issues = [i.code for i in validate_content([PACKAGED_DEFINITIONS, tmp_path], "en").issues if i.file and i.file.endswith("names.yaml")]
    assert issues.count("schema") == 2  # `*` solo ai bordi, solo lettere


async def test_a_name_being_created_is_reserved_until_the_creation_ends(db) -> None:
    """Due creazioni insieme: il nome scelto dalla prima e' prenotato (senza maiuscole) finche' non finisce, la seconda lo trova occupato;
    se la prima se ne va, il nome torna libero."""
    gate, waiting = asyncio.Event(), asyncio.Event()

    class Waiting(FakePlayer):
        async def ask(self, *prompt: str, secret: bool = False, strip: bool = True) -> str | None:
            if not self.answers:  # alla conferma del nome: aspetta finche' il test non la lascia andare
                waiting.set()
                await gate.wait()
            return await super().ask(*prompt, secret=secret, strip=strip)

    first, second = Waiting(["Zed"]), FakePlayer(["ZED", None])
    second.server = first.server
    task = asyncio.create_task(Login(first).create_character(db.accounts["ann"]))  # type: ignore[arg-type]
    await asyncio.wait_for(waiting.wait(), 5)
    assert first.server.creating_names == {"zed"}
    assert await Login(second).create_character(db.accounts["ann"]) is None  # type: ignore[arg-type]
    assert "character.name_exists" in second.said
    gate.set()
    assert await task is None and first.server.creating_names == set()


async def test_a_name_taken_when_saving_asks_the_name_again(db, monkeypatch) -> None:
    """Se il nome entra nel database da un'altra strada durante la creazione, il salvataggio da' IntegrityError: invece di cadere con un
    traceback si dice che il nome c'e' gia' e si sceglie di nuovo (con la conferma); razza, sesso e classe restano."""
    from sqlalchemy.exc import IntegrityError

    created: list[str] = []
    taken_now: set[str] = set()

    class Fake:
        def __init__(self, name: str) -> None:
            self.name = name

        async def save_to_db(self) -> bool:
            if self.name == "Zed":
                taken_now.add("Zed")  # un altro processo l'ha appena scritto
                raise IntegrityError("insert into player_character", {}, Exception("unique"))
            return True

    def create(**kw: Any) -> Fake:
        created.append(kw["name"])
        return Fake(kw["name"])

    async def taken(cls: Any, name: str) -> bool:
        return name in taken_now

    monkeypatch.setattr(login_mod.Character, "create", staticmethod(create))
    monkeypatch.setattr(login_mod.PlayerCharacter, "name_taken", classmethod(taken))
    p = FakePlayer(["Zed", "y", "1", "1", "1", "zoe", "y"])
    character = await Login(p).create_character(db.accounts["ann"])  # type: ignore[arg-type]
    assert character is not None and character.name == "Zoe" and created == ["Zed", "Zoe"]
    assert "character.name_exists" in p.said and p.server.creating_names == set()


async def test_an_integrity_error_that_is_not_the_name_is_reported_not_taken_for_a_name_clash(db, monkeypatch, caplog) -> None:
    """Un altro vincolo del database (una colonna obbligatoria di uno schema vecchio) non e' «nome gia' esistente»: prima il gioco
    lo diceva e richiedeva il nome all'infinito, nascondendo l'errore; ora lo scrive nel log e dice che la creazione e' fallita."""
    from sqlalchemy.exc import IntegrityError

    class Fake:
        name = "Zed"

        async def save_to_db(self) -> bool:
            raise IntegrityError("insert into player_character", {}, Exception("NOT NULL constraint failed: player_character.runes"))

    monkeypatch.setattr(login_mod.Character, "create", staticmethod(lambda **kw: Fake()))
    p = FakePlayer(["Zed", "y", "1", "1", "1"])
    assert await Login(p).create_character(db.accounts["ann"]) is None  # type: ignore[arg-type]
    assert "character.create_failed" in p.said and "character.name_exists" not in p.said
    assert any("db upgrade" in r.getMessage() for r in caplog.records) and p.server.creating_names == set()


async def test_picking_a_character_already_in_game_returns_the_live_one(db) -> None:
    account = db.accounts["ann"]
    account.characters = [NS(name="Busy")]
    live = await Login(FakePlayer(["1"])).select_character(account)  # type: ignore[arg-type]
    assert live is not None and live.name == "Busy"


async def test_cannot_delete_a_character_in_game(db) -> None:
    p = FakePlayer(["c", "y", "0"])
    char = NS(name="Busy", description="")
    assert await Login(p).menu(db.accounts["ann"], char) == "quit"  # type: ignore[arg-type]
    assert db.deleted == [] and "login.delete_playing:{'character': 'Busy'}" in p.said


async def test_back_returns_to_previous_step(db) -> None:
    # nome -> conferma "n" -> si riscrive il nome; poi `<` dalla razza torna alla conferma; fine per disconnessione
    p = FakePlayer(["Zed", "n", "Zedd", "y", "<", "n", "Zeb", None])
    assert await Login(p).create_character(db.accounts["ann"]) is None  # type: ignore[arg-type]
    asked = [str(a[0]) for a, _ in p.asked]
    assert asked.count("character.name_prompt") == 3 and asked.count("character.name_confirm:{'name': 'Zedd'}") == 2


async def test_back_from_first_step_raises_and_from_account_name_restarts(db) -> None:
    from pachimud.server.login import Back

    with pytest.raises(Back):
        await Login(FakePlayer(["<"])).create_character(db.accounts["ann"])  # type: ignore[arg-type]
    p = FakePlayer(["ann", "<", "ann", "secret1"])  # `<` alla password: si riscrive il nome
    assert await Login(p).authenticate() is db.accounts["ann"]  # type: ignore[arg-type]
    assert db.accounts["ann"].logins == 1


async def test_question_mark_shows_help_for_race_and_class(db) -> None:
    p = FakePlayer(["?", "1"])
    assert await Login(p).choose("k", ["Umano"], ["Versatile"]) == 0  # type: ignore[arg-type]
    assert "Umano: Versatile" in p.said


async def test_exit_zero_and_back_in_selection(db) -> None:
    from pachimud.server.login import Back

    account = db.accounts["ann"]
    account.characters = [NS(name="Zed")]
    assert await Login(FakePlayer(["0"])).select_character(account) is None  # type: ignore[arg-type]
    with pytest.raises(Back):
        await Login(FakePlayer(["<"])).select_character(account)  # type: ignore[arg-type]


async def test_menu_back_goes_to_character_selection(db) -> None:
    assert await Login(FakePlayer(["<"])).menu(db.accounts["ann"], NS(name="Zed")) == "back"  # type: ignore[arg-type]


async def test_disconnect_in_the_middle_returns_none(db) -> None:
    assert await Login(FakePlayer([])).run() is None  # type: ignore[arg-type]
    assert await Login(FakePlayer(["ann"])).run() is None  # type: ignore[arg-type]


def test_password_hashing_does_not_block_the_event_loop() -> None:
    """argon2 gira in un thread: mentre verifica, il loop continua a servire (un login non ferma gli altri giocatori)."""
    import asyncio

    from pachimud.account.models import Account
    from pachimud.account.security import hash_password

    account = Account(username="x", password_hash=hash_password("prova123"))
    ticks = 0

    async def heartbeat() -> None:
        nonlocal ticks
        while True:
            await asyncio.sleep(0.002)
            ticks += 1

    async def run() -> bool:
        beat = asyncio.create_task(heartbeat())
        ok = await account.check_password("prova123")
        beat.cancel()
        return ok

    assert asyncio.run(run()) is True
    assert ticks >= 3


def test_save_all_saves_connected_and_linkdead_characters() -> None:
    """All'arresto si salvano i personaggi collegati e quelli link dead, anche se uno fallisce."""
    import asyncio
    from types import SimpleNamespace

    from pachimud.server.pachimud_server import PachimudServer

    saved: list[str] = []

    class Ch:
        def __init__(self, name: str, fail: bool = False) -> None:
            self.name, self.fail = name, fail

        def close_session(self) -> None:
            pass

        async def save_to_db(self) -> None:
            if self.fail:
                raise RuntimeError("db giu'")
            saved.append(self.name)

    srv = SimpleNamespace(pcs={1: SimpleNamespace(character=Ch("A")), 2: SimpleNamespace(character=Ch("B", fail=True)), 3: SimpleNamespace(character=None)},
                          linkdead={"C": (Ch("C"), 0)}, cfg=SimpleNamespace(performance=SimpleNamespace(save_concurrency=2, save_timeout=0)))
    assert asyncio.run(PachimudServer.save_all(srv)) == ["B"]  # type: ignore[arg-type]  # i non salvati
    assert saved == ["A", "C"]


async def test_five_wrong_passwords_lock_the_ip_and_the_account(db) -> None:
    first, second, third = FakePlayer(["ann", "no", "no", "no"]), FakePlayer(["ann", "no", "no", "no"]), FakePlayer(["ann", "secret1"])
    second.server.security = third.server.security = first.server.security  # lo stesso server
    assert await Login(first).authenticate() is None  # type: ignore[arg-type]
    assert first.said.count("login.password_invalid") == 3 and not any(str(s).startswith("login.locked") for s in first.said)
    assert await Login(second).authenticate() is None  # type: ignore[arg-type]
    assert any(str(s).startswith("login.locked") for s in second.said)  # al quinto errore in totale
    assert second.said.count("login.password_invalid") == 1  # il quinto non dice "password errata": dice il blocco
    assert await Login(third).authenticate() is None  # type: ignore[arg-type]  # la password giusta non basta finche' dura il blocco
    assert any(str(s).startswith("login.locked") for s in third.said) and not any(secret for _, secret in third.asked)


async def test_right_password_clears_the_account_failures_not_the_ip(db) -> None:
    p = FakePlayer(["ann", "no", "secret1"])
    assert await Login(p).authenticate() is db.accounts["ann"]  # type: ignore[arg-type]
    assert p.server.security.by_ip.entries and not p.server.security.by_account.entries


async def test_account_creation_is_capped_per_ip(db) -> None:
    p = FakePlayer(["anna1", "y", "password1", "password1", "1"])
    p.server.security = type(p.server.security)(SecurityConfig(max_accounts_per_ip_hour=1))
    assert await Login(p).authenticate() is not None  # type: ignore[arg-type]
    p2 = FakePlayer(["bruno2", "y", "password1"])
    p2.server.security = p.server.security
    assert await Login(p2).authenticate() is None  # type: ignore[arg-type]
    assert "login.too_many_accounts" in p2.said and db.created == ["anna1"]


async def test_current_character_is_the_live_one_or_reloaded_never_the_menu_copy(db, monkeypatch) -> None:
    """Chi resta al menu non rientra con l'istanza caricata prima (duplicava oggetti e monete)."""
    account, live, reloaded = NS(id=1), NS(name="Zed"), NS(name="Zed")

    async def load(*_: Any) -> Any:
        return reloaded

    monkeypatch.setattr(login_module.Character, "load_from_db_and_create", load)
    p = FakePlayer([])
    p.server.get_player_by_character, p.server.linkdead = lambda name: None, {}
    assert await Login(p).current(account, "Zed") is reloaded  # type: ignore[arg-type]
    p.server.linkdead = {"Zed": (live, 0)}
    assert await Login(p).current(account, "Zed") is live  # type: ignore[arg-type]


async def test_the_lock_is_checked_again_after_the_password_is_typed(db) -> None:
    player = FakePlayer(["secret1"])
    security = player.server.security
    typed = player.ask

    async def ask(*prompt: str, secret: bool = False, strip: bool = True) -> str | None:
        for _ in range(security.cfg.login_max_failures):  # altre connessioni sbagliano mentre questa sta al prompt
            security.login_failed(player.ip, "ann")
        return await typed(*prompt, secret=secret, strip=strip)

    player.ask = ask
    assert not await Login(cast(Any, player)).check_password(cast(Any, db.accounts["ann"]))
    assert any(str(s).startswith("login.locked") for s in player.said)
