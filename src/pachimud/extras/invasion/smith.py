"""Il mastro fabbro (mob con `spec: fabbro`): ripara armature e armi consumate (`repair`) e da' l'Occhio del Fabbro (`eye`).

Un'armatura consumata ha la CA piu' bassa (`overrides["armor_class"]`): la riparazione la riporta al massimo (`max_armor_class`, o la CA del
prototipo) meno `decay_percent` per ogni riparazione gia' fatta (`state["repairs"]`). Un'arma consumata ha perso facce al dado
(`state["wear"]`): la riparazione le rida'. Il prezzo e' `invasions.repair_cost_percent` % del valore dell'oggetto, in proporzione a quanto e'
consumato, meno lo sconto del Carisma. L'Occhio del Fabbro e' un effetto (`SMITH_EYE`) per cui si riconoscono a vista gli oggetti riforgiati."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from pachimud.config.schema.pachimud import InvasionsConfig
from pachimud.skill.followers import tables

if TYPE_CHECKING:
    from pachimud.character.creature import Creature
    from pachimud.object.object import Object

EYE = "SMITH_EYE"
"""Nome dell'effetto dell'Occhio del Fabbro."""


def _config(ch: Creature) -> InvasionsConfig:
    """La sezione `invasions:` del server di `ch`."""
    return getattr(getattr(ch.srv, "cfg", None), "invasions", None) or InvasionsConfig()


def _price(ch: Creature, base: int) -> int:
    """`base` meno lo sconto (o piu' il sovrapprezzo) del Carisma, almeno 1 moneta."""
    return max(1, base - int(tables(ch).shop_reaction(ch.charisma) * base / 100))


def quote(ch: Creature, obj: Object) -> tuple[str, int, int]:
    """Cosa si riparerebbe di `obj`: `(chiave dell'esito, punti recuperati, prezzo)`; l'esito e' `ok`, `not_repairable` o `nothing`."""
    kind, cfg = obj.proto.object_type, _config(ch)
    if kind == "ARMOR":
        base = getattr(obj.proto, "max_armor_class", None) or obj.proto.armor_class  # type: ignore[union-attr]
        decay = obj.proto.decay_percent  # type: ignore[union-attr]
        target = max(1, base * (100 - decay * (obj.state.get("repairs", 0) + 1)) // 100) if decay else base
        points = target + (cfg.reforge_armor_bonus if obj.is_reforged else 0) - obj.armor_class  # il bonus della riforgiatura si ripara anche lui
    elif kind == "WEAPON":
        base, points = max(1, obj.proto.die_size), obj.state.get("wear", 0)  # type: ignore[union-attr]
    else:
        return "not_repairable", 0, 0
    if points <= 0:
        return "nothing", 0, 0
    return "ok", points, _price(ch, obj.proto.cost * min(points, base) * cfg.repair_cost_percent // (100 * base))


def repair(ch: Creature, obj: Object) -> tuple[str, int]:
    """Ripara `obj` pagando il fabbro; ritorna `(esito, prezzo)` (esiti di `quote`, piu' `no_money`)."""
    outcome, points, price = quote(ch, obj)
    if outcome != "ok":
        return outcome, 0
    if ch.gold < price:
        return "no_money", price
    ch.gold -= price
    if obj.proto.object_type == "ARMOR":
        obj.overrides["armor_class"] = obj.armor_class + points
        if obj.proto.decay_percent:  # type: ignore[union-attr]
            obj.state["repairs"] = obj.state.get("repairs", 0) + 1
    else:
        obj.state.pop("wear", None)
    return "ok", price


REFORGE_MIN_LEVEL = 11
"""Livello (`min_level`) minimo dell'oggetto per essere riforgiato (e per far contare l'obiettivo a chi lo raccoglie)."""


def reforge(ch: Creature, obj: Object) -> tuple[str, int]:
    """Riforgia `obj` pagando il fabbro; ritorna `(esito, prezzo)`: `ok`, `no_money`, `not_reforgeable` (solo armature e armi), `too_low` (livello),
    `already`. Il bonus (`reforge_armor_bonus` CA, `reforge_weapon_bonus` facce) e' un override dell'istanza e `state["reforged"]` lo segna."""
    cfg, kind = _config(ch), obj.proto.object_type
    if kind not in ("ARMOR", "WEAPON"):
        return "not_reforgeable", 0
    if obj.is_reforged:
        return "already", 0
    if (obj.proto.min_level or 0) < REFORGE_MIN_LEVEL:
        return "too_low", 0
    price = _price(ch, obj.proto.cost * cfg.reforge_cost_percent // 100)
    if ch.gold < price:
        return "no_money", price
    ch.gold -= price
    if kind == "ARMOR":
        obj.overrides["armor_class"] = obj.armor_class + cfg.reforge_armor_bonus
    else:
        obj.overrides["die_size"] = obj.overrides.get("die_size", obj.proto.die_size) + cfg.reforge_weapon_bonus  # type: ignore[union-attr]
    obj.state["reforged"] = True
    return "ok", price


def eye_price(ch: Creature) -> int:
    """Quanto costa l'Occhio del Fabbro a `ch`: tanto per livello, meno lo sconto del Carisma."""
    return _price(ch, ch.level * _config(ch).eye_cost_per_level)


def grant_eye(ch: Creature) -> tuple[str, int]:
    """Da' l'Occhio del Fabbro a `ch` pagando; ritorna `(esito, prezzo)`: `ok` o `no_money`."""
    from pachimud.api import apply_affect

    price = eye_price(ch)
    if ch.gold < price:
        return "no_money", price
    ch.gold -= price
    apply_affect(ch, EYE, _config(ch).eye_ticks, {})
    return "ok", price


def eye_sees(ch: Any, obj: Any) -> bool:
    """`ch` ha l'Occhio del Fabbro e `obj` e' riforgiato."""
    return bool(ch.is_affected(EYE) and obj.is_reforged)
