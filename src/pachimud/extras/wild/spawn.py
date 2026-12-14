"""I mob che compaiono a caso nelle celle della wild, in base al terreno (`spawns:` di un terreno di `wild*.yaml`)."""

from __future__ import annotations

from collections import Counter
from random import choice
from typing import Any

from pachimud.extras.wild.blocks import WildBlock

KEY = "wild_block"
"""La chiave di `Mob.ext` col numero del blocco in cui il mob e' comparso: conta per il tetto `max` di quel blocco."""


def spawn_block(srv: Any, block: WildBlock, alive: Counter[tuple[int, int]]) -> None:
    """Porta i mob di ogni terreno del blocco fino al loro `max`, in celle a caso di quel terreno (non sugli ingressi)."""
    for symbol, terrain in block.model.terrains.items():
        if not terrain.spawns:
            continue
        cells = [(x, y) for y, row in enumerate(block.model.rows) for x, c in enumerate(row) if c == symbol and (x, y) not in block.links]
        if not cells:
            continue
        for spawn in terrain.spawns:
            for _ in range(spawn.max - alive[(block.number, spawn.mob)]):
                if (mob := srv.mob_manager.get_new_instance(spawn.mob)) is None:
                    break
                vnum = block.vnum(*choice(cells))
                block.manager.rooms.get(vnum)  # crea la cella
                block.zone.mobs[mob.instance_id] = mob
                mob.ext[KEY] = block.number
                mob.home_vnum = vnum
                mob.move_to_room(vnum)
                alive[(block.number, spawn.mob)] += 1


def spawn_wild(srv: Any) -> None:
    """Un'ora di gioco: rimpiazza i mob casuali che mancano in tutti i blocchi caricati."""
    cells = srv.zone_manager.rooms.ext.get("wild")
    if cells is None:
        return
    alive = Counter((m.ext[KEY], m.vnum) for m in srv.mob_manager.mobs.values() if KEY in m.ext)
    for block in list(cells.blocks.values()):
        spawn_block(srv, block, alive)
