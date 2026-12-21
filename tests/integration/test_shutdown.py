"""Arresto e crash del processo vero (`pachimud serve` in un sottoprocesso): SIGTERM/SIGINT e il comando `shutdown` salvano tutti e
chiudono con codice 0 (`shutdown reboot` con `REBOOT_EXIT_CODE`, 1 se qualcosa non si salva); SIGKILL perde al massimo cio' che e'
cambiato dopo l'ultimo salvataggio, senza personaggi rotti (`docs/backup.md`)."""

import asyncio
import json
import signal
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from fakes import NS as SimpleNamespace

import pytest
import yaml

from pachimud import registries
import testdb
from testdb import arows

from .harness import Client, init_db, write_zone
from .test_session import relogin

PROBE = '''"""Estensione di prova dei test di arresto: `probe <oro> <rune>` cambia oro e rune in memoria, senza salvare; `dbhang` fa
restare appeso ogni salvataggio dei personaggi (un database che non risponde)."""
import asyncio

from pachimud.api import command
from pachimud.character.character import Character


@command("probe")
def probe(character, *words):
    """Oro e rune del personaggio (solo per i test)."""
    character.gold = int(words[0])
    character.ext["runes"].runes = int(words[1])
    character.message(f"probe ok {words[0]} {words[1]}")


@command("dbhang")
def dbhang(character, *words):
    """Da qui in poi i salvataggi dei personaggi non finiscono piu' (solo per i test)."""
    async def hang(self):
        await asyncio.sleep(3600)

    Character.save_to_db = hang
    character.message("dbhang ok")


@command("probelevel")
def probelevel(character, *words):
    """Porta il personaggio al livello dato in ogni sua classe (solo per i test)."""
    for class_id in list(character.levels):
        character.set_class_level(class_id, int(words[0]))
    character.message(f"probelevel ok {words[0]}")


@command("dbfail")
def dbfail(character, *words):
    """Da qui in poi ogni scrittura sul database fallisce; la stanza diventa `SAVE_ROOM` e l'account ha obiettivi da salvare: all'arresto
    non si salvano personaggi, stanze e obiettivi (solo per i test)."""
    from sqlalchemy.ext.asyncio import AsyncSession

    from pachimud.objectives import service

    async def broken(self):
        raise OSError("database caduto")

    AsyncSession.commit = broken
    character.room.flags.append("SAVE_ROOM")
    service.DIRTY[character.player.account.id] = character.player.account
    character.message("dbfail ok")
'''


class Server:
    """`pachimud serve` in un sottoprocesso, con la config `cfg` (database gia' creato)."""

    def __init__(self, cfg: Path) -> None:
        self.cfg = cfg
        self.port = yaml.safe_load(cfg.read_text())["port"]
        self.log = cfg.parent / "server.log"
        self.proc: subprocess.Popen[bytes] | None = None

    async def start(self) -> "Server":
        """Avvia il server e aspetta che la porta risponda."""
        exe = Path(sys.executable).parent / "pachimud"
        with self.log.open("ab") as log:  # un file, non una pipe: una pipe piena che nessuno legge bloccherebbe il server
            self.proc = subprocess.Popen([str(exe), "serve", "--cfg-path", str(self.cfg)], cwd=self.cfg.parent, stdout=log, stderr=subprocess.STDOUT)
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            assert self.proc.poll() is None, self.output()
            try:
                _, writer = await asyncio.open_connection("127.0.0.1", self.port)
                writer.close()
                return self
            except OSError:
                await asyncio.sleep(0.1)
        raise TimeoutError("il server non e' partito: " + self.output())

    def output(self) -> str:
        """Il log dei processi (stdout e stderr)."""
        return self.log.read_text(errors="replace")

    async def stop(self, sig: int, timeout: float = 30) -> int:
        """Manda `sig` e aspetta la fine; ritorna il codice d'uscita."""
        assert self.proc is not None
        self.proc.send_signal(sig)
        return await self.wait(timeout)

    async def wait(self, timeout: float = 30) -> int:
        """Aspetta che il processo esca da solo (comando `shutdown`); ritorna il codice d'uscita."""
        assert self.proc is not None
        deadline = time.monotonic() + timeout
        while self.proc.poll() is None:
            if time.monotonic() > deadline:
                self.proc.kill()
                raise TimeoutError(f"il server non si e' fermato entro {timeout} s")
            await asyncio.sleep(0.05)
        return self.proc.returncode

    def kill(self) -> None:
        """A fine test: niente processi rimasti."""
        if self.proc is not None and self.proc.poll() is None:
            self.proc.kill()
            self.proc.wait()


