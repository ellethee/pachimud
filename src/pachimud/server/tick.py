from __future__ import annotations

import asyncio
import gc
import time
from collections import defaultdict, deque
from collections.abc import Awaitable, Callable
from logging import getLogger
from typing import TYPE_CHECKING

from pachimud.common.helpers.online import online_characters
from pachimud.fight.combat import mobile_activity_async, perform_violence_async
from pachimud.character.regen import tick_character, tick_mob
from pachimud.object.damage import decay_all
from pachimud.quest import missions
from pachimud.server.metrics import log_line
from pachimud.server.save_alerts import SaveAlerts
from pachimud.trigger import engine
from pachimud.weather import emit
from pachimud.zone.flow import flow_tick
from pachimud.transport.service import tick
from pachimud import objectives
from pachimud.objectives.service import DIRTY

if TYPE_CHECKING:
    from pachimud.character.character import Character
    from pachimud.server.pachimud_server import PachimudServer

log = getLogger(__name__)

PulseHandler = Callable[[], Awaitable[None]]
GMCP_PULSES = 4
"""Ogni quanti pulse si mandano i pacchetti GMCP cambiati (1 secondo)."""
BUDGET_MS = 50.0
"""Oltre questo un giro del loop e' lag per tutti i giocatori (docs/prestazioni.md): le misure lo contano in `over_budget`."""
WINDOW = 4096
"""Campioni recenti tenuti per ogni misura, da cui si calcola il p95 (a 4 pulse al secondo: ~17 minuti per quelle di ogni pulse)."""


class Timing:
    """Le durate di una misura del Ticker in millisecondi: contatori in memoria dall'avvio (o dall'ultimo azzeramento) e gli
    ultimi `WINDOW` campioni per il p95. Costa due `perf_counter` e un `append` a misura."""

    __slots__ = ("count", "total", "max", "over", "recent")

    def __init__(self) -> None:
        self.count, self.total, self.max, self.over = 0, 0.0, 0.0, 0
        self.recent: deque[float] = deque(maxlen=WINDOW)

    def add(self, ms: float) -> None:
        """Registra una durata."""
        self.count += 1
        self.total += ms
        self.max = max(self.max, ms)
        self.over += ms > BUDGET_MS
        self.recent.append(ms)

    def summary(self) -> dict[str, float | int]:
        """`count`, `mean_ms`, `p95_ms` (sugli ultimi `WINDOW` campioni), `max_ms` e `over_budget` (quante oltre `BUDGET_MS`)."""
        recent = sorted(self.recent)
        p95 = recent[int(0.95 * (len(recent) - 1))] if recent else 0.0
        return {"count": self.count, "mean_ms": round(self.total / self.count, 3) if self.count else 0.0, "p95_ms": round(p95, 3),
                "max_ms": round(self.max, 3), "over_budget": self.over}


