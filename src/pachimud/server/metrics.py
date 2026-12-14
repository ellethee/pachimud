"""Metriche minime del server, in memoria dall'avvio del processo (docs/osservabilita.md).

I contatori sono interi aggiornati dove succede la cosa (un `+= 1` nel percorso caldo). Il resto si legge da cio' che il server tiene
gia', e solo quando qualcuno chiede le metriche: giocatori (`pcs`, `linkdead`), durate dei pulse (`Ticker.timings`), avvio
(`started_at`), memoria (`/proc`). Le leggono il comando `world` degli immortali, livectl `perf.stats` e la riga `Metriche:` del log
(`logging.metrics_interval`)."""

from __future__ import annotations

import os
import time
from logging import getLogger
from typing import Any

log = getLogger(__name__)

METRICS_INTERVAL = 300
"""Secondi fra due righe `Metriche:` del log se `logging.metrics_interval` non c'e' (0 = nessuna riga)."""
ALERT_EVERY = 60.0
"""Secondi minimi fra due avvisi `Sysmess:` agli immortali per i comandi che falliscono: gli errori in mezzo vanno solo nel log e nel
contatore."""


class Metrics:
    """I contatori dall'avvio del processo (uno solo per processo: `METRICS`)."""

    __slots__ = ("commands", "command_errors", "logins", "login_failures", "saves", "save_failures", "last_save", "peak_players",
                 "alerted_at")

    def __init__(self) -> None:
        self.commands = 0
        """Comandi eseguiti (trovati fra quelli che il giocatore puo' usare), anche quelli finiti con un errore."""
        self.command_errors = 0
        """Comandi finiti con un'eccezione non prevista (`command_failed`)."""
        self.logins = 0
        """Accessi a un account riusciti (password giusta o account nuovo)."""
        self.login_failures = 0
        """Password sbagliate."""
        self.saves = 0
        """Salvataggi di un personaggio riusciti (periodico, `save`, uscita, link dead, arresto)."""
        self.save_failures = 0
        """Salvataggi di un personaggio falliti, scaduti o interrotti."""
        self.last_save = 0.0
        """Istante (secondi unix) dell'ultimo salvataggio riuscito; 0 = nessuno."""
        self.peak_players = 0
        """Massimo di giocatori in gioco insieme."""
        self.alerted_at = float("-inf")
        """Ultimo avviso agli immortali per un comando fallito (`time.monotonic`)."""

    def command_failed(self, srv: Any, command: str, name: str) -> None:
        """Il comando `command` di `name` ha sollevato un'eccezione (da chiamare dentro l'`except`): conta l'errore, logga il traceback
        con personaggio e comando (mai gli argomenti: un `tell` e' privato) e avvisa gli immortali, al massimo uno ogni `ALERT_EVERY`
        secondi (un errore che si ripete a ogni comando non li inonda)."""
        from pachimud.server.announce import announce  # in funzione: rompe un ciclo di import (announce -> character)

        self.command_errors += 1
        log.exception("Comando %s fallito per %s", command, name)
        now = time.monotonic()
        if now - self.alerted_at >= ALERT_EVERY:
            self.alerted_at = now
            announce(srv, "server.command_error", immortals=True, command=command, name=name, errors=self.command_errors)


METRICS = Metrics()


def rss_mb() -> float | None:
    """Memoria residente del processo in MB (`/proc/self/statm`: Linux, Docker); `None` dove non c'e'."""
    try:
        with open("/proc/self/statm") as f:
            return round(int(f.read().split()[1]) * os.sysconf("SC_PAGE_SIZE") / 2**20, 1)
    except (OSError, ValueError, IndexError):
        return None


def snapshot(srv: Any) -> dict[str, Any]:
    """Le metriche di `srv` adesso, in un dizionario piatto: le stesse chiavi nella riga del log e in livectl. `None` = non misurato
    (nessun pulse ancora, nessun salvataggio riuscito, memoria fuori da Linux). Le durate sono gli ultimi campioni di `Ticker.timings`
    (`docs/prestazioni.md`); `slow_pulses` conta i pulse oltre il budget dall'avvio (o dall'ultimo `perf.stats` con `reset`)."""
    timings = getattr(getattr(srv, "ticker", None), "timings", {})
    pulse = timings["pulse"].summary() if "pulse" in timings else {}
    lag = timings["lag"].summary() if "lag" in timings else {}
    m, now = METRICS, time.time()
    return {
        "uptime_s": int(now - srv.started_at),
        "players": len(srv.pcs),
        "linkdead": len(srv.linkdead),
        "peak_players": max(m.peak_players, len(srv.pcs)),
        "commands": m.commands,
        "command_errors": m.command_errors,
        "logins": m.logins,
        "login_failures": m.login_failures,
        "saves": m.saves,
        "save_failures": m.save_failures,
        "last_save_age_s": int(now - m.last_save) if m.last_save else None,
        "pulse_p95_ms": pulse.get("p95_ms"),
        "lag_p95_ms": lag.get("p95_ms"),
        "slow_pulses": pulse.get("over_budget", 0),
        "rss_mb": rss_mb(),
    }


def log_line(srv: Any) -> str:
    """`snapshot` come `chiave=valore` separati da spazi (`-` = non misurato): una riga facile da cercare con grep e da leggere a
    occhio in `docker compose logs` o `journalctl`."""
    return " ".join(f"{key}={'-' if value is None else value}" for key, value in snapshot(srv).items())
