"""Server vero (telnetlib3, localhost, porta effimera, database dei test: SQLite temporaneo o PostgreSQL) e client scriptato per i test end-to-end."""

import asyncio
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import telnetlib3
import yaml

from pachimud.database import migrate
from pachimud.server import instance
from pachimud.server.pachimud_server import PachimudServer
from pachimud.server.tick import Ticker

START_ROOM = 770000
TIMEOUT = 8.0


def write_zone(root: Path) -> Path:
    """Zona di prova minima in `root`: due stanze, una moneta, un topo da un punto vita; vnum fuori dai contenuti di serie."""
    zone = root / "zones" / "itest"
    zone.mkdir(parents=True)
    docs = {
        "zone.yaml": {"zone_id": "itest", "vnum": 77, "name": "Prova", "builder": "test", "bottom_vnum": 770000, "top_vnum": 770099,
                      "min_level": 1, "lifespan_minutes": 30, "reset_mode": "NEVER", "enabled": True},
        "rooms.yaml": {"rooms": [
            {"vnum": 770000, "name": "Stanza di prova", "sector_type": "CITY", "flags": ["BRIGHT"], "exits": {"north": {"target_vnum": 770001}},
             "description": "Una stanza spoglia.\nSolo per i test.\nNiente da vedere.\n"},
            {"vnum": 770001, "name": "Seconda stanza", "sector_type": "CITY", "flags": ["BRIGHT"], "exits": {"south": {"target_vnum": 770000}},
             "description": "Un'altra stanza spoglia.\nSolo per i test.\nNiente da vedere.\n"}]},
        "objects.yaml": {"objects": [{"vnum": 770000, "keywords": "moneta", "short_description": "una moneta", "long_description": "Una moneta luccica qui.",
                                      "object_type": "TRASH", "weight": 1, "wear_flags": ["TAKE"]},
                                     {"vnum": 770001, "keywords": "elmo", "short_description": "un elmo", "long_description": "Un elmo e' qui.",
                                      "object_type": "ARMOR", "weight": 2, "armor_class": 1, "wear_flags": ["TAKE", "HEAD"]},
                                     {"vnum": 770002, "keywords": "sacca", "short_description": "una sacca", "long_description": "Una sacca e' qui.",
                                      "object_type": "CONTAINER", "weight": 1, "max_weight": 10, "wear_flags": ["TAKE"]}]},
        "mobs.yaml": {"mobs": [{"vnum": 770000, "keywords": "topo", "short_description": "un topo", "long_description": "Un topo ti fissa.", "detailed_description": "Un topo.",
                                "level": 1, "thac0": 20, "armor_class": 10, "hp_dice": "1d1+0", "damage_dice": "1d2+0", "gold": 0,
                                "experience": 100, "sex": "NEUTRAL", "flags": ["SENTINEL"], "alignment": 0, "race_id": "human",
                                "class_id": "warrior"}]},
        "resets.yaml": {"resets": {
            "objects": [{"obj_vnum": 770000, "max_existing": 1, "room_vnum": 770000, "room_limit": 1}],
            "mobs": [{"mob_vnum": 770000, "max_existing": 1, "room_vnum": 770001, "room_limit": 1}]}},
    }
    for name, doc in docs.items():
        (zone / name).write_text(yaml.safe_dump(doc, allow_unicode=True, sort_keys=False))
    return root


