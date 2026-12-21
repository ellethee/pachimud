from __future__ import annotations

import asyncio
from collections.abc import MutableMapping
import time
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from importlib.metadata import version
from logging import getLogger
from pathlib import Path
from typing import TYPE_CHECKING, Any, AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession
from telnetlib3._types import ReaderType
from telnetlib3.stream_writer import TelnetWriterUnicode as WriterType

from pachimud.common.helpers.online import online_characters
from pachimud.character.ability_tables import AbilityTables, load_ability_tables
from pachimud.character.liquids import Liquid, load_liquids
from pachimud.character.progression import ProgressionTables, load_progression
from pachimud.social import Social, load_socials, register_socials
from pachimud.character.classes.manager import ClassManager
from pachimud.character.race.manager import RaceManager
from pachimud.command import discover_commands
from pachimud.command.layers import apply_command_definitions
from pachimud.common.helpers.local_text import LocalText
from pachimud.config.tables import apply_tables
from pachimud.extensions import load_extensions
from pachimud.skill.manager import SkillManager
from pachimud.config.loader import load_pachimud_config
from pachimud.config.schema.pachimud import PachimudConfig
from pachimud.database.database import (
    AsyncEngine,
    create_engine,
    create_session_factory,
)
from pachimud.i18n import Translator
from pachimud.mob.manager import MobManager
from pachimud.mob.mob import Mob
from pachimud.npc.dialogue import Dialogue
from pachimud.object.manager import ObjectManager
from pachimud.object.object import Object
from pachimud.server.player import Player
from pachimud.server.metrics import METRICS
from pachimud.server.protocols import offer_mssp
from pachimud.server.security import Security, client_ip, minutes_left
from pachimud.weather import Event, GameTime, Weather, mud_time_passed, set_weather
from pachimud.zone.manager import ZoneManager
from pachimud.zone.room.enums import SectorType
from pachimud.zone.room.saved import RoomObjectStore
from pachimud.zone.room.room import Room, is_outside
from pachimud.zone.zone import Zone
from pachimud.fight.combat import stop_all_fighting_with, stop_fighting
from pachimud.character import rent as rent_mod
from pachimud.objectives import service as objectives

if TYPE_CHECKING:
    from pachimud.character.character import Character
    from pachimud.messages.boards import BoardStore
    from pachimud.quest.registry import QuestBook
    from pachimud.server.tick import Ticker
    from pachimud.transport.service import Line


log = getLogger(__name__)

