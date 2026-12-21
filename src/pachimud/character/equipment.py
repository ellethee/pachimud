"""Indossare, impugnare, tenere e togliere: scelta dello slot, limiti di peso e di
mani, restrizioni di classe, sesso e allineamento. Le tabelle (parole di `wear`, catena, slot, ordine di `equipment`, fattori di CA,
`APPLY_*`, immunita') stanno in `definitions/tables/equipment.yaml`, a strati (`config/tables.py`); qui resta la logica."""

from __future__ import annotations

from typing import TYPE_CHECKING, Annotated, Any

from pydantic import AfterValidator, BaseModel, Field

from pachimud.character.creature import has_skills
from pachimud.character.ability_tables import AbilityTables
from pachimud.character.classes.abilities import classes_of, has_ability
from pachimud.character.enums import Sex
from pachimud.character.saving import is_immortal, max_level
from pachimud.config.balance import balance
from pachimud.config import tables
from pachimud.content.flags import ALIASES as FLAG_ALIASES
from pachimud.object.enums import ObjectWearPosition as P
from pachimud.character.race.enums import ResistanceFlags
from pachimud.trigger import engine

if TYPE_CHECKING:
    from pachimud.character.creature import Creature
    from pachimud.object.object import Object


def _member(names: frozenset[str], what: str) -> AfterValidator:
    """Un validatore: il nome deve essere uno di `names`."""

    def check(value: str) -> str:
        if value not in names:
            raise ValueError(f"{what} '{value}' sconosciuta (note: {', '.join(sorted(names))})")
        return value

    return AfterValidator(check)


Position = Annotated[str, _member(frozenset(P.__members__), "posizione")]
"""Il nome di una `ObjectWearPosition`."""
Resistance = Annotated[str, _member(frozenset(ResistanceFlags.__members__), "resistenza")]
"""Il nome di un `ResistanceFlags`."""


class EquipmentFile(BaseModel):
    """`tables/equipment.yaml`: le tabelle di `wear`, `equipment` e degli `APPLY_*`."""

    keywords: dict[str, str] = Field(default_factory=dict)
    """Le parole di `wear <oggetto> <dove>` -> il flag di indossabilita' che chiedono (abbreviabili: vince la prima che combacia)."""
    chain: list[str] = Field(default_factory=list)
    """Ordine con cui `wear` sceglie lo slot: vince l'ultimo flag che l'oggetto ha."""
    slots: dict[str, list[Position]] = Field(default_factory=dict)
    """Flag -> le sue posizioni (la prima libera)."""
    show_order: list[Position] = Field(default_factory=list)
    """L'ordine di `equipment`."""
    armor_factor: dict[Position, int] = Field(default_factory=dict)
    """Quanto conta il valore di un'armatura in ogni posizione."""
    anti_classes: dict[str, str] = Field(default_factory=dict)
    """`ANTI_<nome>` che non e' l'id della classe -> id della classe."""
    anti_barbarian: list[str] = Field(default_factory=list)
    """Gli extra flag che un barbaro non usa."""
    stat_apply: dict[str, str] = Field(default_factory=dict)
    """`APPLY_*` -> l'attributo del personaggio (punteggio o massimo) che cambia."""
    skill_apply: dict[str, str] = Field(default_factory=dict)
    """`APPLY_*` -> l'abilita' di cui cambia la percentuale."""
    immunity: dict[int, Resistance] = Field(default_factory=dict)
    """Bit d'immunita' -> `ResistanceFlags`."""
    other_apply: list[str] = Field(default_factory=list)
    """Gli altri `APPLY_*` che il gioco legge dagli oggetti (CA, tiro per colpire, danno, tiri salvezza, eta', sesso, immunita'): `validate`
    segnala un `affects` che non e' qui, ne' in `stat_apply` o `skill_apply`."""