class Client:
    """Un giocatore telnet: `send` una riga, `expect` un testo entro `TIMEOUT` secondi."""

    def __init__(self, reader: Any, writer: Any) -> None:
        self.reader, self.writer, self.buffer = reader, writer, ""

    @classmethod
    async def connect(cls, port: int) -> "Client":
        """Si collega a localhost:`port`."""
        reader, writer = await telnetlib3.open_connection("127.0.0.1", port, encoding="utf8", connect_minwait=0.05, connect_maxwait=0.5)
        return cls(reader, writer)

    async def expect(self, text: str, timeout: float = TIMEOUT) -> str:
        """Legge finche' `text` compare nel testo non ancora consumato; ritorna il testo letto fino a li'.
        `TimeoutError`/`ConnectionError` riportano quello che e' arrivato."""

        async def fill() -> None:
            while text not in self.buffer:
                data = await self.reader.read(4096)
                if not data:
                    raise ConnectionError(f"connessione chiusa aspettando {text!r}; ricevuto: {self.buffer!r}")
                self.buffer += data

        try:
            await asyncio.wait_for(fill(), timeout)
        except asyncio.TimeoutError:
            raise TimeoutError(f"{text!r} non arrivato; ricevuto: {self.buffer!r}") from None
        head, _, self.buffer = self.buffer.partition(text)
        return head + text

    async def say(self, expected: str, line: str, timeout: float = TIMEOUT) -> str:
        """Aspetta `expected` (la domanda) e risponde `line`."""
        got = await self.expect(expected, timeout)
        self.send(line)
        return got

    def send(self, line: str) -> None:
        """Manda una riga."""
        self.writer.write(line + "\r\n")

    async def closed(self, timeout: float = TIMEOUT) -> bool:
        """`True` se il server chiude la connessione entro `timeout`."""

        async def drain() -> None:
            while await self.reader.read(4096):
                pass

        try:
            await asyncio.wait_for(drain(), timeout)
        except asyncio.TimeoutError:
            return False
        except ConnectionError:
            pass
        return True

    def close(self) -> None:
        """Chiude la connessione."""
        self.writer.close()

    async def create_account_and_character(self, account: str, character: str) -> None:
        """Dal login al gioco: account nuovo, lingua inglese, personaggio umano maschio guerriero."""
        await self.say("Account name: ", account)
        await self.say("(y/n): ", "y")
        await self.say("Choose a password: ", "secret1")
        await self.say("again: ", "secret1")
        await self.say("Choice (< to go back): ", "en")
        await self.say("Character name: ", character)
        await self.say("(y/n): ", "y")
        await self.say("Choose your race:", "human")
        await self.say("Choice (? for help", "human")
        await self.say("Choose your sex:", "male")
        await self.say("Choice (< to go back): ", "male")
        await self.say("Choose your class:", "warrior")
        await self.say("Choice (? for help", "warrior")
        await self.enter_game()

    async def enter_game(self) -> None:
        """Dal MOTD al gioco (voce 1 del menu)."""
        await self.say("[Press ENTER] ", "")
        await self.say("Your choice: ", "1")
        await self.expect("You are playing")


@dataclass
class Game:
    """Un server avviato (`start_game`) e i suoi pezzi."""

    server: PachimudServer
    tcp: Any
    ticker: asyncio.Task
    port: int

    async def stop(self) -> bool:
        """L'arresto di `run_server` (`PachimudServer.shutdown`: avviso, porta chiusa, ticker fermo, personaggi e stanze salvati);
        ritorna se ha salvato tutti."""
        saved = await self.server.shutdown(self.tcp, self.ticker)
        await self.server.engine.dispose()
        instance._instance = None
        return saved


async def start_game(cfg_path: Path) -> Game:
    """Avvia il server vero con la config `cfg_path` (database gia' creato) sulla sua porta, come `run_server` senza segnali."""
    instance._instance = None
    server = instance.get_server(cfg_path)
    await server.room_store.load()
    assert server.zone_manager.load_zone_by_room(server.cfg.start_room) is not None
    tcp = await telnetlib3.create_server(host="127.0.0.1", port=server.cfg.port, shell=server.shell_callback, force_binary=True,  # type: ignore[arg-type]
                                         encoding_errors="replace", timeout=server.cfg.idle_timeout, compression=False)
    server.ticker = Ticker(server)  # come `run_server`: livectl `perf.stats` e i test di prestazione ne leggono le durate
    ticker = asyncio.create_task(server.ticker.run())
    return Game(server, tcp, ticker, server.cfg.port)


def init_db(cfg_path: Path) -> None:
    """Crea le tabelle nel database della config (nucleo + estensioni accese, come `pachimud db init`)."""
    from pachimud.content import roots_from_config
    from pachimud.extensions import load_extensions

    load_extensions(roots_from_config(str(cfg_path))[1]["extensions"])
    migrate.init(yaml.safe_load(cfg_path.read_text())["database_url"])
