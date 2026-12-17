"""Controlli di `pachimud validate` sulle quest di zona e sugli assegnatari di missioni (`docs/quest.md`).

Codici (tutti errori): `quest-duplicate`, `quest-mob-missing`, `quest-object-missing`, `quest-room-missing`, `quest-requires-missing`
(quest richiesta inesistente), `quest-cycle` (richieste che si chiudono in un giro), `class-unknown` (classe richiesta inesistente).
Lo schema (`schema`) controlla i campi obbligatori di ogni tipo di obiettivo."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from .report import ERROR, Report, yaml_line


Store = dict[int, Any]


def check_quests(report: "Report", files: list[tuple[Any, Path]], mobs: Store, objects: Store, rooms: Store, classes: Any) -> dict[str, Any]:
    """Valida le quest e gli assegnatari dei file `quest*.yaml` gia' letti; ritorna le quest per id (`id -> modello`)."""

    quests: dict[str, Any] = {}
    origins: dict[str, Path] = {}
    for data, file in files:
        for i, quest in enumerate(data.quests):
            if quest.id in quests:
                report.add(ERROR, "quest-duplicate", f"quest '{quest.id}' gia' definita in {origins[quest.id]}", file, yaml_line(file, ("quests", i, "id")))
                continue
            quests[quest.id] = quest
            origins[quest.id] = file
    report.index.quests = {qid: str(file) for qid, file in origins.items()}
    for data, file in files:
        for i, quest in enumerate(data.quests):
            if quests.get(quest.id) is quest:
                _check_quest(report, quest, i, file, quests, mobs, objects, rooms, classes)
        for i, giver in enumerate(data.mission_givers):
            _check_giver(report, giver, i, file, mobs, objects, rooms)
    _check_cycles(report, quests, origins)
    return quests


def _ref(report: Report, kind: str, vnum: int, table: Store, label: str, file: Path, where: str, *loc: Any) -> None:
    """`quest-<kind>-missing` se `vnum` non e' in `table`."""
    if vnum not in table:
        report.add(ERROR, f"quest-{kind}-missing", f"{where}: {label} {vnum} non esiste", file, yaml_line(file, loc))


def _check_quest(report: Report, quest: Any, i: int, file: Path, quests: dict[str, Any], mobs: Store, objects: Store, rooms: Store, classes: Any) -> None:
    """Obiettivi, premi e requisiti di una quest (la numero `i` di `file`)."""
    where = f"quest {quest.id}"
    for j, obj in enumerate(quest.objectives):
        at = ("quests", i, "objectives", j)
        if obj.mob is not None:
            _ref(report, "mob", obj.mob, mobs, "il mob", file, where, *at, "mob")
        if obj.object is not None:
            _ref(report, "object", obj.object, objects, "l'oggetto", file, where, *at, "object")
        if obj.room is not None:
            _ref(report, "room", obj.room, rooms, "la stanza", file, where, *at, "room")
    for j, vnum in enumerate(quest.rewards.objects):
        _ref(report, "object", vnum, objects, "l'oggetto premio", file, where, "quests", i, "rewards", "objects", j)
    for j, qid in enumerate(quest.requires.quests):
        if qid not in quests:
            report.add(ERROR, "quest-requires-missing", f"{where}: la quest richiesta '{qid}' non esiste", file, yaml_line(file, ("quests", i, "requires", "quests", j)))
    for j, cid in enumerate(quest.requires.classes):
        if cid not in classes:
            report.add(ERROR, "class-unknown", f"{where}: la classe '{cid}' richiesta non esiste", file, yaml_line(file, ("quests", i, "requires", "classes", j)))


def _check_giver(report: Report, giver: Any, i: int, file: Path, mobs: Store, objects: Store, rooms: Store) -> None:
    """Mob, bersagli, mob generato e premi di un assegnatario di missioni (il numero `i` di `file`)."""
    where = f"assegnatario {giver.mob}"
    _ref(report, "mob", giver.mob, mobs, "il mob", file, where, "mission_givers", i, "mob")
    for j, vnum in enumerate(giver.mob_targets):
        _ref(report, "mob", vnum, mobs, "il mob bersaglio", file, where, "mission_givers", i, "mob_targets", j)
    for j, vnum in enumerate(giver.object_targets):
        _ref(report, "object", vnum, objects, "l'oggetto bersaglio", file, where, "mission_givers", i, "object_targets", j)
    if giver.generated:
        _ref(report, "mob", giver.generated.mob, mobs, "il mob generato", file, where, "mission_givers", i, "generated", "mob")
        for j, vnum in enumerate(giver.generated.rooms):
            _ref(report, "room", vnum, rooms, "la stanza del mob generato", file, where, "mission_givers", i, "generated", "rooms", j)
    for j, reward in enumerate(giver.rewards):
        if reward.object is not None:
            _ref(report, "object", reward.object, objects, "l'oggetto premio", file, where, "mission_givers", i, "rewards", j, "object")


def _check_cycles(report: "Report", quests: dict[str, Any], origins: dict[str, Path]) -> None:
    """`quest-cycle`: una quest che richiede, direttamente o no, se stessa non si puo' mai iniziare."""

    for qid in quests:
        seen: set[str] = set()
        todo = list(quests[qid].requires.quests)
        while todo:
            cur = todo.pop()
            if cur == qid:
                report.add(ERROR, "quest-cycle", f"quest {qid}: richiede se stessa (direttamente o tramite altre quest)", origins[qid])
                break
            if cur in seen or cur not in quests:
                continue
            seen.add(cur)
            todo.extend(quests[cur].requires.quests)
