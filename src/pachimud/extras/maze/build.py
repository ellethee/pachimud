"""La griglia di un labirinto: un labirinto perfetto (un solo percorso fra due celle) scavato a caso."""

from __future__ import annotations

from collections import deque
from random import Random

from pachimud.zone.room.enums import Direction

STEPS = {Direction.NORTH: (0, -1), Direction.EAST: (1, 0), Direction.SOUTH: (0, 1), Direction.WEST: (-1, 0)}
"""Le direzioni dei passaggi e di quanto cambiano `x` e `y` (il nord e' `y` minore)."""
Cell = tuple[int, int]
Passages = dict[Cell, set[Direction]]
"""Per ogni cella le direzioni in cui si puo' andare."""


def carve(width: int, height: int, rng: Random) -> Passages:
    """Scava la griglia partendo dall'angolo in basso a sinistra (ricerca in profondita', senza ricorsione): ogni cella e'
    raggiunta e i passaggi sono `larghezza * altezza - 1`."""
    passages: Passages = {(x, y): set() for x in range(width) for y in range(height)}
    start: Cell = (0, height - 1)
    seen: set[Cell] = {start}
    stack: list[Cell] = [start]
    while stack:
        x, y = stack[-1]
        free = [(d, (x + dx, y + dy)) for d, (dx, dy) in STEPS.items() if (x + dx, y + dy) in passages and (x + dx, y + dy) not in seen]
        if not free:
            stack.pop()
            continue
        direction, cell = rng.choice(free)
        passages[(x, y)].add(direction)
        passages[cell].add(direction.opposite)
        seen.add(cell)
        stack.append(cell)
    return passages


def farthest(passages: Passages, start: Cell) -> Cell:
    """La cella piu' lontana da `start` seguendo i passaggi (l'uscita del labirinto)."""
    dist, queue = {start: 0}, deque([start])
    while queue:
        x, y = queue.popleft()
        for direction in passages[(x, y)]:
            dx, dy = STEPS[direction]
            if (nxt := (x + dx, y + dy)) not in dist:
                dist[nxt] = dist[(x, y)] + 1
                queue.append(nxt)
    return max(dist, key=lambda c: dist[c])