@pytest.fixture
def make_server(tmp_path: Path, make_cfg: Callable[..., Path], db_url: str) -> Iterator[Callable[..., Server]]:
    """Crea il database e ritorna `make(**config)`: un `Server` (non avviato) con le rune e la sonda `probe`; a fine test i processi
    rimasti si uccidono e i registri tornano come prima."""
    (tmp_path / "shutdown_probe.py").write_text(PROBE)
    world = write_zone(tmp_path / "world")
    servers: list[Server] = []
    snap = registries.snapshot()

    def make(**overrides) -> Server:
        cfg = make_cfg(**{"database_url": db_url, "extra_definition_paths": [str(world)], "start_room": 770000, "pulse_ms": 25,
                          "mobs": {"alive": False}, "logging": {"level": "INFO"}, "protocols": {"mccp": False, "mssp": {"enabled": False}},
                          "extensions": ["pachimud.packs.classic", "pachimud.extras.runes", f"{tmp_path}:shutdown_probe"], **overrides})
        servers.append(Server(cfg))
        return servers[-1]

    init_db(make().cfg)
    yield make
    for server in servers:
        server.kill()
    registries.restore(snap)


async def _db(cfg: Path) -> dict[str, tuple]:
    """Nome del personaggio -> (oro, rune, vnum dell'inventario) letti direttamente dal database."""
    url = yaml.safe_load(cfg.read_text())["database_url"]
    rows = await arows(url, "select p.name, p.gold, r.runes, p.inventory from player_character p left join ext_runes r on r.character_id = p.id")
    inventory = lambda value: json.loads(value) if isinstance(value, str) else value or []  # noqa: E731  (SQLite: testo)
    return {r["name"]: (r["gold"], r["runes"], sorted(o["vnum"] for o in inventory(r["inventory"]))) for r in rows}


async def _db_once_the_backends_are_gone(cfg: Path, timeout: float = 15.0) -> dict[str, tuple]:
    """Come `_db`, ma dopo un kill aspetta che PostgreSQL abbia finito i salvataggi gia' inviati: il server morto lascia i suoi backend a
    completare quello che hanno in coda (su un runner lento sono anche piu' di uno) e solo la loro chiusura dice che il database e' fermo.
    Con SQLite il kill e' gia' definitivo."""
    url = yaml.safe_load(cfg.read_text())["database_url"]
    if url.startswith("postgresql"):
        others = "select count(*) as n from pg_stat_activity where datname = current_database() and pid <> pg_backend_pid()"
        deadline = time.monotonic() + timeout
        while (await arows(url, others))[0]["n"] and time.monotonic() < deadline:
            await asyncio.sleep(0.1)
    return await _db(cfg)


async def relogin_port(port: int, account: str) -> Client:
    """`relogin` su una porta (il server e' un altro processo)."""
    return await relogin(SimpleNamespace(port=port), account)


async def _play(port: int, account: str, name: str, gold: int, runes: int, take: bool = False) -> Client:
    """Un giocatore nuovo che cambia oro e rune (e prende la moneta), senza salvare."""
    c = await Client.connect(port)
    await c.create_account_and_character(account, name)
    if take:
        c.send("get moneta")
        await c.expect("moneta")
    c.send(f"probe {gold} {runes}")
    await c.expect(f"probe ok {gold} {runes}")
    return c


