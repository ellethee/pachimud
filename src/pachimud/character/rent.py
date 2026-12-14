"""Pensione dell'equipaggiamento: `rent`, `offer`, `forcerent` e il conto al rientro.

L'equipaggiamento di chi esce con `rent` costa `cost_per_day` al giorno; l'inventario si salva
sempre col personaggio, quindi `rent` segna solo *quando* si e' lasciato il gioco (`rented_at`) e *quanto costa* al giorno
(`rent_cost`). Al rientro (`apply_on_login`) si addebitano i giorni trascorsi; chi non puo' pagare perde
l'equipaggiamento ("La tua roba e' stata venduta"). Un `quit` senza `rent` non costa nulla e non cambia niente."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from pachimud.character.ego import ego_clash
from pachimud.character.equipment import unequip
from pachimud.character.classes.abilities import classes_of
from pachimud.character.saving import is_immortal, max_level
from pachimud.object.object import CORPSE_VNUM, MONEY_VNUM, SCRAP_VNUM, Object
from pachimud.object.trap import cure_poison
from pachimud.skill.effects import revert_affect

if TYPE_CHECKING:
    from pachimud.character.character import Character
    from pachimud.character.creature import Creature

SECS_PER_DAY = 24 * 3600
MIN_COST = 100
"""Costo minimo al giorno (`cost->total_cost = 100`)."""
MAX_OBJ_SAVE = 200
"""Massimo di oggetti che si possono custodire (`MAX_OBJ_SAVE`)."""
LIM_ITEM_COST_MIN = 20000
"""Un oggetto che costa almeno questo e' "raro" (`LIM_ITEM_COST_MIN`): ce ne sono al massimo `max_limited(livello)` a testa."""
MAX_LIM_ITEMS = 18
EGO_FLOOR = -10
"""Sotto questo scontro di ego la locanda non tiene l'oggetto."""
RESTORE_AFTER = 12 * 3600
"""Dopo 12 ore fuori si rientra in piena forma."""
CLEAR_AFFECTS_AFTER = 24 * 3600
"""Dopo 24 ore fuori scompaiono tutti gli effetti, anche quelli cattivi."""
SYNTHETIC_VNUMS = frozenset({MONEY_VNUM, SCRAP_VNUM, CORPSE_VNUM})
"""Oggetti senza prototipo: monete, resti e cadaveri non si custodiscono."""


def max_limited(level: int) -> int:
    """Quanti oggetti rari si possono custodire a questo livello."""
    for top, cap in ((10, 2), (15, 5), (20, 7), (25, 9), (30, 13), (35, 15), (40, 16), (45, 17)):
        if level <= top:
            return cap
    return MAX_LIM_ITEMS


def cost_per_day(item: Object) -> int:
    """`cost_per_day` dell'oggetto (`rent` del prototipo, o quello dell'istanza)."""
    return int(item.overrides.get("rent", getattr(item.proto, "rent", 0)))


def count_limited(item: Object) -> int:
    """Gli oggetti rari (costo da `LIM_ITEM_COST_MIN`) di `item` e di quanto contiene."""
    return (1 if item.cost >= LIM_ITEM_COST_MIN else 0) + sum(count_limited(c) for c in item.contents)


@dataclass
class RentOffer:
    """Il conto di una pensione."""

    ok: bool = True
    cost: int = MIN_COST
    """Monete al giorno."""
    carried: int = 0
    """Oggetti da custodire (contenuti compresi)."""
    limited: int = 0
    """Oggetti rari."""
    failure: str | None = None
    """Perche' non si puo': `refused` (un oggetto non si tiene, vedi `item`), `nothing`, `limited` (vedi `cap`), `too_many`, `monk`,
    `poor` (non si puo' pagare)."""
    item: Object | None = None
    cap: int = 0
    lines: list[tuple[Object, int, bool]] = field(default_factory=list)
    """Per ogni oggetto valido: (oggetto, costo al giorno, e' raro): la lista di `offer`."""


def _add(ch: Creature, item: Object, offer: RentOffer) -> None:
    """Il costo di `item` e di quanto contiene; il primo oggetto che la locanda non tiene azzera l'offerta."""
    if not offer.ok:
        return
    if item.vnum not in SYNTHETIC_VNUMS and ego_clash(ch, item) >= EGO_FLOOR and cost_per_day(item) >= 0:
        offer.cost += cost_per_day(item)
        offer.carried += 1
        offer.lines.append((item, cost_per_day(item), item.cost >= LIM_ITEM_COST_MIN))
        for inner in item.contents:
            _add(ch, inner, offer)
    else:
        offer.ok, offer.failure, offer.item = False, "refused", item


