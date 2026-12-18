"""Fotografia delle regole di classe che F12.1 (parte B) sposta dagli id scritti nel codice (`"monk" in ch.levels`) ai dati della classe
(`definitions/classes/*.yaml`) o alle sue capacita' (`abilities`).

Per ogni regola toccata registra il risultato (valori, testi veri in inglese, stato) per ogni classe di serie da sola e per ogni combinazione
di classi che le razze di serie ammettono (`class_choices`), a piu' livelli, allineamenti, stanze e tiri. I tiri sono forzati come in
`skill_action_snapshot.py`: ogni `randint(a, b)` restituisce lo stesso valore limitato ad `[a, b]`. Si lancia come script
(`python -I tests/class_rule_snapshot.py`) e scrive su stdout un JSON: `tests/data/class_rules.json.gz` e' quello preso prima dello spostamento,
e `tests/test_class_rule_equivalence.py` confronta."""

import json
import logging
import sys
import time
from pathlib import Path
from types import SimpleNamespace as NS
from typing import Any, cast

sys.path.insert(0, str(Path(__file__).resolve().parent))
from skill_action_snapshot import NOW, ROLL, ROOM, Screen, server  # noqa: E402 (prima di pachimud: forza `randint`)

SINGLES = [("mage",), ("cleric",), ("warrior",), ("thief",), ("druid",), ("monk",), ("barbarian",), ("sorcerer",), ("paladin",), ("ranger",),
           ("psi",)]
MULTI = [("warrior", "thief"), ("mage", "thief"), ("warrior", "mage"), ("mage", "warrior", "thief"), ("cleric", "thief"), ("warrior", "psi"),
         ("thief", "psi"), ("warrior", "druid"), ("warrior", "cleric"), ("cleric", "warrior"), ("cleric", "ranger"), ("mage", "cleric"),
         ("mage", "cleric", "warrior"), ("warrior", "mage", "thief"), ("warrior", "mage", "cleric"), ("warrior", "cleric", "thief"),
         ("warrior", "cleric", "mage"), ("thief", "warrior"), ("thief", "cleric", "mage"), ("druid", "warrior"), ("cleric", "mage")]
"""Le combinazioni di `class_choices` delle razze di serie (nell'ordine in cui sono scritte)."""
COMBOS = SINGLES + MULTI


