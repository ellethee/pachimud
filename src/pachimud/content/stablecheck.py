"""Controlli di `pachimud validate` sulle stalle (campo `stable:` dei mob, `docs/cavalcature.md`).

Codici (errori): `stable-mount-missing` (il mob in vendita non esiste), `stable-mount-flag` (non ha il flag `PERSONAL_MOUNT`),
`stable-quest-missing` (la quest richiesta non esiste)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any
from .flags import lookup

if TYPE_CHECKING:
    from .validate import Report


def check_stables(report: "Report", mobs: dict[int, Any], quests: dict[str, Any]) -> None:
    """Valida le cavalcature in vendita e la quest richiesta di ogni mob con `stable`."""
    from .validate import ERROR, yaml_line  # in funzione: rompe un ciclo di import

    for vnum, (_zone, file, i, proto) in mobs.items():
        if proto.stable is None:
            continue
        where = f"mob {vnum}"
        for j, item in enumerate(proto.stable.mounts):
            at = ("mobs", i, "stable", "mounts", j, "mob")
            if item.mob not in mobs:
                report.add(ERROR, "stable-mount-missing", f"{where}: la cavalcatura {item.mob} non esiste", file, yaml_line(file, at))
            elif "PERSONAL_MOUNT" not in {getattr(lookup("mob", f), "name", "") for f in mobs[item.mob][3].flags}:
                report.add(ERROR, "stable-mount-flag", f"{where}: il mob {item.mob} e' in vendita ma non ha il flag PERSONAL_MOUNT", file, yaml_line(file, at))
        if proto.stable.quest and proto.stable.quest not in quests:
            report.add(ERROR, "stable-quest-missing", f"{where}: la quest '{proto.stable.quest}' non esiste", file, yaml_line(file, ("mobs", i, "stable", "quest")))
