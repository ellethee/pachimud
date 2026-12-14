"""Avvisi agli immortali collegati sui salvataggi periodici (personaggi, stanze `SAVE_ROOM`, obiettivi degli account) che falliscono e
che tornano a riuscire. Senza inondarli: uno per giro e per tipo, solo con cio' che ha appena cominciato a fallire (o che si e' appena
salvato di nuovo); finche' una cosa continua a fallire non si ripete."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from pachimud.server.announce import announce


class SaveAlerts:
    """Cosa sta fallendo, per tipo (`characters`, `rooms`, `objectives`), dall'ultimo giro di salvataggio."""

    def __init__(self, srv: Any) -> None:
        self.srv = srv
        self.failing: dict[str, set[str]] = {}

    def report(self, kind: str, failed: Iterable[object]) -> None:
        """Il giro di `kind` e' finito con `failed` non salvati: avvisa gli immortali di quelli nuovi e di quelli tornati a salvarsi
        (chi fallisce sempre resta da salvare e si riprova, quindi chi esce dall'elenco e' stato salvato)."""
        now = {str(name) for name in failed}
        before = self.failing.get(kind, set())
        self.failing[kind] = now
        if new := sorted(now - before):
            announce(self.srv, f"server.save_alert.{kind}_failed", immortals=True, names=", ".join(new))
        if back := sorted(before - now):
            announce(self.srv, f"server.save_alert.{kind}_restored", immortals=True, names=", ".join(back))