@dataclass
class PachimudServer:
    cfg: PachimudConfig
    pcs: dict[WriterType, Player]
    engine: AsyncEngine
    race_manager: RaceManager
    class_manager: ClassManager
    mob_manager: MobManager
    object_manager: ObjectManager
    zone_manager: ZoneManager
    ability_tables: AbilityTables
    liquids: dict[str, Liquid]
    progression: ProgressionTables
    socials: dict[str, Social]
    skill_manager: SkillManager

    def __init__(self, cfg_path: str | Path):
        self.name = "PachiMud"
        self.cfg = load_pachimud_config(cfg_path)
        self.pcs = {}
        self.started_at = time.time()
        """Avvio del server (secondi unix), per `UPTIME` di MSSP."""
        self.security = Security(self.cfg.security)
        self.silence = False
        """Chi ha preso la forma di un mob non puo' usare i canali (`silence`)."""
        self.wizlock = False
        """Chi ha meno di `low_immortal` (`balance.levels`) livelli non entra e nessuno crea personaggi (`wizlock`)."""
        self.wizlock_message = ""
        """Messaggio mostrato a chi trova il gioco chiuso; vuoto: quello di serie."""
        self.nokill = False
        """Niente combattimento tra giocatori (`nokill`)."""
        self.noportal = False
        """I portali non funzionano (`noportal`)."""
        self.noastral = False
        """Niente proiezione astrale (`noastral`)."""
        self.nosummon = False
        """Nessuno puo' evocare, ne' con l'incantesimo ne' con il potere psionico (`nosummon`)."""
        self.board_store: BoardStore | None = None
        """Bacheche dei messaggi: create alla prima richiesta (`messages.boards.store`)."""
        self.quest_book: QuestBook | None = None
        """Registro delle quest: letto dalle zone al primo uso (`quest.registry.get_book`)."""
        self.trigger_programs: dict[str, Any] | None = None
        """Programmi di zona (`program*.yaml`, `mpcall`): letti dalle zone al primo uso (`trigger.programs.get_programs`)."""
        self.transport_lines: dict[str, Line] | None = None
        """Linee di trasporto: lette dalle zone al primo uso (`transport.service.get_lines`)."""
        self.connecting = 0
        """Connessioni ancora al login (livectl `info`)."""
        self.linkdead: dict[str, tuple["Character", float]] = {}
        """Personaggi senza connessione ancora nel mondo, per nome: (personaggio, istante della caduta)."""
        self.creating_names: set[str] = set()
        """Nomi (in minuscolo) dei personaggi in creazione: prenotati dalla scelta del nome al salvataggio (`Login.create_character`)."""
        self.deleting_names: set[str] = set()
        """Nomi (in minuscolo) dei personaggi in attesa di conferma della cancellazione: non entrano in gioco (`Login.delete_character`)."""
        self.shutting_down = False
        """Arresto in corso (`shutdown`): le sessioni che si chiudono non salvano da sole, salva l'arresto."""
        self.stop_event = asyncio.Event()
        """Acceso, ferma il gioco: segnali (`run_server` ci mette il suo) e comando `shutdown`."""
        self.reboot = False
        """L'arresto e' un riavvio (`shutdown reboot`): il processo esce con `REBOOT_EXIT_CODE`, Docker/systemd lo rilanciano."""
        self.shutdown_countdown: asyncio.Task[None] | None = None
        """Il conto alla rovescia di `shutdown <secondi>` in corso (`shutdown cancel` lo annulla)."""
        self.ticker: Ticker | None = None
        """Il Ticker in esecuzione (`run_server`): livectl `perf.stats` ne legge le durate dei pulse."""
        self.engine = create_engine(self.cfg.database_url, command_timeout=self.cfg.performance.save_timeout)
        self.session_factory = create_session_factory(self.engine)
        discover_commands()
        load_extensions(self.cfg.extensions)
        apply_command_definitions(self.cfg.definition_roots)  # alias, livelli e comandi dichiarati in YAML di serie, estensioni e contenuti
        apply_tables(self.cfg.definition_roots)  # flag, obiettivi, spec, equipaggiamento, tipi d'attacco di `tables/` a strati
        self.race_manager = RaceManager(self)
        self.race_manager.load_races()
        if not self.race_manager.races:
            raise RuntimeError("No races loaded.")
        self.class_manager = ClassManager(self)
        self.class_manager.load_classes()
        if not self.class_manager.classes:
            raise RuntimeError("No classes loaded.")
        self.ability_tables = load_ability_tables(self.cfg.definition_roots)
        self.liquids = load_liquids(self.cfg.definition_roots)
        self.progression = load_progression(self.cfg.definition_roots)
        self.socials = load_socials(self.cfg.definition_roots)
        register_socials(self.socials)  # dopo i comandi veri (e le estensioni): i social si cercano per ultimi
        self.skill_manager = SkillManager(self)
        self.skill_manager.load_skills()
        self.object_manager = ObjectManager(self)
        self.mob_manager = MobManager(self)
        self.zone_manager = ZoneManager(self)
        self.room_store = RoomObjectStore(self)
        self.dialogue = Dialogue(self.cfg.llm, lambda: self.i18n)
        self.weather = Weather.start(self.game_time())
        set_weather(self.weather)
        self.i18n = self._load_locales()

    def _load_locales(self) -> Translator:
        """Legge i cataloghi da `locales` di ogni cartella di contenuti: le ultime sostituiscono le chiavi delle prime."""
        LocalText.default_language = self.cfg.default_language
        return Translator.load([root / "locales" for root in self.cfg.definition_roots], self.cfg.default_language)

    def reload_locales(self) -> int:
        """Rilegge i cataloghi senza riavviare; se sono errati (chiave doppia, YAML rotto) resta quello vecchio
        e l'errore sale a chi chiama. Ritorna il numero di chiavi della lingua predefinita."""
        self.i18n = self._load_locales()
        return len(self.i18n.catalogs.get(self.i18n.default, {}))

    def game_time(self) -> GameTime:
        """L'ora di gioco adesso (dall'orologio reale, `time_epoch` e `secs_per_mud_hour`)."""
        return mud_time_passed(time.time(), self.cfg.time_epoch, self.cfg.secs_per_mud_hour)

    def send_weather(self, events: list[Event]) -> None:
        """Manda gli eventi del meteo a chi e' all'aperto; il clima della zona sceglie la variante (deserto, polo, altrove)."""
        for player in list(self.pcs.values()):
            ch = getattr(player, "character", None)
            if ch is None or ch.room.is_void or not is_outside(ch.room):
                continue
            climate = ch.room.effective_climate
            scope = "desert" if climate == "desert" or ch.room.sector_type == SectorType.DESERT else "arctic" if climate == "arctic" else "other"
            for event in events:
                if event.scope in ("outdoor", scope):
                    params = {k: player.t(f"weather.moon.{v}") for k, v in event.params.items()}
                    player.send_message(player.t(event.key, **params))

    @asynccontextmanager
    async def get_session(self) -> AsyncGenerator[AsyncSession, None]:
        """Yield a session from `session_factory`, as an async context manager.

        This is the standard per-unit-of-work entry point for callers above
        the repository layer (e.g. the game server, one call per command):

            async with get_session(state.session_factory) as session:
                repo = SomeRepository(session)
                ...
                await session.commit()

        Repositories never commit (see `repositories/base.py`), so the
        caller using this context manager is responsible for committing
        before it exits.
        """
        async with self.session_factory() as session:
            yield session

    def make_linkdead(self, player: Player) -> None:
        """La connessione di `player` e' finita: il personaggio resta nella stanza senza giocatore (link dead) finche' non si ricollega o scade `linkdead_timeout`. Se non e' nel mondo, o il timeout e' 0, esce subito."""
        character = player.character
        if character.room.is_void or not self.cfg.linkdead_timeout:
            player.close()
            return
        player.release_all()  # niente snoop ne' mob comandato: la connessione e' finita
        character.detach()
        character.player = None  # type: ignore[assignment]
        player.replaced = True  # `Player.close` non deve piu' toccare il personaggio
        self.pcs.pop(player.writer, None)
        self.linkdead[character.name] = (character, time.monotonic())
        character.room.echo(
            "linkdead.lost", exclude=[character], player=character.name, player_gender=character.gender
        )
        log.info("%s e' link dead.", character.name)
        player.reader.feed_eof()
        player.writer.close()

    async def expire_linkdead(self) -> None:
        """Toglie dal mondo i link dead scaduti (`linkdead_timeout`); il personaggio e' gia' salvato."""
        now = time.monotonic()
        for name, (_, since) in list(self.linkdead.items()):
            if now - since < self.cfg.linkdead_timeout:
                continue
            await self.retire_linkdead(name, rent=True)

    async def retire_linkdead(self, name: str, rent: bool = False) -> None:
        """Toglie dal mondo il link dead `name` (scaduto o `forcerent`) dopo averlo salvato. Con `rent` parte la pensione
        dell'equipaggiamento se la si puo' pagare (come un `forcerent`, come per chi sta fermo troppo). Se il
        salvataggio fallisce resta link dead (e nel salvataggio periodico): si riprova al prossimo giro, niente si perde."""
        entry = self.linkdead.get(name)
        if entry is None:
            return
        character = entry[0]
        if rent:

            offer = rent_mod.evaluate(character, receptionist=False)
            if offer.ok:
                rent_mod.start(character, offer)
        try:
            await character.save_if_dirty()
        except Exception:
            log.exception("%s: salvataggio fallito all'uscita dal gioco; resta link dead e si riprova.", name)
            return
        if self.linkdead.get(name) is not entry:
            return  # si e' ricollegato durante il salvataggio: e' di nuovo in gioco
        stop_all_fighting_with(character)  # finche' e' in `linkdead` lo trova: niente combattimenti con un fantasma
        stop_fighting(character)
        self.linkdead.pop(name, None)
        if not character.room.is_void:
            character.room.echo("linkdead.gone", exclude=[character], player=name, player_gender=character.gender)
            character.room.characters_present.remove(character)
        log.info("%s e' uscito dal gioco (link dead scaduto).", name)

    def get_player_by_character(self, name: str) -> Player | None:
        """Il giocatore connesso che sta usando il personaggio `name`, se c'e'."""
        return next((p for p in self.pcs.values() if getattr(p, "character", None) and p.character.name == name), None)

    def has_character(self, name: str) -> bool:
        """True se il personaggio `name` e' in gioco con un giocatore connesso o in linkdead."""
        return self.get_player_by_character(name) is not None or name in self.linkdead

    async def save_all(self) -> list[str]:
        """Salva tutti i personaggi nel mondo (connessi e link dead): all'arresto del server, per non perdere i progressi
        dall'ultimo salvataggio periodico. `performance.save_concurrency` alla volta, ognuno entro `save_timeout`; un salvataggio
        fallito non ferma gli altri ed e' loggato col nome. Ritorna i nomi dei personaggi non salvati."""
        perf = self.cfg.performance
        gate = asyncio.Semaphore(perf.save_concurrency)
        failed: list[str] = []

        async def save(character: Character) -> None:
            name = getattr(character, "name", "?")
            async with gate:
                try:
                    character.close_session()
                    await asyncio.wait_for(character.save_to_db(), perf.save_timeout or None)
                except Exception:  # anche TimeoutError
                    log.exception("Salvataggio di %s fallito all'arresto.", name)
                    failed.append(name)
                except asyncio.CancelledError:
                    log.error("Salvataggio di %s interrotto: arresto oltre il tempo massimo.", name)
                    raise

        characters = online_characters(self)
        characters += [character for character, _ in list(self.linkdead.values())]
        await asyncio.gather(*(save(c) for c in characters))
        return failed

    async def shutdown(self, tcp: Any, ticker: asyncio.Task[None]) -> bool:
        """Arresto ordinato (SIGTERM/SIGINT o `shutdown`, `run_server`): ferma il Ticker e il salvataggio periodico in corso, avvisa
        i giocatori, chiude la porta e le connessioni (nessun comando arriva dopo il salvataggio), poi salva personaggi (stato delle
        estensioni compreso), stanze `SAVE_ROOM` e obiettivi, entro `performance.shutdown_timeout` secondi. Ritorna `True` se ha
        salvato tutto; altrimenti cosa no e' nel log."""

        self.shutting_down = True
        ticker.cancel()
        if self.shutdown_countdown is not None:
            self.shutdown_countdown.cancel()  # un segnale durante il conto alla rovescia di `shutdown <secondi>`
        for player in list(self.pcs.values()):
            try:
                player.character.last_played_at = datetime.now(UTC)
                player.tell(player.t("server.reboot" if self.reboot else "server.shutdown"))
                player.goodbye("reboot" if self.reboot else "shutdown")
            except Exception:  # una connessione gia' rotta non ferma l'arresto
                log.debug("Avviso di arresto non consegnato", exc_info=True)
        tcp.close()  # niente nuove connessioni; quelle aperte si chiudono dopo aver spedito l'avviso
        limit = self.cfg.performance.shutdown_timeout or None
        try:
            async with asyncio.timeout(limit):
                await asyncio.gather(ticker, return_exceptions=True)  # anche il salvataggio periodico annullato: nulla resta a meta'
                failed = {"personaggi": await self.save_all()}
                await self.room_store.save()
                failed["stanze SAVE_ROOM"] = [str(vnum) for vnum in self.room_store.failed]
                failed["obiettivi degli account"] = await objectives.flush()  # dopo i personaggi: i loro salvataggi cambiano i contatori
                await tcp.wait_closed()
        except TimeoutError:
            log.error("Arresto: oltre %s s, esco senza finire (cio' che non e' stato salvato e' nel log).", limit)
            return False
        if unsaved := "; ".join(f"{what}: {', '.join(names)}" for what, names in failed.items() if names):
            log.error("Arresto: NON salvati: %s.", unsaved)
        else:
            log.info("Arresto: tutto salvato (personaggi, stanze SAVE_ROOM, obiettivi).")
        return not unsaved

    async def shell_callback(self, reader: ReaderType, writer: WriterType) -> None:
        """Una connessione: controlli di sicurezza all'ingresso, MSSP, poi login e gioco (`_session`)."""
        ip = client_ip(writer)
        offer_mssp(self, writer)
        if reason := self.security.connect(ip):
            if reason == "locked":
                writer.write(self.i18n.t("login.locked", minutes=minutes_left(self.security.locked(ip))) + "\r\n")
            else:
                writer.write(self.i18n.t("login.too_many_connections") + "\r\n")
            writer.close()
            return
        try:
            await self._session(reader, writer)
        finally:
            self.security.disconnect(ip)

    async def _session(self, reader: ReaderType, writer: WriterType) -> None:
        self.connecting += 1
        try:
            player = await Player.do_login(self, reader, writer)
        except ConnectionError:  # reset o pipe rotta: il client se n'e' andato
            log.info(
                "Client disconnected during login (peer %s)",
                writer.get_extra_info("peername"),
            )
            return
        except Exception as exc:
            # un errore nel login non deve lasciare la connessione appesa, ne' chiuderla senza dire perche'
            log.exception("Login fallito (peer %s)", writer.get_extra_info("peername"))
            if "no such column" in str(exc) or "no such table" in str(exc):
                log.error("Il database non e' aggiornato al codice: esegui `uv run pachimud db upgrade`.")
            writer.write(self.i18n.t("errors.login_failed").replace("\n", "\r\n") + "\r\n")
            writer.close()
            return
        finally:
            self.connecting -= 1
        if player is None or player.character is None:
            return
        self.pcs[writer] = player
        METRICS.peak_players = max(METRICS.peak_players, len(self.pcs))
        player.character.srv = self
        try:
            character = player.character
            if character.race_id not in self.race_manager.races:  # razza non piu' esistente (es. rimossa): si riparte da una valida
                fallback = self.race_manager.fallback_id()
                log.warning("%s ha la razza sconosciuta %r: ora %s.", character.name, character.race_id, fallback)
                character.race_id = fallback
            character.ensure_body(
                self.race_manager.races.get(character.race_id or ""), self.class_manager.classes
            )
            if player.reconnected:
                # il personaggio e' gia' nella sua stanza: gli si mostra dov'e', senza rispostarlo
                player.character.room.echo("login.reconnected_room", exclude=[player.character], player=player.character.name, player_gender=player.character.gender)
                player.show_room()
            else:
                if lines := [player.character.t(key, **params) for key, params in rent_mod.apply_on_login(player.character)]:
                    player.character.tell(*lines)
                # stanza salvata assente o inesistente (anche lo 0 dei vecchi salvataggi): parte dalla stanza iniziale
                saved_room = player.character.current_room_vnum
                if saved_room is None or self.zone_manager.get(saved_room).is_void:
                    saved_room = self.cfg.start_room
                    if self.zone_manager.get(saved_room).is_void:
                        log.error("%s: anche la stanza iniziale %s non esiste: il personaggio resta in nessun posto", player.character.name, saved_room)
                player.character.move_to_room(saved_room, None)
                player.character.hometown = saved_room  # la citta' e' dove si entra in gioco
                from pachimud.weather.events import emit  # in funzione: i test lo patchano nel modulo d'origine

                emit("login", player.character)  # estensioni: le taglie pendenti rimettono in campo i cacciatori
            player.send_char_status()
            player.send_char_vitals()
            player.send_room_info()
            log.info(
                "Player %s entered room %s",
                player.character.name,
                player.character.current_room_vnum,
            )
        except Exception:  # un personaggio che non entra in gioco non deve restare appeso senza una parola
            log.exception("Ingresso in gioco di %s fallito", player.character.name)
            self.pcs.pop(writer, None)
            writer.write(self.i18n.t("errors.login_failed").replace("\n", "\r\n") + "\r\n")
            writer.close()
            return
        try:
            await player.start_listening()
        finally:
            if self.shutting_down:
                pass  # l'arresto (`shutdown`) salva tutti i personaggi, dopo aver chiuso le connessioni
            elif player.replaced:  # un'altra connessione ha preso il personaggio: non va salvato ne' tolto dalla stanza
                self.pcs.pop(writer, None)
                writer.close()
            else:
                # salvataggio al logout/disconnessione, anche se cade la connessione
                player.character.last_played_at = datetime.now(UTC)
                player.character.close_session()
                saved = False
                try:
                    await player.character.save_to_db()
                    saved = True
                except Exception:
                    log.exception("Salvataggio di %s fallito alla disconnessione: resta link dead e si riprova.", player.character.name)
                if player.replaced:  # ricollegato durante il salvataggio: il personaggio e' dell'altra connessione
                    self.pcs.pop(writer, None)
                    writer.close()
                elif player.quitting and saved:
                    player.close()
                else:  # anche chi esce con `quit` se il salvataggio e' fallito: resta nel mondo e il salvataggio periodico ritenta
                    self.make_linkdead(player)

    @property
    def player_count(self) -> int:
        """Giocatori collegati (le voci di `pcs`) senza gli immortali con `invisible`: il numero e' pubblico, lo da' MSSP."""
        return sum(1 for player in self.pcs.values() if not getattr(player.character, "invis_level", 0))

    @property
    def version(self) -> str:
        """Versione del pacchetto pachimud, dai metadati installati."""
        return version("pachimud")

    @property
    def start_room(self) -> int:
        """Vnum della stanza di partenza, dalla configurazione."""
        return self.cfg.start_room

    def room(self, room_vnum: int) -> Room:
        """Stanza per vnum, caricando la sua zona se serve; `VOID_ROOM` se non esiste."""
        return self.zone_manager.get(room_vnum)

    @property
    def rooms(self) -> dict[int, Room]:
        """Le stanze caricate in memoria, per vnum."""
        return self.zone_manager.rooms

    def zone(self, zone_vnum: int) -> Zone:
        """Zona per vnum; KeyError se la zona non esiste."""
        return self.zone_manager.zones[zone_vnum]

    @property
    def zones(self) -> dict[int, Zone]:
        """Tutte le zone, per vnum."""
        return self.zone_manager.zones

    def mob(self, instance_id: int) -> Mob:
        """Mob per id di istanza; KeyError se non esiste."""
        return self.mob_manager.mobs[instance_id]

    @property
    def mobs(self) -> dict[int, Mob]:
        """Tutti i mob in gioco, per id di istanza."""
        return self.mob_manager.mobs

    def object(self, instance_id: int) -> Object:
        """Oggetto per id di istanza; KeyError se non esiste."""
        return self.object_manager.objects[instance_id]

    @property
    def objects(self) -> MutableMapping[int, Object]:
        """Il registro degli oggetti in gioco (istanze), per id di istanza."""
        return self.object_manager.objects