KEYWORDS: dict[str, str] = {}
"""Le parole di `wear <oggetto> <dove>` (`keywords[]`, anche abbreviate) e il flag di indossabilita' che chiedono. Questa e le
tabelle sotto si aggiornano sul posto a ogni caricamento del catalogo."""
CHAIN: list[str] = []
"""Ordine con cui `wear` sceglie lo slot: vince l'ultimo flag che l'oggetto ha (vince l'ultimo della catena)."""
SLOTS: dict[str, tuple[P, ...]] = {}
SHOW_ORDER: list[P] = []
"""L'ordine delle posizioni in `equipment`."""
ARMOR_FACTOR: dict[P, int] = {}
"""Quanto conta il valore di un'armatura in ogni posizione."""
_ALIASES = FLAG_ALIASES["object_wear"]
"""Gli alias dei flag di indossabilita' (`WAISTE`, `EARS`...): quelli del catalogo dei flag."""
_ANTI_ALIASES: dict[str, str] = {}
"""`ANTI_FIGHTER`: il nome canonico; per il resto `ANTI_<ID CLASSE>`."""
STAT_APPLY: dict[str, str] = {}
"""Gli `APPLY_*` degli oggetti che cambiano un punteggio o un massimo; gli altri (CA, tiro per colpire,
danno, tiri salvezza) si leggono dagli oggetti indossati quando servono (`equip_bonus`)."""
SKILL_APPLY: dict[str, str] = {}
"""Bonus degli oggetti -> l'abilita' di cui cambiano la percentuale."""
OTHER_APPLY: set[str] = set()
"""Gli altri `APPLY_*` che il gioco legge (`other_apply` di `tables/equipment.yaml`)."""
_IMMUNITY: dict[int, str] = {}
"""Bit d'immunita' -> `ResistanceFlags` (gli altri bit non hanno un equivalente)."""
_ANTI_BARBARIAN: set[str] = set()


def _refill(target: dict[Any, Any] | set[Any], value: Any) -> None:
    """Svuota `target` e lo riempie con `value` (sul posto: chi l'ha importato vede i valori nuovi)."""
    target.clear()
    target.update(value)


def _install(table: EquipmentFile) -> None:
    """Copia le tabelle lette nelle strutture del modulo."""
    _refill(KEYWORDS, table.keywords)
    _refill(SLOTS, {flag: tuple(P[p] for p in positions) for flag, positions in table.slots.items()})
    _refill(ARMOR_FACTOR, {P[p]: factor for p, factor in table.armor_factor.items()})
    _refill(_ANTI_ALIASES, table.anti_classes)
    _refill(STAT_APPLY, table.stat_apply)
    _refill(SKILL_APPLY, table.skill_apply)
    _refill(_IMMUNITY, table.immunity)
    _refill(OTHER_APPLY, table.other_apply)
    _refill(_ANTI_BARBARIAN, table.anti_barbarian)
    CHAIN[:] = table.chain
    SHOW_ORDER[:] = [P[p] for p in table.show_order]


tables.register("equipment", EquipmentFile, _install)


def flags(item: Object, extra: bool = False) -> set[str]:
    """I flag (`wear_flags` o `extra_flags`) dell'oggetto, in maiuscolo con `_` e senza gli alias (`WAISTE`, `EARS`...)."""
    raw = item.extra_flags if extra else item.proto.wear_flags
    return {_ALIASES.get(f, f) for f in (x.upper().replace("-", "_") for x in raw)}


def choose_flag(item: Object, allow_wield: bool) -> str | None:
    """Il flag con cui `wear` sceglie lo slot: l'ultimo della catena che l'oggetto ha (`BACK` solo per i contenitori)."""
    have, chosen = flags(item), None
    for flag in CHAIN:
        if flag == "WIELD" and not allow_wield:
            continue
        if flag == "BACK" and item.proto.object_type != "CONTAINER":
            continue
        if flag in have:
            chosen = flag
    return chosen


def _wield_limit(ch: Creature) -> int:
    tables = getattr(ch.srv, "ability_tables", None) or AbilityTables()
    return tables.wield(ch.strength or 12)


def restriction(ch: Creature, item: Object) -> str | None:
    """Perche' `ch` non puo' usare `item` (chiave di errore), o `None`: classi vietate (`ITEM_ANTI_*`, `ONLY_CLASS`), sesso
    (`ANTI_MEN`/`ANTI_WOMEN`). Gli immortali non hanno limiti."""
    if is_immortal(ch):
        return None
    extra = flags(item, extra=True)
    owned = set(ch.levels)
    anti = {_ANTI_ALIASES.get(f[5:], f[5:].lower()) for f in extra if f.startswith("ANTI_")}  # anche le classi dei pacchetti
    if "ONLY_CLASS" in extra:  # solo le classi nominate (e le loro `variant`: lo stregone del mago): chi ne ha una fuori elenco non puo'
        known = getattr(getattr(ch, "srv", None), "class_manager", None)
        known = getattr(known, "classes", None) or classes_of(ch)
        anti |= {c.variant for cid in list(anti) if (c := known.get(cid)) is not None and c.variant}
        if not owned <= anti:
            return "not_suited"
    elif anti and owned and owned <= anti:
        return "restricted"
    if barbarian_refuses(ch, item):
        return "barbarian"
    if clan_refuses(ch, item) or owner_refuses(ch, item):
        return "not_suited"
    level = max_level(ch)
    if (low := getattr(item.proto, "min_level", None)) is not None and level < low:
        return "level_low"
    if (high := getattr(item.proto, "max_level", None)) is not None and level > high:
        return "level_high"
    if "ANTI_MEN" in extra and ch.sex != Sex.FEMALE:
        return "only_females"
    if "ANTI_WOMEN" in extra and ch.sex != Sex.MALE:
        return "only_males"
    return None


