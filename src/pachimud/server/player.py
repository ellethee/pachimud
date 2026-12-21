from __future__ import annotations

import asyncio
import inspect
import time
from datetime import UTC, datetime
import re
from logging import getLogger
from typing import TYPE_CHECKING, Any, Self

from pydantic import BaseModel
from sqlalchemy import update
from telnetlib3 import GMCP
from telnetlib3._types import ReaderType
from pachimud.server.line_reader import readline_limited
from telnetlib3.stream_writer import TelnetWriterUnicode as WriterType
from telnetlib3.telopt import ECHO, IAC, WILL, WONT

from pachimud.account.models import Account
from pachimud.character.character import Character
from pachimud.character.preferences import is_on
from pachimud.character.saving import max_level
from pachimud.command.exceptions import CommandError, CommandSyntaxError
from pachimud.common.helpers.tasks import spawn
from pachimud.server.gmcp import gmcp_router
from pachimud.server.gmcp.payloads import char_status, char_vitals, room_info
from pachimud.server.gmcp.supports import package_supported
from pachimud.server.login import Login
from pachimud.server.metrics import METRICS
from pachimud.server.security import client_ip

if TYPE_CHECKING:
    from pachimud.server.pachimud_server import PachimudServer
from pprint import pformat

from pachimud.character.prompt import expand, mask_for
from pachimud.command.parser import parse
from pachimud.command.registry import intercepted
from pachimud.command.players import expand_alias

from .colors import colorize, escape_colors
from .editor import TextEditor
from .player_helpers import strip_control_chars
from pachimud.character.control import release_control
from pachimud.command.track import follow_trace
from pachimud.server.gmcp import italian
from pachimud.messages import boards, mail
from pachimud import objectives
from pachimud.config.balance import balance

MAX_OUTPUT_BUFFER = 1024 * 1024
"""Byte in coda verso un client oltre i quali lo si disconnette (un client che non legge farebbe crescere la memoria senza fine)."""
COLOR_COMMANDS = frozenset({"prompt"})
"""I comandi i cui argomenti possono contenere codici colore anche scritti da un mortale (solo per il suo schermo)."""

log = getLogger(__name__)

GMCP_BURST, GMCP_PER_SECOND, GMCP_MAX_SIZE = 20, 5.0, 4096
"""Pacchetti GMCP in ingresso: raffica ammessa, ricarica al secondo e dimensione massima (caratteri) di un pacchetto."""


class _NoEcho:
    """Writer che non rimanda al client quello che scrive (per le password); il resto passa al writer vero."""

    def __init__(self, writer: WriterType) -> None:
        self._writer = writer

    def echo(self, data: bytes | str) -> None:
        """Niente eco."""

    def __getattr__(self, name: str) -> Any:
        return getattr(self._writer, name)