def snapshot() -> dict[str, Any]:
    """Il comportamento di adesso, regola per regola."""
    logging.disable(logging.CRITICAL)
    srv = server()
    time.monotonic = lambda: NOW
    from pachimud.character.character import Character
    from pachimud.command import discover_commands
    from pachimud.command.registry import COMMANDS
    from pachimud.mob.mob import Mob
    from pachimud.object.enums import ObjectWearPosition as P
    from pachimud.object.object import Object
    from pachimud.object.schema.loader_object import GenericProto, ScrollProto, WeaponProto
    from pachimud.zone.room.room import Room

    discover_commands()
    room = Room(vnum=ROOM, manager=srv.zone_manager)
    srv.zone_manager.rooms[ROOM] = room

    def reset(*flags: str) -> None:
        srv.pcs.clear()
        srv.mobs.clear()
        room.flags = list(flags)
        room.objects_present.clear()
        room.characters_present.clear()

    def pc(combo: tuple[str, ...], level: int = 20, name: str = "Alfa", **kw: Any) -> Character:
        """Un giocatore con le classi di `combo`: la prima a `level`, le altre tre livelli sotto l'una all'altra (cosi' "il livello nella
        classe X" e "il livello piu' alto" si distinguono)."""
        kw.setdefault("hit_points_current", 100)
        levels = {c: max(1, level - 3 * i) for i, c in enumerate(combo)}
        screen: Any = Screen(srv, "en")
        ch = Character(srv=srv, name=name, class_levels=levels, level=level, hit_points_max=100, mana_current=100, mana_max=100, strength=14,
                       dexterity=14, intelligence=14, wisdom=14, player=screen, race_id=kw.pop("race_id", "human"), **kw)
        ch.class_defs = {c: srv.class_manager.classes[c] for c in ch.class_levels}
        ch.room = room
        srv.pcs[len(srv.pcs) + 1] = NS(character=ch)
        return ch

    def mob(name: str = "Orco", **kw: Any) -> Mob:
        m = Mob(srv=srv, name=name, keywords=name.lower(), is_mob=True, hit_points_current=60, hit_points_max=60, level=kw.pop("level", 10),
                strength=14, dexterity=14, race_id="orc", armor_class=5, **kw)
        m.room = room
        srv.mobs[10_000 + len(srv.mobs)] = m
        return m

    def obj(vnum: int, kind: str = "TRASH", flags: list[str] | None = None, **kw: Any) -> Object:
        proto_class: Any = WeaponProto if kind == "WEAPON" else ScrollProto if kind == "SCROLL" else GenericProto
        return Object(proto_class(vnum=vnum, keywords=kw.pop("keywords", f"cosa{vnum}"), short_description=f"cosa {vnum}", long_description="x",
                                  object_type=kind, extra_flags=flags or [], **kw))

    def lines(*who: Any) -> list[list[str]]:
        return [list(w.player.lines) if getattr(w, "player", None) else [] for w in who]

    def key(combo: tuple[str, ...], *rest: Any) -> str:
        return "/".join(["+".join(combo), *map(str, rest)])

    out: dict[str, dict[str, Any]] = {}

    # --- combattimento ---------------------------------------------------------------------------------------------------
    from pachimud.fight import combat
    from pachimud.fight.immunity import holds_immune, to_hit_bonus

    for victim_combo in COMBOS:
        for attacker in (("warrior",), ("monk",)):
            for roll in (1, 50, 101, 5000):
                reset()
                ROLL[0] = roll
                a, v = pc(attacker), pc(victim_combo, name="Gamma", skill_percentages={"dodge": 100})
                out.setdefault("dodge", {})[key(victim_combo, attacker[0], roll)] = [combat.dodge_reduce(a, v, 10), *lines(a, v)]
    for combo in COMBOS:
        for level in (5, 20, 40):
            for wield in (False, True):
                reset()
                ch = pc(combo, level)
                if wield:
                    ch.equipped[P.WIELD] = obj(1, "WEAPON")
                out.setdefault("attacks", {})[key(combo, level, wield)] = combat.attacks_per_round(ch)
                out.setdefault("to_hit_bonus", {})[key(combo, level, wield)] = to_hit_bonus(ch, not wield)
        for level in (10, 11, 20):
            out.setdefault("holds_immune", {})[key(combo, level)] = holds_immune(pc(combo, level))
    for combo in COMBOS:
        for align in (-1000, -600, -350, 0, 349, 350, 600, 1000):
            for v_align in (-1000, 0, 1000):
                for v_level in (1, 30):
                    reset()
                    ch = pc(combo, alignment=align, experience=10**6)
                    combat.change_alignment(ch, mob(level=v_level, alignment=v_align))
                    out.setdefault("alignment", {})[key(combo, align, v_align, v_level)] = [ch.alignment, dict(ch.levels), *lines(ch)]
            ch = pc(combo, alignment=align)
            out.setdefault("class_affects", {})[key(combo, align)] = [ch.is_affected("DETECT_EVIL"), ch.is_affected("PROTECT_EVIL")]
    from pachimud.command import class_skills

    for combo in COMBOS:
        for victim_combo in (("warrior",), ("monk",)):
            for armed in (False, True):
                for roll in (1, 50, 101):
                    reset()
                    ROLL[0] = roll
                    ch = pc(combo, skill_percentages={"disarm": 60})
                    v = pc(victim_combo, name="Gamma")
                    v.equipped[P.WIELD] = obj(2, "WEAPON")
                    if armed:
                        ch.equipped[P.WIELD] = obj(3, "WEAPON")
                    class_skills._disarm(ch, v)
                    out.setdefault("disarm", {})[key(combo, victim_combo[0], armed, roll)] = [ch.position.name, sorted(s.name for s in v.equipped),
                                                                                             len(room.objects_present), *lines(ch, v)]
    for combo in COMBOS:
        for level in (20, 55):
            reset()
            ROLL[0] = 1
            ch = pc(combo, level, skill_percentages={"lay_on_hands": 100})
            friend = pc(("warrior",), name="Gamma", alignment=500, hit_points_current=10)
            COMMANDS["layhands"](ch, "gamma")
            out.setdefault("layhands", {})[key(combo, level)] = [friend.hit_points_current, *lines(ch)]
    for combo in COMBOS:
        for roll in (1, 20):
            reset()
            ROLL[0] = roll
            ch, v = pc(combo), mob()
            ch.equipped[P.WIELD], ch.equipped[P.HOLD] = obj(4, "WEAPON"), obj(5, "WEAPON")
            combat.dual_wield(ch, v)
            out.setdefault("dual_wield", {})[key(combo, roll)] = [sorted(s.name for s in ch.equipped), dict(ch.skill_percentages), *lines(ch)]

    # --- abilita' dei ladri e di campo ---------------------------------------------------------------------------------------
    from pachimud.command import explore, field_skills, fight_skills, track
    from pachimud.character import hides

    for combo in COMBOS:
        for flags in ((), ("INDOORS",)):
            for cmd, skill in (("sneak", "sneak"), ("hide", "hide")):
                reset(*flags)
                ROLL[0] = 1
                ch = pc(combo, skill_percentages={skill: 100}, known_skill_ids=[skill])
                COMMANDS[cmd](ch)
                out.setdefault(cmd, {})[key(combo, *flags)] = [ch.affects.get("SNEAK"), ch.hidden, *lines(ch)]
        reset()
        ch = pc(combo)
        COMMANDS["steal"](ch)
        out.setdefault("steal", {})[key(combo)] = lines(ch)
        for roll in (1, 50):
            reset()
            ROLL[0] = roll
            ch, other = pc(combo), pc(("warrior",), name="Gamma")
            other.inventory.extend([obj(6), obj(7)])
            explore._peek_inventory(ch, other)
            out.setdefault("peek", {})[key(combo, roll)] = lines(ch)
        reset()
        ROLL[0] = 1
        hits: list[dict[str, Any]] = []
        real_hit = fight_skills.hit
        fight_skills.hit = lambda *a, **kw: hits.append(kw)
        ch = pc(combo, skill_percentages={"backstab": 100})
        ch.equipped[P.WIELD] = obj(8, "WEAPON", weapon_type=11)
        mob()
        COMMANDS["backstab"](ch, "orco")
        fight_skills.hit = real_hit
        out.setdefault("backstab", {})[key(combo)] = [hits, *lines(ch)]
        for race in ("human", "elf"):
            out.setdefault("hunt_distance", {})[key(combo, race)] = track.hunt_distance(pc(combo, race_id=race, skill_percentages={"hunt": 50}))
        reset()
        ch = pc(combo, skill_percentages={"tan": 100})
        COMMANDS["tan"](ch)
        armor: list[Any] = []
        real_armor = hides.armor_values
        hides.armor_values = lambda *a: armor.append(real_armor(*a)) or armor[-1]
        field_skills._tan(ch, cast(Any, NS(state={"race": "human", "level": 40}, short_description="una carcassa")), "jacket")  # una carcassa finta: `_tan` legge solo `state`
        hides.armor_values = real_armor
        out.setdefault("tan", {})[key(combo)] = [armor, *lines(ch)]
        for level in (5, 20):
            reset()
            ROLL[0] = 1
            ch = pc(combo, level, hit_points_current=10, skill_percentages={"first_aid": 100})
            COMMANDS["first"](ch)
            out.setdefault("first_aid", {})[key(combo, level)] = ch.hit_points_current

    # --- magia, preghiera, pose ----------------------------------------------------------------------------------------------
    from pachimud.extras.psionic import powers as psi
    from pachimud.skill import casting, followers

    skills = srv.skill_manager.skills
    for combo in COMBOS:
        for roll in (1, 35, 101):
            reset()
            ROLL[0] = roll
            ch, god = pc(combo), pc(("warrior",), 60, name="Dio")
            COMMANDS["pray"](ch, "aiuto")
            out.setdefault("pray", {})[key(combo, roll)] = lines(ch, god)
        reset()
        ch = pc(combo)
        COMMANDS["telepathy"](ch, "nessuno", "ciao")
        out.setdefault("telepathy", {})[key(combo)] = [ch.mana_current, *lines(ch)]
        reset()
        ch = pc(combo, hit_points_current=50)
        scroll = obj(9, "SCROLL", keywords="pergamena", level=10, spells=["cure_light"])
        ch.inventory.append(scroll)
        COMMANDS["recite"](ch, "pergamena")
        out.setdefault("recite", {})[key(combo)] = [scroll in ch.inventory, *lines(ch)]
        for level in (5, 20, 40, 55):
            for roll in (0, 1, 99):
                reset()
                ROLL[0] = roll
                ch = pc(combo, level)
                COMMANDS["pose"](ch)
                out.setdefault("pose", {})[key(combo, level, roll)] = lines(ch)
        for roll in (50, 51):
            reset()
            ROLL[0] = roll
            ch, v = pc(combo), pc(("warrior",), name="Gamma")
            followers._fail(skills["charm_person"], ch, v)
            out.setdefault("charm_fail", {})[key(combo, roll)] = lines(v)
        reset()
        ROLL[0] = 101
        ch, v = pc(combo), pc(("warrior",), name="Gamma")
        psi.psi_strength(skills["psi_strength"], ch, v, 10)
        out.setdefault("psi_strength", {})[key(combo)] = dict(v.affect_mods.get("PSI_STRENGTH", {}))
        for mode in ("cast", "mind", "recall"):
            for sid in ("magic_missile", "psychic_crush", "cure_light"):
                reset()
                ch = pc(combo)
                allowed = casting._may_cast(ch, skills[sid], mode, False)
                out.setdefault("may_cast", {})[key(combo, mode, sid)] = [allowed, *lines(ch)]
        for level in (5, 20, 40):
            reset()
            ROLL[0] = 1
            ch = pc(combo, level, skill_percentages={"flame_shroud": 100}, known_skill_ids=["flame_shroud"])
            COMMANDS["flame"](ch)
            out.setdefault("psi_flame", {})[key(combo, level)] = [ch.affects.get("FIRESHIELD"), *lines(ch)]

    # --- equipaggiamento, banca, pensione ------------------------------------------------------------------------------------
    from pachimud.character import equipment, rent
    from pachimud.command import bank

    items = {"anti_mage_only": ["ANTI_MAGE", "ONLY_CLASS"], "anti_mage": ["ANTI_MAGE"], "anti_warrior": ["ANTI_WARRIOR"], "magic": ["MAGIC"],
             "only_thief": ["ONLY_CLASS", "ANTI_THIEF"], "anti_monk_cleric": ["ANTI_MONK", "ANTI_CLERIC"], "plain": []}
    for combo in COMBOS:
        for name, flags in items.items():
            reset()
            ch, item = pc(combo), obj(10, flags=flags)
            out.setdefault("restriction", {})[key(combo, name)] = [equipment.restriction(ch, item), equipment.barbarian_refuses(ch, item)]
        for level in (20, 39, 40):
            reset()
            ch = pc(combo, level)
            out.setdefault("bank", {})[key(combo, level)] = [bank._refuse_monk(ch), *lines(ch)]
            for count in (20, 21):
                reset()
                ch = pc(combo, level, gold=10**6)
                ch.inventory.extend(obj(100 + i) for i in range(count))
                offer = rent.evaluate(ch)
                out.setdefault("rent", {})[key(combo, level, count)] = [offer.ok, offer.failure, offer.cap]
    return out


if __name__ == "__main__":
    json.dump(snapshot(), sys.stdout, ensure_ascii=False, sort_keys=True, indent=0)
    sys.stdout.write("\n")