def aligned(ch: Creature, item: Object) -> bool:
    """L'oggetto non e' contro l'allineamento di `ch` (gli immortali passano sempre)."""
    extra = flags(item, extra=True)
    clash = ("ANTI_GOOD" in extra and ch.alignment >= balance.alignment.good) or ("ANTI_EVIL" in extra and ch.alignment <= balance.alignment.evil) or (
        "ANTI_NEUTRAL" in extra and balance.alignment.evil < ch.alignment < balance.alignment.good)
    return is_immortal(ch) or not clash


def equip_bonus(ch: Creature, *keys: str) -> int:
    """Somma degli `affects` `APPLY_*` degli oggetti indossati per le chiavi date (con o senza il prefisso `APPLY_`)."""
    return sum(o.affects.get(k, 0) + o.affects.get(f"APPLY_{k}", 0) for o in ch.equipped.values() for k in keys)


def _resistance_mask(bits: int) -> int:
    """I bit d'immunita' come maschera di `ResistanceFlags`."""

    return sum(int(ResistanceFlags[name]) for bit, name in _IMMUNITY.items() if bits & bit)


def mods_mask(ch: Creature, key: str) -> int:
    """Unione dei bit `key` (`immune`, `susc`, `m_immune`) degli oggetti indossati (`affect_mods["eq:<slot>"]`) e delle magie
    attive (es. `stone skin`, `protection from fire`)."""
    mask = 0
    for mods in ch.affect_mods.values():
        mask |= mods.get(key, 0)
    return mask


def age_bonus(ch: Creature) -> int:
    """Anni in piu' (o in meno) dati dagli oggetti indossati."""
    return sum(m.get("age", 0) for n, m in ch.affect_mods.items() if n.startswith("eq:"))


def _race_cap(ch: Creature, attr: str) -> int | None:
    """Massimo della razza per il punteggio `attr`, se la razza lo dice."""
    race = ch.race_def
    cap = getattr(race.max_stats, attr, 0) if race and attr in STAT_NAMES else 0
    return cap or None


STAT_NAMES = ("strength", "dexterity", "constitution", "intelligence", "wisdom", "charisma")
"""I punteggi che la razza limita (`max_stats`): sono campi del codice, non dati."""


def anti_barbarian(item: Object) -> bool:
    """Un oggetto con alone, brusio, magico, benedetto o maledetto non lo usa un barbaro."""
    return bool(flags(item, extra=True) & _ANTI_BARBARIAN)


def barbarian_refuses(ch: Creature, item: Object) -> bool:
    """Una classe di `ch` ha la capacita' `shuns_magic` (il barbaro), non e' immortale e `item` e'
    contro i barbari."""
    return has_ability(ch, "shuns_magic") and anti_barbarian(item) and not is_immortal(ch)


def clan_refuses(ch: Creature, item: Object) -> bool:
    """`item` e' `CLAN_ONLY` di un clan (`clan_id` del prototipo) e `ch` non ne e' membro; gli immortali passano sempre."""
    clan = getattr(item.proto, "clan_id", None)
    return bool(clan) and item.has_extra("CLAN_ONLY") and getattr(ch, "clan_id", None) != clan and not is_immortal(ch)


def owner_refuses(ch: Creature, item: Object) -> bool:
    """`item` e' personale o runato di un altro personaggio: solo il proprietario lo usa; gli immortali passano."""
    return bool(item.owner) and item.owner != ch.name.lower() and not is_immortal(ch)