@pytest.mark.parametrize("sig", [signal.SIGTERM, signal.SIGINT], ids=["SIGTERM", "SIGINT"])
async def test_signal_saves_everyone_warns_and_exits_zero(make_server: Callable[..., Server], sig: int) -> None:
    server = await make_server().start()
    players = [await _play(server.port, "ann", "Ann", 777, 5, take=True), await _play(server.port, "bob", "Bob", 123, 2),
               await _play(server.port, "cat", "Cat", 9, 0)]
    before = await _db(server.cfg)
    assert before["Ann"] == (150, None, []) and before["Bob"][0] == 150  # in memoria si', sul database non ancora
    started = time.monotonic()
    assert await server.stop(sig) == 0, server.output()
    assert time.monotonic() - started < 10
    for c in players:
        await c.expect("shutting down")
        assert await c.closed()
    assert await _db(server.cfg) == {"Ann": (777, 5, [770000]), "Bob": (123, 2, []), "Cat": (9, None, [])}
    assert "Arresto: tutto salvato" in server.output() and "Traceback" not in server.output()

    server = await make_server().start()  # riavvio: i dati sono quelli
    c = await relogin_port(server.port, "ann")
    c.send("runes")
    await c.expect("You have 5 runes")
    c.send("inventory")
    await c.expect("una moneta")
    c.close()
    assert await server.stop(signal.SIGTERM) == 0


async def test_sigkill_keeps_the_last_periodic_save(make_server: Callable[..., Server]) -> None:
    """Un crash fra due salvataggi: resta l'ultimo salvataggio periodico (ogni `pulse_save` pulse), il personaggio si ricarica."""
    server = await make_server(pulse_save=40).start()  # un salvataggio al secondo
    c = await _play(server.port, "ann", "Ann", 500, 3, take=True)
    deadline = time.monotonic() + 10
    while (await _db(server.cfg))["Ann"] != (500, 3, [770000]):
        assert time.monotonic() < deadline, "il salvataggio periodico non e' arrivato"
        await asyncio.sleep(0.1)
    server.proc.kill()  # type: ignore[union-attr]
    server.proc.wait()  # type: ignore[union-attr]
    c.close()
    server = await make_server().start()
    c = await relogin_port(server.port, "ann")
    c.send("runes")
    await c.expect("You have 3 runes")
    c.close()
    assert await server.stop(signal.SIGTERM) == 0


async def test_sigkill_loses_only_what_changed_after_the_last_save(make_server: Callable[..., Server]) -> None:
    """Senza salvataggio periodico in mezzo (intervallo lunghissimo), un SIGKILL perde le modifiche fatte dopo l'ultimo salvataggio
    (qui: la creazione del personaggio), e solo quelle."""
    server = await make_server(pulse_save=10**6).start()
    c = await _play(server.port, "ann", "Ann", 500, 3, take=True)
    c.send("save")
    await c.expect("engraved on the tablets")
    c.send("probe 900 7")
    await c.expect("probe ok 900 7")
    server.proc.kill()  # type: ignore[union-attr]
    server.proc.wait()  # type: ignore[union-attr]
    assert (await _db(server.cfg))["Ann"] == (500, 3, [770000])


async def test_sigkill_during_saves_leaves_consistent_characters(make_server: Callable[..., Server]) -> None:
    """SIGKILL mentre i salvataggi sono in corso (uno a ogni pulse, oro e rune cambiano di continuo e insieme): ogni personaggio sul
    database e' un salvataggio intero (oro e rune dello stesso `probe`) e si ricarica."""
    server = await make_server(pulse_save=1).start()
    players = [await _play(server.port, a, a.title(), 1, 1) for a in ("ann", "bob")]
    for n in range(2, 60):
        for c in players:
            c.send(f"probe {n} {n}")
        await asyncio.sleep(0.01)
    server.proc.kill()  # type: ignore[union-attr]
    server.proc.wait()  # type: ignore[union-attr]
    rows = await _db_once_the_backends_are_gone(server.cfg)
    assert all(gold == runes for gold, runes, _ in rows.values()), rows
    server = await make_server().start()
    c = await relogin_port(server.port, "bob")
    c.send("runes")
    await c.expect(f"You have {rows['Bob'][1]} runes")
    c.close()
    assert await server.stop(signal.SIGTERM) == 0