class Player:
    character: Character
    account: Account | None = None
    language: str | None = None
    """Lingua dei messaggi: quella dell'account, `None` finché non c'è un account o se non ne ha scelta una."""
    gmcp_supports: set[str]
    """Pacchetti GMCP che il client ha chiesto di ricevere (`Core.Supports.*`), in minuscolo e senza versione."""
    gmcp_italian: bool = False
    """Il client e' quello grafico: riceve anche i pacchetti italiani (`gmcp/italian.py`)."""
    gmcp_slot: int = -1
    """Scaglione del giro GMCP periodico (`Ticker.gmcp`): lo assegna il Ticker la prima volta, a rotazione."""
    gmcp_sent: dict[str, Any]
    """Ultimo valore inviato di ogni pacchetto di stato: si rimanda solo se cambia."""
    gmcp_eq: dict[str, Any]
    """Equipaggiamento (slot -> oggetto) come l'ultimo `Char.Eq` lo ha lasciato."""
    gmcp_affects: dict[str, int]
    """Effetti attivi (nome -> tick rimasti) come l'ultimo `Char.Affects` li ha lasciati."""
    gmcp_warned: set[str]
    """Effetti gia' segnalati `in scadenza`."""
    gmcp_damage: dict[str, int]
    """Danno fatto nel combattimento in corso da ogni membro del gruppo (per `Char.Dpm`)."""
    at_prompt: bool = False
    """Il prompt di gioco e' a video e si aspetta un comando: cio' che arriva adesso e' seguito da un prompt nuovo, cosi' i punti ferita si vedono scendere durante un combattimento."""
    _reprompt_pending: bool = False
    reconnected: bool = False
    """Ha preso il posto di una connessione precedente dello stesso personaggio (che era gia' in gioco)."""
    last_command: str = ""
    """L'ultimo comando scritto in gioco: `!` lo ripete."""
    replaced: bool = False
    """Un'altra connessione ha preso il suo personaggio: questa si chiude senza salvare ne' toglierlo dalla stanza."""
    puppet: Any = None
    """Il mob che l'immortale comanda con `switch` (`None`: comanda il suo personaggio)."""
    snooping: "Player | None" = None
    """Il giocatore che questo immortale sta spiando con `snoop`."""
    snoop_by: "Player | None" = None
    """L'immortale che sta spiando questo giocatore."""
    quitting: bool = False
    """Ha usato `quit`: il personaggio esce dal mondo, non resta link dead."""
    gmcp_client: str | None = None
    """Nome e versione del client, da `Core.Hello`."""

    def __init__(self, server: PachimudServer, reader: ReaderType, writer: WriterType):
        self.server = server
        self.gmcp_supports = set()
        self.gmcp_sent, self.gmcp_eq, self.gmcp_affects, self.gmcp_warned, self.gmcp_damage = {}, {}, {}, set(), {}
        self.reader = reader
        self.writer = writer
        self.ip = client_ip(writer)
        self.bucket = server.security.new_bucket()
        self._gmcp_tokens, self._gmcp_at = float(GMCP_BURST), time.monotonic()
        writer.iac(WILL, GMCP)
        writer.set_ext_callback(GMCP, self.on_gmcp)
        ssl_obj = writer.get_extra_info("ssl_object")
        if ssl_obj is not None:
            version = ssl_obj.version() or "TLS"
            self.write(f"{server.cfg.welcome_message} ({version} Secured)\r\n")
        else:
            self.write(f"{server.cfg.welcome_message}\r\n")

    def stop_snoop(self) -> None:
        """Finisce lo snoop in entrambi i versi (questo giocatore spia qualcuno, o e' spiato)."""
        if self.snooping is not None:
            self.snooping.snoop_by = None
            self.snooping = None
        if self.snoop_by is not None:
            self.snoop_by.snooping = None
            self.snoop_by = None

    def release_all(self) -> None:
        """Lascia il mob comandato e ogni snoop: serve prima che la connessione finisca."""

        if self.puppet is not None:
            release_control(self.puppet)
        self.stop_snoop()

    def close(self) -> None:
        """Chiude la connessione e toglie il personaggio dal mondo (se non e' passato a un'altra connessione).
        Si chiama solo dai percorsi espliciti (uscita, link dead scaduto, `purge`...), mai da un distruttore."""
        self.release_all()
        character = getattr(self, "character", None)  # puo' mancare se il login non e' finito
        if (
            character is not None and not self.replaced
        ):  # se rimpiazzata, il personaggio e' di un'altra connessione
            character.detach()
            if not character.room.is_void:
                character.room.remove_character(self)
        self.server.pcs.pop(self.writer, None)
        self.reader.feed_eof()  # `close()` di telnetlib3 e' deprecato e fa solo questo
        self.writer.close()

    def on_gmcp(self, package: str, data: Any) -> None:
        """Handle incoming GMCP from a client."""
        now = time.monotonic()
        self._gmcp_tokens = min(GMCP_BURST, self._gmcp_tokens + (now - self._gmcp_at) * GMCP_PER_SECOND)
        self._gmcp_at = now
        if self._gmcp_tokens < 1 or len(repr(data)) > GMCP_MAX_SIZE:  # raffica o pacchetto enorme: scartato
            return
        self._gmcp_tokens -= 1
        log.debug("Received GMCP package: %s", package)  # mai il contenuto: puo' essere enorme o privato
        if getattr(self, "debug_mode", False):
            self.write(f"[DEBUG GMCP] {package}: {pformat(data)[:2000]}\r\n")
        spawn(gmcp_router.dispatch(package, data, self))

    def send_gmcp(self, package: str, data: Any = None, force: bool = False) -> bool:
        """Invia un pacchetto GMCP solo se il client lo ha chiesto con `Core.Supports.*`
        (`Core.*` passa sempre; `force` per i pacchetti); `data` puo' essere anche un modello Pydantic. Ritorna se ha inviato."""
        if not force and not package_supported(package, self.gmcp_supports):
            return False
        if isinstance(data, BaseModel):
            data = data.model_dump(mode="json")
        self.writer.send_gmcp(package, data)
        return True

    def write(self, *messages: str) -> None:
        """Invia testo al client telnet (a capo, colori, prompt); chiude se il buffer e' pieno."""
        # telnet vuole \r\n: un \n da solo fa scalare le righe in molti client
        text = re.sub(r"(?<!\r)\n", "\r\n", colorize("".join(messages)))
        transport = getattr(self.writer, "_transport", None)
        if transport is not None and transport.get_write_buffer_size() > MAX_OUTPUT_BUFFER:  # il client non legge piu'
            log.warning("%s: buffer di output pieno (client che non legge), connessione chiusa.", self.ip)
            self.writer.close()
            return
        if self.at_prompt and text and not self._reprompt_pending:  # una volta sola per tutto cio' che arriva insieme
            self._reprompt_pending = True
            asyncio.get_running_loop().call_soon(self._reprompt)
            if not text.startswith("\r\n"):
                text = "\r\n" + text  # va a capo dopo il prompt
        self.writer.write(text)
        if self.snoop_by is not None:
            self.snoop_by.echo_snoop(text)

    def _reprompt(self) -> None:
        """Rimanda il prompt dopo un testo arrivato mentre si aspettava un comando."""
        self._reprompt_pending = False
        if self.at_prompt and not self.writer.is_closing():
            self.at_prompt = False  # il prompt non ne chiama un altro
            self.write(self.prompt_text())
            self.at_prompt = True

    def echo_snoop(self, text: str) -> None:
        """Mostra a chi spia quello che la vittima riceve o scrive, col `% ` davanti. Scrive sul trasporto, non con
        `write`: lo snoop non si propaga a catena."""
        try:
            self.writer.write("% " + text)
        except Exception:  # noqa: BLE001 - la connessione di chi spia non deve rompere quella della vittima
            log.debug("Snoop: scrittura fallita per %s", getattr(getattr(self, "character", None), "name", "?"))

    def writelines(self, *lines: str) -> None:
        """Invia piu' righe al client, separate da un a capo telnet."""
        self.write("\r\n".join(lines))

    def send_message(self, text: str) -> None:
        """Send a feedback message with a trailing blank line."""
        self.tell(text, "")

    def tell(self, *lines: str) -> None:
        """Scrive le righe dopo una riga vuota; con `compact` niente righe vuote in fondo, prima del prompt."""
        out = list(lines)
        if "compact" in getattr(getattr(self, "character", None), "preferences", ()):
            while out and not out[-1]:
                out.pop()
        self.write("\r\n" + "\r\n".join(out) + "\r\n")

    def t(self, key: str, **args: Any) -> str:
        """Traduce `key` nella lingua del giocatore; `skill:<id>.<chiave>` e' un testo scritto nel file YAML della magia o
        abilita' (`messages:`), nella lingua del giocatore, poi in quella predefinita."""
        if key.startswith("skill:"):
            skill_id, _, mkey = key[6:].partition(".")
            skill = getattr(self.server, "skill_manager", None) and self.server.skill_manager.skills.get(skill_id)
            default = self.server.cfg.default_language
            if skill and (text := skill.message(mkey, self.language, default)) is not None:
                return self.server.i18n.fill(text, key, self.language, **args)
            return key
        return self.server.i18n.t(key, self.language, **args)

    def set_account(self, account: Account) -> None:
        """Associa l'account alla connessione e ne adotta la lingua."""
        self.account = account
        self.language = account.language

    async def set_language(self, code: str) -> None:
        """Cambia la lingua e la salva sull'account."""
        self.language = code
        if self.account is None:
            return
        self.account.language = code
        async with self.server.get_session() as session:
            await session.execute(update(Account).where(Account.id == self.account.id).values(language=code))
            await session.commit()

    def set_character(self, character: Character) -> None:
        """Collega il personaggio a questo giocatore e il giocatore al personaggio."""
        character.player = self
        self.character = character

    @property
    def actor(self) -> Any:
        """La creatura che il giocatore comanda adesso: il mob di `switch`, altrimenti il suo personaggio."""
        return self.puppet or self.character

    def show_room(self, moved: bool = False) -> None:
        """Mostra la stanza in cui si trova chi comanda (descrizione, presenti, uscite) e manda il GMCP; `moved` dopo un
        movimento: con `brief` niente descrizione."""
        ch = self.actor
        if ch.room.is_void:
            self.send_message(self.t("commands.explore.look.errors.no_room"))
            return
        exits = not moved or self.character is not ch or is_on(ch, "autouscite")  # `imposto autouscite`: dopo un movimento
        if self.gmcp_italian and self.character is ch:  # prima del testo: il client le legge alla riga delle uscite
            italian.send_room_lists(self)
        self.write(ch.room.show(ch, brief=moved and "brief" in getattr(ch, "preferences", ()), exits=exits) + "\r\n")

        follow_trace(ch)
        self.send_room_info()

    def room_payload(self) -> dict[str, Any]:
        """`Room.Info` della stanza corrente; con il client italiano anche `znum` (numero della zona)."""
        data = room_info(self.actor.room).model_dump(mode="json")
        if self.gmcp_italian:
            data["znum"] = self.actor.room.zone.vnum if self.actor.room.zone else 0
        return data

    def vitals_payload(self) -> dict[str, Any]:
        """`Char.Vitals`: i campi di PachiMud e, con il client italiano, quelli suoi (`pf`, `pf_max`, `mn`...)."""
        data = char_vitals(self.character).model_dump(mode="json")
        if self.gmcp_italian:

            data |= italian.vitals_extra(self.character)
        return data

    def status_payload(self) -> dict[str, Any]:
        """`Char.Status`: i campi di PachiMud e, con il client italiano, quelli suoi (`livello_max`, `monete`...)."""
        data = char_status(self.character).model_dump(mode="json")
        if self.gmcp_italian:

            data |= italian.status_extra(self.character)
        return data

    def send_changed(self, package: str, data: Any) -> bool:
        """Invia un pacchetto solo se e' diverso dall'ultimo inviato."""
        if self.gmcp_sent.get(package) == data:
            return False
        self.gmcp_sent[package] = data
        return self.send_gmcp(package, data, force=True)

    def send_room_info(self) -> None:
        """GMCP `Room.Info` della stanza corrente (se il client lo ha chiesto)."""
        if self.actor.room.is_void:
            return
        data = self.room_payload()
        if self.gmcp_italian:
            self.send_changed("Room.Info", data)
        else:
            self.send_gmcp("Room.Info", data)

    def send_char_vitals(self) -> None:
        """GMCP `Char.Vitals` (se il client lo ha chiesto)."""
        if self.gmcp_italian:
            self.send_changed("Char.Vitals", self.vitals_payload())
        else:
            self.send_gmcp("Char.Vitals", self.vitals_payload())

    def send_char_status(self) -> None:
        """GMCP `Char.Status` (se il client lo ha chiesto)."""
        if self.gmcp_italian:
            self.send_changed("Char.Status", self.status_payload())
        else:
            self.send_gmcp("Char.Status", self.status_payload())

    def goodbye(self, reason: str) -> None:
        """GMCP `Core.Goodbye` prima di chiudere la connessione: una frase nella lingua del giocatore (come lo standard IRE).
        `reason` sceglie il testo: `quit`, `kicked`, `shutdown` o `reboot` (`server.goodbye.<reason>`)."""
        self.send_gmcp("Core.Goodbye", self.t(f"server.goodbye.{reason}"))

    def send_char_death(self) -> None:
        """GMCP `Char.Death` (solo il client italiano): il personaggio e' morto e lascia il cadavere."""

        if self.gmcp_italian:
            self.send_gmcp("Char.Death", {"tipo": italian.DEATH_BODY}, force=True)

    def _hide_input(self, hidden: bool) -> None:
        """Dice al client di non mostrare quello che si scrive (`IAC WILL ECHO`) e poi di tornare a mostrarlo (`WONT`).

        Si scrive direttamente sul trasporto: con `writer.iac` telnetlib3 tiene lo stato dell'opzione e, quando il
        client risponde `DONT ECHO`, rimette `WILL ECHO` da solo, lasciando il client senza eco per tutta la sessione."""
        self.writer._transport.write(IAC + (WILL if hidden else WONT) + ECHO)  # type: ignore[attr-defined]

    def _can_color(self) -> bool:
        """Solo gli immortali possono scrivere codici colore nel testo che mandano agli altri."""
        character = getattr(self, "character", None)  # prima del login non c'e' ancora
        return character is not None and max_level(character) > balance.levels.max_mortal

    async def ask(self, *prompt: str, secret: bool = False, strip: bool = True, escape: bool = True) -> str | None:
        """Scrive `prompt` e legge una riga; `None` se il client si e' disconnesso.

        Con `secret` il testo scritto non viene rimandato al client (password). `{...}` e `$c...` scritti da un mortale sono resi
        inerti (`escape_colors`), salvo `escape=False`."""
        self.writelines(*prompt)
        writer = _NoEcho(self.writer) if secret else self.writer
        if secret:
            self._hide_input(True)
        try:
            raw = await readline_limited(self.reader, writer, self.server.cfg.security.max_line_length)
        finally:
            if secret:
                self._hide_input(False)
        if raw is None:
            return None
        text = strip_control_chars(raw)[: self.server.cfg.security.max_line_length]
        if escape and not secret and not self._can_color():
            text = escape_colors(text)
        return text.strip() if strip else text

    async def edit_text(self, intro: str, *, max_length: int = 2048) -> str | None:
        """Editor di testo a piu' righe: mostra `intro` e legge righe finche' non si scrive `@`.

        `@`, `.`, `~` o `/s` da soli finiscono e salvano, `/c` annulla, `/l` elenca le righe, `/h` l'aiuto. Ritorna il testo,
        oppure `None` se annullato, se il testo e' vuoto o se il client si e' disconnesso a meta'. Oltre `max_length` il testo
        si chiude da solo (avvisando)."""
        editor = TextEditor(max_length)
        self.tell(intro, self.t("editor.help"))
        while True:
            line = await self.ask("] ", strip=False)
            if line is None:
                return None
            match editor.feed(line):
                case "done":
                    break
                case "cancel":
                    self.tell(self.t("editor.cancelled"))
                    return None
                case "list":
                    self.tell(*(f"{i:2d}] {text}" for i, text in enumerate(editor.lines, 1)), self.t("editor.listed"))
                case "help":
                    self.tell(self.t("editor.help"))
        if editor.truncated:
            self.tell(self.t("editor.too_long"))
        return editor.text or None

    @classmethod
    async def do_login(cls, server: PachimudServer, reader: ReaderType, writer: WriterType) -> Self | None:
        """Login e scelta del personaggio (vedi `Login`); ritorna il giocatore pronto a entrare o `None`."""
        self = cls(server, reader, writer)
        if (character := await Login(self).run()) is None:
            return None
        if old := server.get_player_by_character(character.name):
            old.take_over_by(self)
        elif server.linkdead.pop(character.name, None):
            self.reconnected = True
        if self.reconnected:  # chi rientra senza essere uscito non e' in pensione (un salvataggio fallito poteva lasciarla attiva)
            character.rented_at, character.rent_cost = None, 0
        self.set_character(character)
        self.tell(
            self.t(
                "login.hello",
                username=self.account.username if self.account else "",
                character=character.name,
            )
        )
        return self

    def take_over_by(self, new: "Player") -> None:
        """`new` si collega al personaggio che questa connessione stava usando: questa viene chiusa."""
        new.reconnected = True
        self.release_all()
        self.replaced = True
        self.tell(self.t("login.replaced"))
        self.server.pcs.pop(self.writer, None)
        self.writer.close()

    def prompt_text(self) -> str:
        """Il prompt da mostrare (la maschera del personaggio); `> ` se qualcosa va storto."""
        try:
            return expand(self.character, mask_for(self.character))
        except Exception:  # un prompt rotto non deve impedire di giocare
            log.exception("Prompt non valido per %s", self.character.name)
            return "> "

    async def _on_enter(self) -> None:
        """All'ingresso in gioco: carica le bacheche (una volta per server) e avvisa se c'e' posta in attesa."""

        from pachimud.weather.events import emit_async  # in funzione: i test lo patchano nel modulo d'origine

        try:
            await boards.store(self.server).ensure_loaded(self.server)
            if await mail.has_mail(self.server, self.character.name):
                self.tell(self.t("commands.mail.login"))
            objectives.once(self.character, "login_days", key=datetime.now(UTC).date().isoformat())  # STACANOVISTA
            await emit_async("enter", self.character)  # estensioni: il clan si sincronizza e avvisa delle note non lette
        except Exception:  # un DB lento o rotto non deve impedire di giocare
            log.exception("Bacheche e posta non disponibili per %s", self.character.name)

    def throttled(self) -> bool:
        """`True` se questo comando va scartato perche' la connessione ne manda troppi (`security.commands_per_second`). Gli
        immortali non sono limitati. Il messaggio si dice una volta per raffica, non a ogni comando scartato."""
        if self.bucket is None or self.bucket.take() or max_level(self.character) > balance.levels.max_mortal:
            return False
        if self.bucket.dropped == 1:
            self.tell(self.t("errors.rate_limited"))
        return True

    async def start_listening(self) -> None:
        """Start listening for input from the client."""
        await self._on_enter()
        try:
            while True:
                self.write(self.prompt_text())
                self.at_prompt = True
                try:
                    message = await self.ask(escape=False)  # i colori si escapano sugli argomenti, dopo `parse`
                finally:
                    self.at_prompt = False
                if message is None or self.server.shutting_down:  # all'arresto le righe ancora nel buffer non si eseguono
                    break
                if self.throttled():
                    if self.bucket and self.bucket.should_disconnect:
                        log.warning("%s (%s) disconnesso: raffica di comandi.", self.character.name, self.ip)
                        self.tell(self.t("errors.flood_disconnect"))
                        self.writer.close()
                        break
                    continue
                message = expand_alias(self.character, message.strip())
                if message == "!":
                    message = self.last_command  # `!` ripete l'ultimo comando
                elif message:
                    self.last_command = message
                if self.snoop_by is not None and message:
                    self.snoop_by.echo_snoop(message + "\r\n")  # solo l'input in gioco: le password si chiedono con `ask(secret=True)`
                actor = self.puppet or self.character  # `switch`: i comandi vanno al mob comandato
                func, args = parse(message, max_level(actor))
                log.debug("%s: comando %s", self.character.name if self.character else "Unknown", getattr(func, "name", None))  # mai il testo (tell privati)
                if not self._can_color() and getattr(func, "name", "") not in COLOR_COMMANDS:
                    args = [escape_colors(a) for a in args]
                if message:
                    actor.hidden = False  # il nascondersi cade a ogni comando
                    if self.character.afk:  # scrivere qualcosa riporta alla tastiera
                        self.character.afk = False
                        self.character.qrm(to_me="commands.session.afk.player.back", to_room="commands.session.afk.room.back")
                if func:
                    METRICS.commands += 1
                    try:
                        if getattr(func, "waits", False) and (left := actor.wait_until - time.monotonic()) > 0:
                            await asyncio.sleep(left)  # il comando resta in attesa che finisca l'attesa
                            if self.server.shutting_down:
                                break
                        if intercepted(actor, func, args):
                            continue
                        result = func(actor, *args)
                        if inspect.isawaitable(result):
                            await result
                    except CommandSyntaxError:
                        log.warning("Comando %s con sintassi errata per %s", getattr(func, "name", "?"), self.character.name)  # mai gli argomenti
                        actor.message(self.t("errors.syntax"))
                    except CommandError as e:
                        log.warning("Errore di comando per %s: %s", self.character.name, e)
                        actor.message(self.t("errors.command_failed"))
                    except Exception:  # noqa: BLE001 - un comando che fallisce non deve buttare fuori il giocatore
                        METRICS.command_failed(self.server, getattr(func, "name", "?"), self.character.name)
                        actor.message(self.t("errors.command_failed"))
                elif message:
                    actor.message(self.t("errors.command_unknown", command=message.split()[0]))
        except ConnectionError:
            log.info("%s si e' disconnesso.", self.character.name)
        except Exception as e:
            log.exception("Error while listening to client: %s", e)