def apply_item(ch: Creature, pos: P, item: Object) -> None:
    """Applica all'equipaggiamento: punteggi, massimi, altezza, peso, sesso, eta', abilita', immunita' e
    suscettibilita' cambiano di quanto dicono gli `affects` dell'oggetto (mai sotto zero; i punteggi non oltre il massimo
    della razza). Cio' che e' stato applicato si ricorda in `affect_mods["eq:<slot>"]` (si salva con il personaggio), cosi'
    `unapply_item` lo toglie esattamente, anche dopo un riavvio."""
    mods: dict[str, int] = {}
    for raw, value in item.affects.items():
        key = raw.removeprefix("APPLY_")
        if (attr := STAT_APPLY.get(key)) is not None and hasattr(ch, attr):
            value = max(value, -getattr(ch, attr))
            if value > 0 and (cap := _race_cap(ch, attr)) is not None:
                value = max(0, min(value, cap - getattr(ch, attr)))
            setattr(ch, attr, getattr(ch, attr) + value)
            mods[attr] = mods.get(attr, 0) + value
        elif (skill := SKILL_APPLY.get(key)) is not None and has_skills(ch):
            ch.skill_percentages[skill] = ch.skill_percentages.get(skill, 0) + value
            mods[f"skill:{skill}"] = mods.get(f"skill:{skill}", 0) + value
        elif key == "AGE":
            mods["age"] = mods.get("age", 0) + value
        elif key == "SEX" and int(ch.sex) in (1, 2):
            ch.sex = type(ch.sex)(3 - int(ch.sex))  # `(!(sex-1))+1`: maschio e femmina si scambiano
            mods["sex"] = mods.get("sex", 0) + 1
        elif key in ("IMMUNE", "SUSC", "M_IMMUNE"):
            name = key.lower()  # immunita' "meta" (veleno); conta solo per veleno e risucchio
            mods[name] = mods.get(name, 0) | _resistance_mask(value)
    if mods:
        ch.affect_mods[f"eq:{pos.name}"] = mods


def unapply_item(ch: Creature, pos: P) -> None:
    """Ridona quanto cambiato da `apply_item`; i punti ferita, mana e movimento correnti non superano i nuovi massimi."""
    for key, value in ch.affect_mods.pop(f"eq:{pos.name}", {}).items():
        if key.startswith("skill:") and has_skills(ch):
            skills = ch.skill_percentages
            if (left := skills.get(key[6:], 0) - value) != 0:
                skills[key[6:]] = left
            else:
                skills.pop(key[6:], None)
        elif key == "sex":
            for _ in range(value):
                ch.sex = type(ch.sex)(3 - int(ch.sex))
        elif key not in ("age", "immune", "susc", "m_immune"):
            setattr(ch, key, getattr(ch, key) - value)
    ch.hit_points_current = min(ch.hit_points_current, ch.hit_points_max)
    ch.mana_current = min(ch.mana_current, ch.mana_max)
    ch.move_current = min(ch.move_current, ch.move_max)


def unequip(ch: Creature, pos: P) -> Object | None:
    """Toglie l'oggetto da `pos` (se c'e') con i suoi `APPLY_*` e lo ritorna, senza metterlo da nessuna parte."""
    item = ch.equipped.pop(pos, None)
    if item is not None:
        unapply_item(ch, pos)
    return item


def give_min_str_to_wield(ch: Creature, item: Object) -> None:
    """Un mob che equipaggia un'arma troppo pesante guadagna la Forza che serve (per sempre)."""
    while item.weight > _wield_limit(ch) and ch.strength < 25:
        ch.strength += 1


def _free(ch: Creature, slots: tuple[P, ...]) -> P | None:
    return next((s for s in slots if s not in ch.equipped), None)


Placement = tuple[P | None, str | None]
"""L'esito di una scelta di slot: (slot, `None`) oppure (`None`, chiave dell'errore)."""


def _place_light(ch: Creature, item: Object, flag: str, limit: int) -> Placement:
    """Una luce nello slot `LIGHT`."""
    equipped = ch.equipped
    if P.LIGHT in equipped:
        return None, "already_light"
    if P.WIELD in equipped and equipped[P.WIELD].weight > limit:
        return None, "two_handed_light"
    if P.WIELD in equipped and P.HOLD in equipped:
        return None, "two_hands"
    return P.LIGHT, None


def _place_wield(ch: Creature, item: Object, flag: str, limit: int) -> Placement:
    """Un'arma da impugnare: mani libere e forza (un'arma a due mani non va con scudo, oggetto in mano o luce)."""
    equipped, weight = ch.equipped, item.weight
    if P.WIELD in equipped:
        return None, "already_wield"
    if P.LIGHT in equipped and P.HOLD in equipped:
        return None, "hands_busy"
    if weight > limit:
        if weight >= 3 * limit // 2:
            return None, "too_weak"
        if P.SHIELD in equipped or P.HOLD in equipped or P.LIGHT in equipped:
            return None, "too_heavy_one_hand"
    return P.WIELD, None


