"""L'unico `PachimudServer` del processo: sta in un modulo a parte perche' lo chiedono modelli e comandi che il server stesso importa."""

from __future__ import annotations

from pathlib import Path
from threading import Lock
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pachimud.server.pachimud_server import PachimudServer

_instance: PachimudServer | None = None
_lock: Lock = Lock()


def get_server(cfg_path: str | Path | None = None) -> PachimudServer:
    """Il server del processo, creato alla prima chiamata (che deve dare `cfg_path`)."""
    global _instance

    if _instance is None:
        with _lock:
            # Secondo controllo dentro il lock per evitare race condition
            if _instance is None:
                if cfg_path is None:
                    raise ValueError("Devi specificare 'cfg_path' la prima volta!")
                from pachimud.server.pachimud_server import PachimudServer  # in funzione: il server importa mezzo mondo

                _instance = PachimudServer(cfg_path)

    return _instance
