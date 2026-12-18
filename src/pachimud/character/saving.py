"""Tiro salvezza."""

from typing import TYPE_CHECKING

import random

from .character import Character
from .creature import Creature

if TYPE_CHECKING:
    from pachimud.character.classes.base_class import BaseClass

MAX_MORT = 50
"""Livello massimo dei mortali: oltre si e' immortali e si salva sempre."""
LOW_IMMORTAL = MAX_MORT + 1
"""Il livello piu' basso di un immortale."""
CREATOR = 52
SAINT = 53
DEMIGOD = 54
IMPLEMENTOR = 59
"""I gradi degli immortali: il livello da cui un comando o una regola vale (`where` dal `SAINT`, `purge` dal `DEMIGOD`...)."""
MAX_IMMORT = 60
"""Livello piu' alto del gioco (`MAX_IMMORT`, l'ultima riga delle tabelle d'esperienza)."""


def max_level(creature: Creature) -> int:
    """Il livello piu' alto tra le classi."""
    return max(creature.levels.values(), default=creature.level)


def is_immortal(creature: Creature) -> bool:
    """Un giocatore sopra `MAX_MORT`: non subisce danni e salva sempre."""
    return isinstance(creature, Character) and max_level(creature) > MAX_MORT


def no_hassle(creature: Creature) -> bool:
    """Un giocatore che l'ha attivato con `nohassle` non fa scattare le trappole."""
    return isinstance(creature, Character) and is_immortal(creature) and "nohassle" in creature.preferences  # declassato: non vale piu'


def is_immortal_mob(creature: Creature) -> bool:
    """Un mob (flag `IMMORTAL`) che e' un evento naturale e non si puo' uccidere."""
    return not isinstance(creature, Character) and "IMMORTAL" in (f.upper() for f in getattr(creature, "flags", ()))


def apply_saving_throw(creature: Creature, kind: str) -> int:
    """Somma degli `affects` `SAVING_<KIND>` degli oggetti indossati e degli effetti delle magie (negativo = migliore)."""
    key = f"SAVING_{kind.upper()}"
    spells = sum(m.get(f"saving_{kind.lower()}", 0) + m.get("saving_all", 0) for m in creature.affect_mods.values())  # es. `bless`: -1
    keys = (key, "SAVE_ALL")
    return spells + sum(o.affects.get(k, 0) + o.affects.get(f"APPLY_{k}", 0) for o in creature.equipped.values() for k in keys)


def _magic_order(cls: "BaseClass") -> int:
    """Priorita' della classe (`magic_order`); le classi senza `magic_order` vengono per ultime."""
    return 999 if cls.magic_order is None else cls.magic_order


def saves_spell(creature: Creature, kind: str) -> bool:
    """`True` se `creature` riesce a salvarsi dall'effetto `kind` (`para`, `rod`, `petri`, `breath` o `spell`): un d20 deve superare il suo
    tiro salvezza. I giocatori hanno la tabella della loro classe migliore; i mob solo il bonus degli oggetti, salvo
    `mob_saving_throws.enable` in `pachimud.yaml` (di default spento)."""
    save = apply_saving_throw(creature, kind)
    if isinstance(creature, Character):
        if is_immortal(creature):
            return True
        # conta la tabella della prima classe che si ha, nell'ordine `magic_order`
        for class_id in sorted(creature.class_defs, key=lambda c: _magic_order(creature.class_defs[c])):
            level = creature.levels.get(class_id, 0)
            table = creature.class_defs.get(class_id)
            if level and table and table.saving_throws.get(kind):
                row = table.saving_throws[kind]
                save += row[min(level, len(row) - 1)]
                break
    else:
        save += max(20 - creature.level, 2)  # ogni mob parte da `MAX(20 - livello, 2)` per ogni tiro salvezza
        if (class_id := creature.class_id) and _mob_table_enabled(creature, class_id):
            row = creature.srv.class_manager.classes[class_id].saving_throws.get(kind)
            if row:
                save += row[min(max(creature.level, 0), len(row) - 1)]
    return max(1, save) < random.randint(1, 20)


def _mob_table_enabled(creature: Creature, class_id: str) -> bool:
    """`mob_saving_throws.enable` di `pachimud.yaml`: i mob usano la tabella della loro classe."""
    srv = creature.srv
    if srv is None or class_id not in srv.class_manager.classes:
        return False
    enable = srv.cfg.mob_saving_throws.enable
    return enable if isinstance(enable, bool) else class_id in enable