class Ticker:
    """Loop globale a impulsi (*pulse*) in stile ROM/Diku.

    Ogni handler è registrato con una cadenza in pulse: viene eseguito quando il contatore
    è multiplo di `every`. Il tempo si ricalcola dall'avvio, così i ritardi non si accumulano.
    """

    def __init__(self, server: "PachimudServer"):
        self.server = server
        self.pulse = 0
        self._save_task: asyncio.Task[None] | None = None
        """Il salvataggio periodico in corso (`save_characters`)."""
        self._gc_started = 0.0
        """Inizio della raccolta del garbage collector in corso (`_on_gc`)."""
        self.save_alerts = SaveAlerts(server)
        """Avvisi agli immortali sui salvataggi periodici che falliscono e tornano a riuscire."""
        self.handlers: list[tuple[int, PulseHandler]] = []
        self.timings: defaultdict[str, Timing] = defaultdict(Timing)
        """Durate per handler (col suo nome), `pulse` (tutti gli handler di un pulse), `lag` (ritardo d'inizio del pulse rispetto
        all'orario: misura anche i comandi dei giocatori che occupano il loop), `save_round` (un giro del salvataggio periodico) e `gc` (le
        raccolte del garbage collector dalla generazione 1 in su: pause del loop).
        Lette da livectl `perf.stats` e da `tools/load_test.py`."""
        cfg = server.cfg
        self.on_pulse(cfg.pulse_tick, self.tick_characters)
        self.on_pulse(cfg.pulse_save, self.save_characters)
        self.on_pulse(cfg.pulse_save, self.save_rooms)
        self.on_pulse(cfg.pulse_zone, self.update_zones)
        self.on_pulse(cfg.pulse_violence, self.violence)
        self.on_pulse(cfg.pulse_mobile, self.mobiles)
        self.on_pulse(1, self.flow)
        self.on_pulse(max(1, 1000 // cfg.pulse_ms), self.second)
        self.on_pulse(max(1, 1000 // cfg.pulse_ms), self.transports)
        self.gmcp_every = max(1, GMCP_PULSES // cfg.performance.gmcp_slices)
        self.gmcp_slices = GMCP_PULSES // self.gmcp_every
        self._gmcp_next = 0
        self.on_pulse(self.gmcp_every, self.gmcp)
        self.on_pulse(cfg.pulse_tick, server.expire_linkdead)
        self.on_pulse(max(1, cfg.secs_per_mud_hour * 1000 // cfg.pulse_ms), self.mud_hour)

    def on_pulse(self, every: int, handler: PulseHandler) -> None:
        """Registra `handler` da eseguire ogni `every` pulse."""
        self.handlers.append((every, handler))

    async def tick_characters(self) -> None:
        """Rigenerazione, fame/sete e veleno per i giocatori connessi e i link dead; gli effetti temporanei e il veleno anche per i
        mob (un mob addormentato da una trappola si risveglia da solo: ai giocatori serve `wake`)."""
        for mob in list(self.server.mobs.values()):
            try:
                tick_mob(mob)
            except Exception:  # una creatura rotta non ferma il tick di tutte le altre
                log.exception("tick: errore per il mob %r", getattr(mob, "name", mob))
        carriers = online_characters(self.server)
        carriers += [c for c, _ in self.server.linkdead.values()]
        decay_all(self.server.zone_manager.rooms.values(), [*self.server.mobs.values(), *carriers])
        for player in list(self.server.pcs.values()):
            try:
                character = getattr(player, "character", None)
                if character is None:
                    continue
                missions.expire(character)  # il tempo di una missione scade anche se il giocatore non fa nulla
                messages = tick_character(character, character.room)
                player.send_message("\n".join([player.t("tick.passes"), *(character.t(m) for m in messages)]))
                player.send_char_vitals()
            except Exception:
                log.exception("tick: errore per il giocatore %r", getattr(getattr(player, "character", None), "name", player))
        for character, _ in list(self.server.linkdead.values()):  # un link dead resta fra le creature in gioco
            try:
                tick_character(character, character.room)
            except Exception:
                log.exception("tick: errore per il link dead %r", getattr(character, "name", character))

    async def mud_hour(self) -> None:
        """Un'ora di gioco: sole, luna e tempo."""
        weather = self.server.weather
        self.server.send_weather(weather.update(self.server.game_time()))
        signals, weather.signals = weather.signals, []
        for name in signals:
            emit(name, self.server)
        engine.world_hour(self.server, weather.hour)
        emit("hour", self.server)  # chi si e' iscritto (estensioni) ha il suo lavoro a ogni ora-mud

    async def violence(self) -> None:
        """Un round di combattimento, cedendo il loop ogni ~20 ms."""
        await perform_violence_async(self.server)

    async def mobiles(self) -> None:
        """I mob aggressivi attaccano."""
        await mobile_activity_async(self.server)

    async def gmcp(self) -> None:
        """I pacchetti GMCP (vitali, stato, stanza, estensioni...) che sono cambiati, ai giocatori che li hanno chiesti.
        A scaglioni: a ogni chiamata tocca a 1/`gmcp_slices` dei giocatori (a rotazione, ognuno una volta al secondo),
        cosi' i 300 `sync` non cadono tutti nello stesso istante. Cede il loop dopo ogni giocatore: con 50 giocatori e 100 mob nella stessa
        stanza i `sync` di uno scaglione tenevano il loop fermo per ~400 ms (cedere ogni tot ms non bastava: misurato)."""
        from pachimud.server.gmcp.sync import sync  # in funzione: i test lo patchano nel modulo d'origine

        current = (self.pulse // self.gmcp_every) % self.gmcp_slices
        for player in list(self.server.pcs.values()):
            if getattr(player, "gmcp_supports", None):
                if getattr(player, "gmcp_slot", -1) < 0:
                    player.gmcp_slot, self._gmcp_next = self._gmcp_next, (self._gmcp_next + 1) % self.gmcp_slices
                if player.gmcp_slot != current:
                    continue
                try:
                    sync(player)
                except Exception:
                    log.exception("gmcp: errore per il giocatore %r", getattr(getattr(player, "character", None), "name", player))
                await asyncio.sleep(0)

    async def second(self) -> None:
        """Un secondo: chi si e' iscritto all'evento `second` (estensioni) fa il suo giro."""
        emit("second", self.server)

    async def transports(self) -> None:
        """Un secondo: le carrozze e i battelli che hanno finito la sosta vanno alla fermata dopo (`transport/service.py`)."""

        try:
            tick(self.server)
        except Exception:
            log.exception("trasporti: errore nel giro")

    async def flow(self) -> None:
        """Le correnti d'acqua e le stanze teletrasporto (`zone/flow.py`)."""
        flow_tick(self.server)

    async def update_zones(self) -> None:
        """Fa invecchiare le zone e resetta quelle scadute, cedendo il loop dopo ogni reset: i comandi dei
        giocatori non aspettano tutti i reset del minuto (ognuno scandisce gli oggetti del mondo)."""
        for _ in self.server.zone_manager.update_steps():
            await asyncio.sleep(0)

    async def save_characters(self) -> None:
        """Avvia il salvataggio periodico dei giocatori (connessi e link dead) in un task a parte: il Ticker non aspetta il
        database. Se il giro precedente non e' finito non ne parte un altro."""
        if self._save_task is not None and not self._save_task.done():
            log.warning("salvataggio periodico: il giro precedente non e' ancora finito, salto questo")
            return
        self._save_task = asyncio.create_task(self._save_all_characters())

    async def _save_all_characters(self) -> None:
        """Salva i personaggi cambiati a blocchi (`performance.save_concurrency` alla volta), ognuno con il suo tetto di tempo
        (`performance.save_timeout`); un salvataggio fallito o scaduto resta `dirty` e si riprova al giro dopo."""
        perf = self.server.cfg.performance
        gate = asyncio.Semaphore(perf.save_concurrency)
        started = time.perf_counter()

        failed: list[str] = []

        async def save(character: Character) -> None:
            async with gate:
                try:
                    await asyncio.wait_for(character.save_if_dirty(), perf.save_timeout or None)
                except Exception:  # anche TimeoutError: un personaggio non ferma gli altri
                    log.exception("salvataggio periodico di %r fallito", getattr(character, "name", "?"))
                    failed.append(getattr(character, "name", "?"))

        characters = online_characters(self.server)
        characters += [c for c, _ in list(self.server.linkdead.values())]  # anche i link dead: un crash non li perde
        await asyncio.gather(*(save(c) for c in characters))
        self.save_alerts.report("characters", failed)

        try:
            accounts = await asyncio.wait_for(objectives.flush(), perf.save_timeout or None)  # contatori degli obiettivi di profilo
        except Exception:
            log.exception("salvataggio periodico: obiettivi non salvati")
            accounts = [str(getattr(a, "username", i)) for i, a in DIRTY.items()]  # scaduto: restano tutti da salvare
        self.save_alerts.report("objectives", accounts)
        self.timings["save_round"].add((time.perf_counter() - started) * 1000)

    async def log_metrics(self) -> None:
        """La riga `Metriche:` nel log, a livello INFO (`logging.metrics_interval`, docs/osservabilita.md)."""
        log.info("Metriche: %s", log_line(self.server))

    async def save_rooms(self) -> None:
        """Salva su DB gli oggetti a terra delle stanze `SAVE_ROOM` cambiate."""
        await self.server.room_store.save()
        self.save_alerts.report("rooms", self.server.room_store.failed)

    def _on_gc(self, phase: str, info: dict[str, int]) -> None:
        """`gc.callbacks`: la durata delle raccolte dalla generazione 1 in su (`gc` in `timings`); quelle della 0 sono troppo frequenti
        e brevi. Sono pause del loop intero: con molti oggetti una raccolta grande arriva a decine di ms (`performance.gc_freeze`)."""
        if info["generation"] < 1:
            return
        if phase == "start":
            self._gc_started = time.perf_counter()
        elif self._gc_started:
            self.timings["gc"].add((time.perf_counter() - self._gc_started) * 1000)
            self._gc_started = 0.0

    async def run(self) -> None:
        """Esegue il loop dei pulse finché non viene cancellato."""
        period = self.server.cfg.pulse_ms / 1000
        start = time.monotonic()
        gc.callbacks.append(self._on_gc)
        try:
            while True:
                self.pulse += 1
                await asyncio.sleep(max(0, start + self.pulse * period - time.monotonic()))
                pulse_started = time.perf_counter()
                self.timings["lag"].add(max(0.0, time.monotonic() - start - self.pulse * period) * 1000)
                for every, handler in self.handlers:
                    if self.pulse % every == 0:
                        began = time.perf_counter()
                        try:
                            await handler()
                        except Exception:
                            # un handler rotto non deve fermare il tick del mud
                            log.exception(
                                "Errore nell'handler di pulse %s", handler.__name__
                            )
                        self.timings[handler.__name__].add((time.perf_counter() - began) * 1000)
                self.timings["pulse"].add((time.perf_counter() - pulse_started) * 1000)
        finally:
            gc.callbacks.remove(self._on_gc)
            if self._save_task is not None:
                self._save_task.cancel()  # all'arresto salva `save_all`, senza un salvataggio periodico in parallelo
                await asyncio.gather(self._save_task, return_exceptions=True)  # la sua transazione e' annullata prima di `save_all`
