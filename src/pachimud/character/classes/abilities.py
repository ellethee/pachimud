"""Capacita' delle classi (`abilities:` nel YAML della classe): i comandi controllano la capacita', non l'id della classe, cosi'
una classe nuova (anche di un pacchetto) si comporta come quelle di serie."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from pachimud.character.creature import Creature

ABILITIES = (
    "backstab", "bash", "kick", "rescue", "disarm", "doorbash", "feign", "bellow", "berserk", "springleap", "quivering", "heroic",
    "blessing", "layhands", "warcry", "carve", "memorize", "panic_flee",
    "martial_arts", "hide", "thievery", "tan", "first_aid", "ambidextrous", "shuns_magic", "scrolls", "prayer", "arcane", "psionic",
    "pick_lock", "spellbook", "spell_circle", "golem_body", "pure",
)
"""Le capacita' che il motore controlla (`validate` segnala le altre: `ability-unknown`). Le ultime (F12.1) erano id di classe nel codice."""


MEMORIZE_REFUSALS = ("fight", "steal", "meditate", "not_your_way")
"""Valori di `memorize_refusal`: le chiavi `commands.memorize.errors.*` che rimandano la classe al suo mestiere."""
OUTDOOR_SKILLS = ("sneak", "hide")
"""Le abilita' che una classe puo' limitare all'aperto (`outdoors_only`)."""


def classes_of(ch: Creature) -> dict[str, Any]:
    """Le definizioni delle classi di `ch`, per id (vuoto per un mob senza classe)."""
    return getattr(ch, "class_defs", None) or {}


def defined_classes(ch: Creature) -> dict[str, Any]:
    """Tutte le classi caricate dal server di `ch`; senza server, le sue."""
    return getattr(getattr(getattr(ch, "srv", None), "class_manager", None), "classes", None) or classes_of(ch)


def levels_with(levels: dict[str, int], classes: dict[str, Any], ability: str) -> dict[str, int]:
    """Di `levels` (`{id classe: livello}` di una skill) solo le voci delle `classes` con la capacita' `ability`."""
    return {cid: lv for cid, lv in levels.items() if cid in classes and ability in classes[cid].abilities}


def has_ability(ch: Creature, ability: str) -> bool:
    """Almeno una delle classi di `ch` ha la capacita' `ability`."""
    return any(ability in cls.abilities for cls in classes_of(ch).values())


def ability_level(ch: Creature, ability: str) -> int:
    """Il livello piu' alto di `ch` fra le sue classi che hanno la capacita' `ability` (0 se nessuna): "il livello da monaco"."""
    return max((ch.levels.get(cid, 0) for cid, cls in classes_of(ch).items() if ability in cls.abilities), default=0)


def only_ability(ch: Creature, ability: str) -> bool:
    """Tutte le classi di `ch` hanno la capacita' `ability` (vero anche senza classi, su un mob)."""
    return all(ability in cls.abilities for cls in classes_of(ch).values())


def cast_rank(cls: Any) -> int | None:
    """Posizione di una classe per il livello di lancio (`cast_order`, altrimenti `magic_order`)."""
    return cls.cast_order if cls.cast_order is not None else cls.magic_order


def best_magic_class(ch: Creature) -> str | None:
    """Fra le classi che `ch` ha, quella col `cast_order` piu' basso (`None` se nessuna lo dichiara)."""
    ranked = [(rank, cid) for cid, cls in getattr(ch, "class_defs", {}).items() if ch.levels.get(cid, 0) > 0 and (rank := cast_rank(cls)) is not None]
    return min(ranked, key=lambda r: r[0])[1] if ranked else None
