"""Le misure della prova di carico (`load_test.py`) a intervalli di tempo: i numeri di fine prova non dicono *quando* le latenze salgono.

Ogni intervallo diventa una riga JSON scritta subito su file (se la prova muore a meta' i dati restano) con la latenza dei comandi
finiti nell'intervallo, cosa ha fatto il server nel frattempo (pulse, lag, GC, salvataggi, reset) e come stava la macchina. `report`
ne fa il riepilogo leggibile.
"""

from __future__ import annotations

import json
import os
import resource
import statistics as st
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

TIMINGS = ("lag", "pulse", "gc", "save_round", "update_zones", "mobiles", "violence")
EVENTS = (("save_round", "salvataggio"), ("update_zones", "update_zones"), ("gc", "GC"), ("reset", "reset Ravnfjord"))


def percentile(xs: list[float], q: float) -> float:
    """Il percentile `q` (0-100) di `xs` (0 se vuota)."""
    if not xs:
        return 0.0
    s = sorted(xs)
    return s[min(len(s) - 1, int(q / 100 * (len(s) - 1) + 0.5))]


def timing_deltas(before: dict[str, Any], after: dict[str, Any]) -> dict[str, list[float]]:
    """Cosa e' successo fra due letture cumulative di `perf.stats`: per misura `[quante, media ms, quante oltre il budget]` (solo quelle
    con almeno un campione nuovo)."""
    out: dict[str, list[float]] = {}
    for name in TIMINGS:
        new = after.get(name)
        old = before.get(name) or {"count": 0, "mean_ms": 0.0, "over_budget": 0}
        if not new or new["count"] <= old["count"]:
            continue
        n = new["count"] - old["count"]
        mean = (new["mean_ms"] * new["count"] - old["mean_ms"] * old["count"]) / n
        out[name] = [n, round(max(0.0, mean), 2), new["over_budget"] - old["over_budget"]]
    return out


def machine() -> dict[str, float]:
    """Come sta la macchina adesso: load average, pressione su CPU e disco negli ultimi 10 s (% del tempo in attesa) e frequenza media
    dei core (un portatile che scalda rallenta). Solo Linux: cio' che non si legge manca."""
    out = {"load1": round(os.getloadavg()[0], 2)}
    for what in ("cpu", "io"):
        try:
            out[f"psi_{what}"] = float(Path(f"/proc/pressure/{what}").read_text().split("avg10=", 1)[1].split()[0])
        except (OSError, IndexError, ValueError):
            pass
    freqs = []
    for f in Path("/sys/devices/system/cpu").glob("cpu[0-9]*/cpufreq/scaling_cur_freq"):
        try:
            freqs.append(int(f.read_text()))
        except (OSError, ValueError):
            pass
    if freqs:
        out["mhz"] = round(st.mean(freqs) / 1000)
    return out


class Recorder:
    """Scrive una riga ogni `every` secondi in `path` (accodando: piu' prove nello stesso file, distinte da `clients`)."""

    def __init__(self, path: Path, every: float, clients: int, db: str, read_process: Callable[[], tuple[float, float]]) -> None:
        self.path, self.every, self.clients, self.db, self.read_process = path, every, clients, db, read_process
        self.latencies: list[float] = []
        """Le latenze (ms) dei comandi finiti nell'intervallo in corso: le aggiungono i client."""
        self.reset_ms: float | None = None
        """Durata dell'ultimo reset di Ravnfjord dell'intervallo in corso, se c'e' stato."""
        self.next = float("inf")
        self.t0 = self.last = 0.0
        self.cpu = self.client_cpu = 0.0
        self.errors = 0
        self.timings: dict[str, Any] = {}

    @staticmethod
    def _client_cpu() -> float:
        ru = resource.getrusage(resource.RUSAGE_SELF)
        return ru.ru_utime + ru.ru_stime

    def start(self) -> None:
        """Da chiamare all'inizio della misura, subito dopo l'azzeramento di `perf.stats`."""
        self.t0 = self.last = time.monotonic()
        self.next = self.t0 + self.every
        self.cpu, self.client_cpu = self.read_process()[1], self._client_cpu()
        self.latencies.clear()

    def sample(self, stats: dict[str, Any], errors: int) -> None:
        """Chiude l'intervallo in corso: `stats` e' la risposta di `perf.stats` adesso, `errors` gli errori dall'inizio."""
        now = time.monotonic()
        span = max(now - self.last, 1e-6)
        rss, cpu = self.read_process()
        client_cpu = self._client_cpu()
        lat = self.latencies[:]
        self.latencies.clear()
        row: dict[str, Any] = {
            "clients": self.clients, "db": self.db, "at": time.strftime("%H:%M:%S"), "t": round(now - self.t0), "span": round(span, 1),
            "n": len(lat), "p50": round(percentile(lat, 50), 1), "p95": round(percentile(lat, 95), 1),
            "p99": round(percentile(lat, 99), 1), "max": round(max(lat, default=0.0), 1), "errors": errors - self.errors,
            "rss_mb": round(rss, 1), "cpu": round(100 * (cpu - self.cpu) / span), "client_cpu": round(100 * (client_cpu - self.client_cpu) / span),
            **machine(), "timings": timing_deltas(self.timings, stats["timings"]),
        }
        if self.reset_ms is not None:
            row["reset_ms"] = round(self.reset_ms, 1)
        with self.path.open("a") as fh:  # aperto e chiuso ogni volta: la riga e' su disco anche se la prova muore
            fh.write(json.dumps(row) + "\n")
        self.last, self.cpu, self.client_cpu, self.errors, self.timings, self.reset_ms = now, cpu, client_cpu, errors, stats["timings"], None
        self.next = now + self.every