async def test_shutdown_with_a_stuck_database_ends_within_the_time_limit(make_server: Callable[..., Server]) -> None:
    """Il database non risponde all'arresto: il processo esce lo stesso entro `performance.shutdown_timeout` (codice 1) e il log dice
    chi non e' stato salvato."""
    server = await make_server(performance={"shutdown_timeout": 1}).start()
    c = await _play(server.port, "ann", "Ann", 500, 3)
    c.send("dbhang")
    await c.expect("dbhang ok")
    started = time.monotonic()
    assert await server.stop(signal.SIGTERM) == 1
    assert time.monotonic() - started < 8  # 1 s di tetto, piu' l'avvio della chiusura
    assert "Salvataggio di Ann interrotto" in server.output()


async def test_backup_taken_while_playing_restores_and_the_game_starts(make_server: Callable[..., Server], tmp_path: Path) -> None:
    """`pachimud db backup` col server acceso e giocatori collegati; ripristino su un database vuoto (SQLite: il file copiato;
    PostgreSQL: `pg_restore` sul database dei test svuotato) e il gioco riparte con i personaggi (procedura di docs/backup.md)."""
    server = await make_server().start()
    url = yaml.safe_load(server.cfg.read_text())["database_url"]
    if url.startswith("postgresql") and (problem := await asyncio.to_thread(testdb.pg_tools_problem, url)):
        pytest.skip(problem)
    c = await _play(server.port, "ann", "Ann", 640, 6)
    c.send("save")
    await c.expect("engraved on the tablets")
    done = subprocess.run([str(Path(sys.executable).parent / "pachimud"), "db", "backup", "--cfg-path", str(server.cfg), "--out-dir",
                           str(tmp_path / "bk")], capture_output=True, text=True)
    assert done.returncode == 0, done.stdout + done.stderr
    dump = Path(done.stdout.split("Backup: ", 1)[1].strip())
    c.close()
    assert await server.stop(signal.SIGTERM) == 0

    if url.startswith("postgresql"):
        await asyncio.to_thread(testdb.empty_database, tmp_path / "unused.db")  # lo stesso database dei test, svuotato
        await asyncio.to_thread(testdb.pg_restore, url, dump)
        server = await make_server().start()
    else:
        server = await make_server(database_url=f"sqlite+aiosqlite:///{dump}").start()
    c = await relogin_port(server.port, "ann")
    c.send("runes")
    await c.expect("You have 6 runes")
    c.close()
    assert await server.stop(signal.SIGTERM) == 0


async def _god(port: int, level: int = 58) -> Client:
    """Un immortale nuovo, Odin, al livello `level` (58, il minimo per `shutdown`)."""
    c = await _play(port, "odin", "Odin", 1, 0)
    c.send(f"probelevel {level}")
    await c.expect(f"probelevel ok {level}")
    return c


async def test_shutdown_needs_the_level_and_the_full_name(make_server: Callable[..., Server]) -> None:
    """Un mortale e un immortale sotto il livello 58 non possono; un'abbreviazione trova `shutdow` (con il suo avviso); argomenti
    sbagliati non spengono nulla."""
    server = await make_server().start()
    c = await _play(server.port, "ann", "Ann", 10, 0)
    for level in (1, 51):
        c.send(f"probelevel {level}")
        await c.expect(f"probelevel ok {level}")
        c.send("shutdown")
        await c.expect("You are not experienced enough")
    c.send("probelevel 58")
    await c.expect("probelevel ok 58")
    c.send("shut")
    await c.expect("If you want to shut something down - say so!")
    c.send("shutdown now")
    await c.expect("Go shut down someone your own size.")
    c.send("shutdown cancel")
    await c.expect("No shutdown is pending.")
    assert server.proc is not None and server.proc.poll() is None
    c.close()
    assert await server.stop(signal.SIGTERM) == 0


