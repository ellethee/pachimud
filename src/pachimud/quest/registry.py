"""Le quest e gli assegnatari di missioni definiti dai file `quest*.yaml` delle zone, letti una volta sola per server."""

from __future__ import annotations

from dataclasses import dataclass, field
from logging import getLogger
from pathlib import Path
from typing import Any

from pachimud.config import load_yaml

from .schema import LoaderMissionGiver, LoaderQuest, LoaderQuestsFile

log = getLogger(__name__)


@dataclass
class QuestBook:
    """Tutte le quest (per id) e gli assegnatari di missioni (per vnum del mob)."""

    quests: dict[str, LoaderQuest] = field(default_factory=dict)
    givers: dict[int, LoaderMissionGiver] = field(default_factory=dict)

    def add(self, data: LoaderQuestsFile) -> None:
        """Aggiunge il contenuto di un file; una quest o un assegnatario gia' noto e' sostituito (vale l'ultimo)."""
        for quest in data.quests:
            self.quests[quest.id] = quest
        for giver in data.mission_givers:
            self.givers[giver.mob] = giver

    @property
    def legend_ids(self) -> set[str]:
        """Le quest che servono per essere una Leggenda."""
        return {q.id for q in self.quests.values() if q.legend}


def load_book(paths: list[Path]) -> QuestBook:
    """Legge i `quest*.yaml` sotto le cartelle di zona `paths`; un file errato e' loggato e saltato (lo segnala `pachimud validate`)."""
    book = QuestBook()
    for path in paths:
        for file in sorted(path.rglob("quest*.yaml")):
            try:
                book.add(load_yaml(file, LoaderQuestsFile))
            except Exception:
                log.exception("Quest: file %s non letto", file)
    return book


def get_book(srv: Any) -> QuestBook:
    """Il registro del server (`srv.quest_book`), letto dalle zone la prima volta; `invalidate` lo fa rileggere."""
    book = getattr(srv, "quest_book", None)
    if book is None:
        manager = srv.zone_manager
        if not manager.zones:
            manager.load_zones()
        book = load_book([p for zone in manager.zones.values() for p in zone.paths])
        srv.quest_book = book
    return book


def invalidate(srv: Any) -> None:
    """Fa rileggere le quest al prossimo accesso (dopo la ricarica delle zone)."""
    srv.quest_book = None