def _place_hold(ch: Creature, item: Object, flag: str, limit: int) -> Placement:
    """Un oggetto da tenere in mano."""
    equipped, weight = ch.equipped, item.weight
    if P.HOLD in equipped:
        return None, "already_hold"
    if P.WIELD in equipped and equipped[P.WIELD].weight > limit:
        return None, "two_handed_busy"
    if P.LIGHT in equipped and P.WIELD in equipped:
        return None, "hands_full"
    if "WIELD" in flags(item):
        if P.SHIELD in equipped:
            return None, "shield_weapon"
        if weight > limit // 2:
            return None, "too_heavy_hold"
    elif P.WIELD in equipped and weight > limit:
        return None, "too_heavy_hold"
    return P.HOLD, None


def _place_shield(ch: Creature, item: Object, flag: str, limit: int) -> Placement:
    """Uno scudo."""
    equipped = ch.equipped
    if P.SHIELD in equipped:
        return None, "already_shield"
    if P.WIELD in equipped and equipped[P.WIELD].weight > limit:
        return None, "two_handed_shield"
    if P.HOLD in equipped and "WIELD" in flags(equipped[P.HOLD]):
        return None, "shield_weapon"
    return P.SHIELD, None


def _place_slot(ch: Creature, item: Object, flag: str, limit: int) -> Placement:
    """Un indumento: il primo slot libero del flag."""
    free = _free(ch, SLOTS[flag])
    return (free, None) if free is not None else (None, f"already_{flag.lower()}")


_PLACERS = {"WIELD": _place_wield, "HOLD": _place_hold, "SHIELD": _place_shield}
"""Le scelte di slot con regole sulle mani; tutti gli altri flag usano `_place_slot` (`LIGHT` e' a parte)."""


def _place(ch: Creature, item: Object, flag: str) -> Placement:
    """Dove va `item` per il `flag`, o la chiave dell'errore."""
    limit = _wield_limit(ch)
    if flag == "LIGHT":
        return _place_light(ch, item, flag, limit)
    if flag not in flags(item):
        return None, "cannot_hold" if flag == "HOLD" else "cannot"
    return _PLACERS.get(flag, _place_slot)(ch, item, flag, limit)


def wear(ch: Creature, item: Object, flag: str, silent_all: bool = False) -> bool:
    """Mette `item` (in inventario) nello slot del `flag`, con tutti i controlli; avvisa `ch` e la stanza.
    Ritorna se e' stato indossato. `silent_all`: dentro `wear all` un oggetto che non va non fa rumore."""
    def refuse(key: str) -> bool:
        if not silent_all:
            ch.message(ch.t(f"commands.actions.wear.errors.{key}", object=item.short_description))
        return False

    if (why := restriction(ch, item)) is not None:
        if why == "barbarian":  # lo getta via schifato
            ch.inventory.remove(item)
            ch.room.objects_present.append(item)
            ch.qrm(to_me="commands.actions.wear.errors.barbarian", to_room="commands.actions.wear.room.barbarian",
                   params={"object": item.short_description})
            return False
        return refuse(why)
    pos, error = _place(ch, item, flag)
    if pos is None:
        return refuse(error or "cannot")
    if not aligned(ch, item):
        ch.inventory.remove(item)
        ch.room.objects_present.append(item)
        ch.message(ch.t("commands.actions.wear.errors.zapped", object=item.short_description))
        return False

    if engine.fire_block(item, "wield" if flag == "WIELD" else "wear", ch, item=item, room=ch.room, holder=ch):  # `block` lo ferma
        return False
    ch.inventory.remove(item)
    ch.equipped[pos] = item
    apply_item(ch, pos, item)
    is_light = item.proto.object_type == "LIGHT"
    key = "light" if pos == P.LIGHT or (flag == "HOLD" and is_light) else flag.lower()
    ch.qrm(to_me=f"commands.actions.wear.player.{key}", to_room=f"commands.actions.wear.room.{key}",
           params={"object": item.short_description})
    return True


def remove(ch: Creature, pos: P, quiet_room: bool = False, fire_event: bool = True) -> bool:
    """Toglie l'oggetto da `pos` e lo mette in inventario (non oltre il numero massimo).
    con `fire_event` falso non fa scattare il trigger `remove` dell'oggetto."""
    item = ch.equipped.get(pos)
    if item is None:
        return False
    if not ch.can_carry_number(item):
        ch.message(ch.t("commands.actions.remove.errors.full"))
        return False

    if fire_event and ch.room is not None and engine.fire_block(item, "remove", ch, item=item, room=ch.room, holder=ch):  # trigger `remove`: `block` lo ferma
        return False
    unequip(ch, pos)
    ch.inventory.append(item)
    ch.message(ch.t("commands.actions.remove.player.done", object=item.short_description))
    if not quiet_room:
        ch.room.echo("commands.actions.remove.room.done", exclude=[ch], actor=ch, player=ch.name, object=item.short_description)
    return True
