"""Magie che creano o toccano oggetti: create food/water, light, continual light, goodberry, enchant weapon,
identify, locate object. Registrati con `@spell_handler` / `@object_handler` (vedi `skill/handlers.py`)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from pachimud import objectives
from pachimud.character.saving import is_immortal
from pachimud.config.balance import balance
from pachimud.object.object import Object, make_goodberry, make_light_ball, make_mushroom
from pachimud.skill.handlers import object_handler, spell_handler
from pachimud.weather import get_weather
from pachimud.weather.state import SKY_RAINING
from pachimud.zone.room.room import is_outside
from pachimud.fight.combat import everyone
from pachimud.zone.room.room import can_see

if TYPE_CHECKING:
    from pachimud.character.creature import Creature
    from pachimud.skill.schema.loader_skill import LoaderSkill

LIQUID_SLIME = "slime"


def _appears(skill: LoaderSkill, ch: Creature, obj: Object) -> None:
    """`act("$p suddenly appears")` per chi lancia e per la stanza."""
    ch.qrm(to_me=f"skill:{skill.skill_id}.you", to_room=f"skill:{skill.skill_id}.room", params={"object": obj.short_description})


@spell_handler("create_food")
def create_food(skill: LoaderSkill, caster: Creature, target: Creature, level: int) -> None:
    """Un fungo magico (`5 + level` ore di sazieta') a terra."""
    obj = make_mushroom(level)
    caster.room.objects_present.append(obj)
    _appears(skill, caster, obj)


@spell_handler("goodberry")
def goodberry(skill: LoaderSkill, caster: Creature, target: Creature, level: int) -> None:
    """Solo all'aperto; un mirtillo a terra che, mangiato, cura (`cure serious wounds`)."""

    if not is_outside(caster.room) and not is_immortal(caster):
        caster.message(caster.t(f"skill:{skill.skill_id}.outdoors"))
        return
    obj = make_goodberry()
    caster.room.objects_present.append(obj)
    _appears(skill, caster, obj)


@spell_handler("light")
def light(skill: LoaderSkill, caster: Creature, target: Creature, level: int) -> None:
    """Una palla di luce di `base_hours + level` ore tra le mani."""
    obj = make_light_ball(skill.param("base_hours") + level)
    caster.inventory.append(obj)
    _appears(skill, caster, obj)


@spell_handler("continual_light")
def continual_light(skill: LoaderSkill, caster: Creature, target: Creature, level: int) -> None:
    """Una palla di luce che non si spegne."""
    obj = make_light_ball(-1)
    caster.inventory.append(obj)
    _appears(skill, caster, obj)


@object_handler("create_water")
def create_water(skill: LoaderSkill, caster: Creature, obj: Object, level: int) -> None:
    """Riempie d'acqua un recipiente (il doppio se piove); se contiene un altro liquido lo rovina."""
    if obj.proto.object_type != "DRINKCON":
        return
    if obj.liquid != "water" and obj.units != 0:
        obj.state["liquid"] = LIQUID_SLIME
        return
    weather = get_weather()
    water = 2 * level * (2 if weather is not None and weather.sky >= SKY_RAINING else 1)
    water = min(obj.proto.capacity - obj.units, water)
    if water > 0:
        obj.state["liquid"] = "water"
        obj.state["units"] = obj.units + water
        obj.overrides["weight"] = obj.weight + water
        caster.message(caster.t(f"skill:{skill.skill_id}.done", object=obj.short_description))


@object_handler("enchant_weapon")
def enchant_weapon(skill: LoaderSkill, caster: Creature, obj: Object, level: int) -> None:
    """A un'arma non magica con due `affects` liberi da' `HITROLL` e `DAMROLL` (che crescono col
    livello) e la lega all'allineamento di chi la incanta."""
    flags = {f.upper() for f in obj.extra_flags}
    if obj.proto.object_type != "WEAPON" or "MAGIC" in flags:
        return
    affects = dict(obj.affects)
    if balance.objects.max_affects - len(affects) < 2 or any(k.removeprefix("APPLY_") in ("HITNDAM", "HITROLL", "DAMROLL") for k in affects):
        return
    hit = 1 + (level > 20) + (level > 40) + (level > balance.levels.max_mortal) + (level == balance.levels.max_immortal)
    dam = 1 + (level > 15) + (level > 30) + (level > balance.levels.max_mortal) + (level == balance.levels.max_immortal)
    obj.overrides["affects"] = {**affects, "HITROLL": hit, "DAMROLL": dam}
    added = ["MAGIC"]
    if caster.alignment >= balance.alignment.good:
        added += ["ANTI_EVIL", "ANTI_NEUTRAL"]
        color = "blue"
    elif caster.alignment <= balance.alignment.evil:
        added += ["ANTI_GOOD", "ANTI_NEUTRAL"]
        color = "red"
    else:
        added += ["ANTI_GOOD", "ANTI_EVIL"]
        color = "yellow"
    obj.state["extra_flags"] = [*obj.state.get("extra_flags", []), *(f for f in added if f not in flags)]
    caster.message(caster.t(f"skill:{skill.skill_id}.glow_{color}", object=obj.short_description))


@object_handler("identify")
def identify(skill: LoaderSkill, caster: Creature, obj: Object, level: int) -> None:
    """Tipo, flag, peso e valore dell'oggetto, i suoi valori per tipo e come puo' influenzare chi lo usa."""
    t = lambda key, **p: caster.t(f"skill:{skill.skill_id}.{key}", **p)  # noqa: E731
    proto: Any = obj.proto
    if obj.has_extra("NO_IDENTIFY"):  # `NON IDENTIFICABILE`
        caster.message(t("unidentifiable"))
        return
    if proto.rarity != "common" and not obj.state.get("identified"):  # COLLEZIONISTA DI RARITA': il primo a identificarlo
        obj.state["identified"] = True
        objectives.once(caster, "rarities_identified", str(proto.vnum))
    lines = [t("informed"), t("object", name=obj.keywords.split()[0] if obj.keywords else obj.short_description,
                              type=proto.object_type.lower())]
    flags = ", ".join(f.lower() for f in obj.extra_flags)
    lines.append(t("flags", flags=flags or t("none")))
    lines.append(t("weight", weight=obj.weight, cost=obj.cost, rent=getattr(proto, "rent", 0)))
    kind = proto.object_type
    if kind in ("SCROLL", "POTION"):
        lines.append(t("scroll", level=proto.level))
        lines += [f"{s}" for s in proto.spells]
    elif kind in ("WAND", "STAFF"):
        lines.append(t("wand", max=proto.max_charges, charges=obj.state.get("charges", proto.charges)))
        lines.append(t("wand_spell", level=proto.level))
        if proto.spell:
            lines.append(f"{proto.spell}")
    elif kind == "WEAPON":
        lines.append(t("weapon", dice=f"{obj.weapon_dice[0]}D{obj.weapon_dice[1]}"))
    elif kind == "ARMOR":
        lines.append(t("armor", ac=obj.armor_class))
    shown = {k: v for k, v in obj.affects.items() if v}
    if shown:
        lines.append(t("affects"))
        lines += [t("affect", name=k.removeprefix("APPLY_").lower(), value=v) for k, v in shown.items()]
    caster.message("\n".join(lines))


@object_handler("locate_object")
def locate_object(skill: LoaderSkill, caster: Creature, word: str, level: int) -> None:
    """Dove sono gli oggetti con quella parola chiave (al massimo `level / 4`, almeno 2, tra quelli a terra)."""

    t = lambda key, **p: caster.t(f"skill:{skill.skill_id}.{key}", **p)  # noqa: E731
    if not word:
        caster.message(t("which"))
        return
    left, found = max(2, level >> 2), []
    srv = caster.srv

    def matches(o: Object) -> bool:
        return any(k.startswith(word.lower()) for k in o.keywords.lower().split())

    def walk(items: list[Object], holder: Object | None = None) -> Any:
        for o in items:
            yield o, holder
            yield from walk(o.contents, o)

    for owner in everyone(srv):
        if not can_see(caster, owner):
            continue
        for o, holder in walk(list(owner.inventory)):
            if matches(o):
                found.append(t("in_obj", object=o.short_description, container=holder.short_description) if holder
                             else t("carried", object=o.short_description, who=owner.name))
        for o, holder in walk(list(owner.equipped.values())):
            if matches(o):
                found.append(t("in_obj", object=o.short_description, container=holder.short_description) if holder
                             else t("equipped", object=o.short_description, who=owner.name))
    for room in srv.rooms.values():
        for o, holder in walk(list(room.objects_present)):
            if not matches(o):
                continue
            if holder:
                found.append(t("in_obj", object=o.short_description, container=holder.short_description))
            elif left > 0:
                found.append(t("in_room", object=o.short_description, room=room.name))
                left -= 1
    caster.message("\n".join(found) if found else t("none"))
    if found and left == 0:
        caster.message(t("confused"))


@object_handler("dispel_magic_object")
def dispel_magic_object(skill: LoaderSkill, caster: Creature, obj: Object, level: int) -> None:
    """`dispel magic` su un oggetto magico o benedetto: perde `INVISIBLE` e `BLESS`; dal livello `strip_level` anche `MAGIC` e tutti
    i suoi `affects`; da quello degli immortali anche `GLOW`, `HUM` e gli `ANTI_*` di allineamento. Altrimenti non ha nulla di magico."""
    flags = {f.upper() for f in obj.extra_flags}
    if not flags & {"MAGIC", "BLESS"}:
        caster.message(caster.t(f"skill:{skill.skill_id}.nothing", object=obj.short_description))
        return
    gone = {"INVISIBLE", "BLESS"}
    if level >= skill.param("strip_level"):
        gone.add("MAGIC")
        obj.overrides["affects"] = {}
    if level >= balance.levels.low_immortal:
        gone |= {"GLOW", "HUM", "ANTI_GOOD", "ANTI_EVIL", "ANTI_NEUTRAL"}
    gone &= flags
    obj.state["extra_flags"] = [f for f in obj.state.get("extra_flags", []) if f.upper() not in gone]
    obj.state["removed_flags"] = [*obj.state.get("removed_flags", []), *gone]