def safe_box_cost(ch: Creature) -> int:
    """Monete al giorno degli oggetti nella cassetta di sicurezza della banca: custoditi al sicuro ma si pagano sempre."""
    def cost(item: Object) -> int:
        return max(0, cost_per_day(item)) + sum(cost(inner) for inner in item.contents)

    return sum(cost(item) for item in getattr(ch, "safe_box", None) or [])


def evaluate(ch: Creature, receptionist: bool = True) -> RentOffer:
    """Quanto costerebbe custodire l'equipaggiamento di `ch`, o perche' non si puo'. Con un receptionist
    (`receptionist=True`) un immortale che non ha abbastanza monete non paga nulla; per gli altri e' "poor".

    shortcut: si potrebbero buttare gli oggetti rari in piu' e quelli che non si possono pagare: qui non si distrugge
    niente, la pensione semplicemente non parte."""
    offer = RentOffer()
    items = [*ch.inventory, *ch.equipped.values()]
    for item in items:
        _add(ch, item, offer)
    if not offer.ok:
        return offer
    offer.limited = sum(count_limited(i) for i in items)
    offer.cost += safe_box_cost(ch)
    if offer.carried == 0:
        offer.ok, offer.failure = False, "nothing"
    elif offer.limited > max_limited(max_level(ch)):
        offer.ok, offer.failure, offer.cap = False, "limited", max_limited(max_level(ch))
    elif offer.carried > MAX_OBJ_SAVE:
        offer.ok, offer.failure, offer.cap = False, "too_many", MAX_OBJ_SAVE
    elif not is_immortal(ch) and (cap := min((c.rent_max_items for c in classes_of(ch).values() if c.rent_max_items is not None), default=None)) is not None \
            and offer.carried > cap:  # `rent_max_items` della classe: i voti del monaco
        offer.ok, offer.failure, offer.cap = False, "monk", cap
    elif offer.cost > ch.gold:
        if receptionist and is_immortal(ch):  # "Well, since you're a God, I guess it's okay"
            offer.cost = 0
        else:
            offer.ok, offer.failure = False, "poor"
    return offer


def start(ch: Character, offer: RentOffer, now: datetime | None = None) -> None:
    """Segna che `ch` lascia il gioco in pensione (il conto parte da adesso)."""
    ch.rented_at, ch.rent_cost = now or datetime.now(UTC), offer.cost


def apply_on_login(ch: Character, now: datetime | None = None) -> list[tuple[str, dict]]:
    """Al rientro di chi era in pensione addebita `rent_cost` per i giorni trascorsi; con piu' di 12 ore fuori si
    e' in piena forma e con piu' di 24 senza effetti. Chi non ha abbastanza monete perde equipaggiamento e inventario.
    Ritorna i messaggi da mostrare (chiave del catalogo, parametri)."""
    if ch.rented_at is None:
        return []
    now = now or datetime.now(UTC)
    elapsed = max(0.0, (now - ch.rented_at).total_seconds())
    messages: list[tuple[str, dict]] = []
    if elapsed > RESTORE_AFTER:
        ch.hit_points_current, ch.mana_current, ch.move_current = ch.hit_points_max, ch.mana_max, ch.move_max
    if elapsed > CLEAR_AFFECTS_AFTER:
        _remove_all_affects(ch)
    bill = int(ch.rent_cost * elapsed / SECS_PER_DAY)
    messages.append(("commands.reception.bill", {"amount": bill}))
    short = max(0, bill - ch.gold)  # le monete non vanno mai sotto zero (`Character.__setattr__`): si conta a parte cio' che manca
    ch.gold = max(0, ch.gold - bill)
    if short and ch.bank_gold > 0:  # domiciliazione bancaria: il conto copre cio' che le monete in tasca non bastano a pagare
        taken = min(short, ch.bank_gold)
        ch.bank_gold -= taken
        short -= taken
        messages.append(("commands.reception.bank_paid", {"amount": taken}))
    if short:
        for pos in list(ch.equipped):
            unequip(ch, pos)
        ch.inventory.clear()
        messages.append(("commands.reception.sold", {}))
    ch.rented_at, ch.rent_cost = None, 0
    return messages


def _remove_all_affects(ch: Character) -> None:
    """Toglie gli effetti temporanei (anche il veleno) restituendo cio' che avevano cambiato; gli `APPLY_*` degli
    oggetti indossati restano."""

    for name in list(ch.affects):
        revert_affect(ch, name)
    for name in [n for n in ch.affect_mods if not n.startswith("eq:")]:
        revert_affect(ch, name)
    cure_poison(ch)