def read_rows(path: Path) -> list[dict[str, Any]]:
    """Le righe di un file di intervalli (un'ultima riga troncata da un arresto brusco si salta)."""
    rows = []
    for line in path.read_text().splitlines():
        try:
            rows.append(json.loads(line))
        except ValueError:
            continue
    return rows


def _happened(row: dict[str, Any], event: str) -> bool:
    return ("reset_ms" in row) if event == "reset" else event in row["timings"]


def report(rows: list[dict[str, Any]], slices: int = 12) -> str:
    """Il riepilogo: andamento nel tempo in `slices` fette, p95 negli intervalli con e senza ogni evento, i 5 intervalli peggiori."""
    if not rows:
        return "nessun intervallo registrato"
    out: list[str] = []
    for key in dict.fromkeys((r["clients"], r["db"]) for r in rows):
        run = [r for r in rows if (r["clients"], r["db"]) == key]

        def med(part: list[dict[str, Any]], field: str) -> str:
            xs = [r[field] for r in part if field in r]
            return f"{st.median(xs):.0f}" if xs else "-"

        out.append(f"== intervalli: {key[0]} client, {key[1]}, {len(run)} intervalli, {run[-1]['t']} s ==")
        out.append(f"  {'ora':8} {'p50':>6} {'p95':>6} {'p95 peggiore':>12} {'max':>6} {'CPU srv%':>8} {'RSS':>5} {'load':>5} {'psi cpu':>7} {'psi io':>6} {'MHz':>5}")
        size = -(-len(run) // slices)
        for i in range(0, len(run), size):
            part = run[i:i + size]
            out.append(f"  {part[0]['at']:8} {med(part, 'p50'):>6} {med(part, 'p95'):>6} {max(r['p95'] for r in part):>12.0f} "
                       f"{max(r['max'] for r in part):>6.0f} {med(part, 'cpu'):>8} {med(part, 'rss_mb'):>5} {med(part, 'load1'):>5} "
                       f"{med(part, 'psi_cpu'):>7} {med(part, 'psi_io'):>6} {med(part, 'mhz'):>5}")
        out.append("  (ms; p50, p95 e le colonne della macchina sono la mediana degli intervalli della fetta)")
        out.append("  p95 mediano degli intervalli in cui e' successo / non e' successo:")
        for event, label in EVENTS:
            yes = [r["p95"] for r in run if _happened(r, event)]
            no = [r["p95"] for r in run if not _happened(r, event)]
            fmt = lambda xs: f"{st.median(xs):6.0f} ms ({len(xs)})" if xs else "     - (0)"  # noqa: E731
            out.append(f"    {label:16} con {fmt(yes)}   senza {fmt(no)}")
        out.append("  i 5 intervalli peggiori:")
        for r in sorted(run, key=lambda r: r["p95"], reverse=True)[:5]:
            what = [f"{name} {v[0]}x{v[1]:.0f}ms" for name, v in r["timings"].items() if name in ("lag", "gc", "save_round", "update_zones")]
            if "reset_ms" in r:
                what.append(f"reset {r['reset_ms']:.0f}ms")
            out.append(f"    {r['at']}  p95 {r['p95']:5.0f}  max {r['max']:5.0f}  CPU {r['cpu']}%  load {r['load1']}  {', '.join(what)}")
    return "\n".join(out)
