"""Controlli di `pachimud validate` sulla wilderness (`wild*.yaml`, `docs/wild.md`).

Codici: `wild-duplicate` (errore, numero di blocco gia' usato), `wild-range` (errore, le celle escono dai vnum della zona),
`wild-vnum-collision` (errore, una stanza normale ha il vnum di una cella), `wild-flag-unknown` (errore), `wild-link-target-missing`
(errore, l'ingresso porta a una stanza che non c'e'),
`wild-neighbor-missing`, `wild-spawn-mob-missing` (errori), `wild-neighbor-one-way` (avviso), `wild-link-no-return` (avviso, la stanza d'ingresso non ha un'uscita verso la cella),
`wild-no-links` (avviso, un blocco senza ingressi non si raggiunge)."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from pachimud.content.flags import lookup
from pachimud.extras.wild.schema import BLOCK_SIZE, LoaderWildBlock
from pachimud.content.report import ERROR, Report, WARNING, yaml_line



def cell_vnums(block: LoaderWildBlock) -> range:
    """Dal primo all'ultimo vnum del blocco (la griglia e' quadrata solo se i lati sono uguali: dentro ci sono anche vnum non usati)."""
    return range(block.block * BLOCK_SIZE, block.block * BLOCK_SIZE + (len(block.rows[0]) - 1) * 100 + len(block.rows))


def is_cell(block: LoaderWildBlock, vnum: object) -> bool:
    """Il vnum e' una cella della griglia del blocco."""
    if not isinstance(vnum, int):
        return False
    x, y = divmod(vnum - block.block * BLOCK_SIZE, 100)
    return 0 <= x < len(block.rows[0]) and 0 <= y < len(block.rows)


def check_wild(report: "Report", files: list[tuple[Any, Path, Any]], rooms: Any) -> None:
    """Valida i `wild*.yaml` gia' letti (con la zona di ciascuno) contro le stanze: numeri, intervalli, flag e ingressi."""

    seen: dict[int, Path] = {}
    blocks = {b.block: b for data, _, _ in files for b in data.blocks}
    for data, file, zone in files:
        for i, block in enumerate(data.blocks):
            where, at = f"blocco {block.block}", lambda *key, i=i: yaml_line(file, ("blocks", i, *key))  # noqa: E731
            if block.block in seen:
                report.add(ERROR, "wild-duplicate", f"{where}: numero gia' usato in {seen[block.block]}", file, at("block"))
            seen[block.block] = file
            rooms.virtual.append(lambda vnum, b=block: vnum // BLOCK_SIZE == b.block and is_cell(b, vnum))  # le celle valgono come stanze
            cells = cell_vnums(block)
            if cells.start < zone.bottom_vnum or cells[-1] > zone.top_vnum:
                report.add(ERROR, "wild-range", f"{where}: i vnum {cells.start}-{cells[-1]} non stanno in {zone.bottom_vnum}-{zone.top_vnum} della zona '{zone.zone_id}'", file, at("block"))
            for vnum in (v for v in dict.keys(rooms) if v in cells and is_cell(block, v)):
                report.add(ERROR, "wild-vnum-collision", f"{where}: la stanza {vnum} ha il vnum di una cella", file, at("block"))
            _check_terrain_flags(report, where, at, block, file)
            _check_neighbors(report, where, at, block, file, blocks)
            for spawn in (s for t in block.terrains.values() for s in t.spawns):
                if spawn.mob not in rooms.mobs:
                    report.add(ERROR, "wild-spawn-mob-missing", f"{where}: il mob {spawn.mob} di `spawns` non esiste", file, at("terrains"))
            _check_links(report, where, at, block, file, rooms)


def _check_terrain_flags(report: Report, where: str, at: Callable[..., int | None], block: LoaderWildBlock, file: Path) -> None:
    """`wild-flag-unknown`: i flag dei terreni del blocco sono flag di stanza."""
    for symbol, terrain in block.terrains.items():
        for flag in terrain.flags:
            if lookup("room", flag) is None:
                report.add(ERROR, "wild-flag-unknown", f"{where}, terreno '{symbol}': il flag '{flag}' non esiste", file, at("terrains", symbol, "flags"))


def _check_neighbors(report: Report, where: str, at: Callable[..., int | None], block: LoaderWildBlock, file: Path, blocks: dict[int, Any]) -> None:
    """I blocchi contigui esistono (errore) e ricambiano dal lato opposto (avviso)."""
    opposite = {"NORTH": "SOUTH", "SOUTH": "NORTH", "EAST": "WEST", "WEST": "EAST"}
    for side, number in block.neighbors.items():
        if number not in blocks:
            report.add(ERROR, "wild-neighbor-missing", f"{where}: il blocco contiguo {number} non esiste", file, at("neighbors", side))
        elif blocks[number].neighbors.get(opposite[side]) != block.block:
            report.add(WARNING, "wild-neighbor-one-way", f"{where}: il blocco {number} non ha {opposite[side]}: {block.block}", file, at("neighbors", side))


def _check_links(report: Report, where: str, at: Callable[..., int | None], block: LoaderWildBlock, file: Path, rooms: Any) -> None:
    """Il blocco si raggiunge; ogni ingresso porta a una stanza che c'e' e che ha un'uscita verso la sua cella."""
    if not block.links and not block.neighbors:
        report.add(WARNING, "wild-no-links", f"{where}: nessun ingresso (`links`): non si raggiunge", file, at("block"))
    for j, link in enumerate(block.links):
        target = rooms.get(link.target_vnum)
        if target is None:
            report.add(ERROR, "wild-link-target-missing", f"{where}, ingresso {link.x},{link.y}: la stanza {link.target_vnum} non esiste", file, at("links", j, "target_vnum"))
            continue
        cell = block.block * BLOCK_SIZE + link.x * 100 + link.y
        if not any(ex.target_vnum == cell for ex in target[3].exits.values()):
            report.add(WARNING, "wild-link-no-return", f"{where}, ingresso {link.x},{link.y}: la stanza {link.target_vnum} non ha un'uscita verso la cella {cell}", file, at("links", j, "target_vnum"))