async def test_shutdown_command_warns_everyone_saves_and_exits_zero(make_server: Callable[..., Server]) -> None:
    """`shutdown`: l'annuncio a tutti, poi l'arresto ordinato (avviso, salvataggio) e codice 0; il log dice chi l'ha chiesto."""
    server = await make_server().start()
    god = await _god(server.port)
    ann = await _play(server.port, "ann", "Ann", 777, 5)
    god.send("shutdown")
    for c in (god, ann):
        await c.expect("Shutdown by Odin.")
        await c.expect("shutting down")
        assert await c.closed()
    assert await server.wait() == 0, server.output()
    assert (await _db(server.cfg))["Ann"] == (777, 5, [])
    assert "Spegnimento ordinato da Odin." in server.output() and "Traceback" not in server.output()


async def test_shutdown_countdown_can_be_cancelled_then_runs_to_the_end(make_server: Callable[..., Server]) -> None:
    """`shutdown <secondi>` annuncia il conto alla rovescia a tutti; `shutdown cancel` lo ferma (il gioco continua); uno nuovo arriva
    in fondo e spegne il gioco."""
    server = await make_server().start()
    god = await _god(server.port)
    ann = await _play(server.port, "ann", "Ann", 10, 0)
    god.send("shutdown 30")
    await ann.expect("The game shuts down in 30 s (by Odin).")
    god.send("shutdown 5")
    await god.expect("A shutdown is already pending")
    god.send("shutdown cancel")
    await ann.expect("Shutdown cancelled by Odin")
    assert server.proc is not None and server.proc.poll() is None
    started = time.monotonic()
    god.send("shutdown 1")
    await ann.expect("The game shuts down in 1 s (by Odin).")
    await ann.expect("Shutdown by Odin.")
    assert await server.wait() == 0, server.output()
    assert time.monotonic() - started >= 1
    assert "Spegnimento annullato da Odin." in server.output()


async def test_shutdown_reboot_exits_with_the_reboot_code(make_server: Callable[..., Server]) -> None:
    """`shutdown reboot <secondi>`: conto alla rovescia, l'annuncio, il salvataggio e il codice d'uscita del riavvio, che
    Docker e systemd usano per rilanciare il gioco; il gioco riparte con i dati salvati."""
    from pachimud import REBOOT_EXIT_CODE

    server = await make_server().start()
    god = await _god(server.port)
    ann = await _play(server.port, "ann", "Ann", 640, 6)
    god.send("shutdown reboot 1")
    await ann.expect("The game reboots in 1 s (by Odin)")
    await ann.expect("Reboot by Odin.")
    await ann.expect("The game is rebooting")
    assert await server.wait() == REBOOT_EXIT_CODE, server.output()
    assert (await _db(server.cfg))["Ann"] == (640, 6, [])
    assert "Riavvio ordinato da Odin." in server.output()

    server = await make_server().start()
    c = await relogin_port(server.port, "ann")
    c.send("runes")
    await c.expect("You have 6 runes")
    c.close()
    assert await server.stop(signal.SIGTERM) == 0


async def test_shutdown_exits_one_listing_characters_rooms_and_objectives_not_saved(make_server: Callable[..., Server]) -> None:
    """Il database rifiuta ogni scrittura all'arresto: codice 1 e il log elenca personaggi, stanze `SAVE_ROOM` e obiettivi non salvati."""
    server = await make_server().start()
    c = await _play(server.port, "ann", "Ann", 500, 3)
    c.send("dbfail")
    await c.expect("dbfail ok")
    assert await server.stop(signal.SIGTERM) == 1
    assert "Arresto: NON salvati: personaggi: Ann; stanze SAVE_ROOM: 770000; obiettivi degli account: ann." in server.output()
