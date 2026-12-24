"""Fotografia del comportamento delle abilita' di combattimento spostate da Python a YAML: `kick` e `bash` (F11.12, punto 4), `springleap` e
`berserk` (F12.1).

Per ogni abilita', lingua, scenario, tiro e percentuale imparata registra cosa vedono chi agisce, la vittima (un giocatore, negli scenari
di duello) e chi guarda (testi veri dei cataloghi e dei YAML delle skill, non le chiavi), punti ferita, posizioni, attese (in pulse),
chi combatte chi, la percentuale dopo il tentativo (`learn_from_mistake`), l'esperienza, il mana e gli effetti.

I tiri sono forzati: ogni `randint(a, b)` restituisce lo stesso valore `V` limitato ad `[a, b]` (1, 50 o 101), cosi' l'esito non dipende da
quanti tiri fa il codice ne' dal loro ordine. Si lancia come script (`python -I tests/skill_action_snapshot.py`) e scrive su stdout un JSON:
`tests/data/skill_actions.json.gz` e' quello preso prima della migrazione, e il test confronta."""

import json
import logging
import random
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

ROLL = [50]
"""Il valore di ogni tiro dello scenario in corso."""
random.randint = lambda a, b: max(a, min(b, ROLL[0]))  # prima di importare pachimud: `from random import randint` prende questa
NOW = 1000.0
ROOM = 99_001
"""Una stanza che non c'e' nei contenuti di serie."""
SKILLS = ("kick", "bash", "springleap", "berserk")
LEARNS = {"springleap": "spring_leap"}
"""Il comando -> la skill (la percentuale imparata), se hanno nomi diversi."""
OWN_CLASS = {"springleap": "monk", "berserk": "barbarian"}
"""La classe di chi agisce negli scenari che non la scelgono (default `warrior`): quella che ha la capacita'."""
LANGUAGES = ("it", "en")
ROLLS = (1, 50, 101)
LEARNED = (0, 60, 100)


class Screen:
    """Il giocatore finto: traduce come il vero `Player` (cataloghi e `skill:<id>.<chiave>` dei YAML) e ricorda quello che riceve."""

    def __init__(self, server: Any, language: str) -> None:
        self.server, self.language, self.lines = server, language, []

    def t(self, key: str, **kw: Any) -> str:
        """Traduce con il codice di `Player.t`."""
        from pachimud.server.player import Player

        return Player.t(self, key, **kw)  # type: ignore[arg-type]

    def send_message(self, text: str) -> None:
        """Un messaggio."""
        self.lines.append(text)

    def tell(self, *lines: str) -> None:
        """Piu' righe."""
        self.lines.extend(lines)


def server() -> Any:
    """Un vero `PachimudServer` con i soli contenuti di serie (il database non si apre)."""
    from pachimud.server.pachimud_server import PachimudServer

    folder = Path(tempfile.mkdtemp())
    cfg = folder / "cfg.yaml"
    cfg.write_text(f"start_room: 400001\ndatabase_url: 'sqlite+aiosqlite:///{folder / 'x.db'}'\ndefinition_path: '{folder}'\nextensions: [pachimud.packs.classic, pachimud.extras.psionic]\n")
    return PachimudServer(cfg)


def snapshot() -> dict[str, Any]:
    """Il comportamento di adesso."""
    logging.disable(logging.CRITICAL)
    srv = server()
    time.monotonic = lambda: NOW  # le attese (`wait_until`) diventano numeri fissi
    from pachimud.character.character import Character
    from pachimud.character.enums import Position
    from pachimud.command import discover_commands
    from pachimud.command.registry import COMMANDS
    from pachimud.fight.combat import set_fighting
    from pachimud.mob.mob import Mob
    from pachimud.zone.room.room import Room

    discover_commands()
    from pachimud.command.definitions import PACKAGED
    from pachimud.command.layers import apply_command_definitions
    from pachimud.packs.classic import definitions_path

    apply_command_definitions([PACKAGED, *definitions_path])  # i comandi `type: skill` stanno nel pacchetto, come li applica il server
    pulse_s = srv.cfg.pulse_ms / 1000

    def person(name: str, language: str, room: Room, **kw: Any) -> Character:
        screen = Screen(srv, language)
        kw.setdefault("class_levels", {"warrior": 20})
        ch = Character(srv=srv, name=name, hit_points_current=100, hit_points_max=100, mana_current=100, mana_max=100, strength=14, dexterity=14,
                       player=screen, race_id=kw.pop("race_id", "human"), **kw)  # type: ignore[arg-type]
        ch.class_defs = {c: srv.class_manager.classes[c] for c in ch.class_levels if c in srv.class_manager.classes}
        ch.room = room
        srv.pcs[len(srv.pcs) + 1] = type("P", (), {"character": ch})()
        return ch

    def mob(name: str, room: Room, **kw: Any) -> Mob:
        m = Mob(srv=srv, name=name, keywords=name.lower(), is_mob=True, flags=kw.pop("flags", []), hit_points_current=kw.pop("hp", 60),
                hit_points_max=60, level=kw.pop("level", 10), strength=14, dexterity=kw.pop("dexterity", 14), race_id=kw.pop("race_id", "orc"),
                armor_class=kw.pop("armor_class", 5), **kw)
        m.room = room
        srv.mobs[10_000 + len(srv.mobs)] = m
        return m

    def state(c: Any) -> dict[str, Any]:
        return {"hp": c.hit_points_current, "position": c.position.name, "fighting": getattr(c.fighting, "name", None),
                "wait": round((c.wait_until - NOW) / pulse_s, 3) if c.wait_until > NOW else 0, "dead": c.is_dead,
                "skills": dict(getattr(c, "skill_percentages", {}) or {}), "exp": getattr(c, "experience", None),
                "mana": c.mana_current, "affects": dict(c.affects),
                "lines": list(c.player.lines) if c.player else []}

    def run(skill: str, setup: str, language: str, roll: int, learned: int) -> dict[str, Any]:
        srv.pcs.clear()
        srv.mobs.clear()
        random.seed(0)
        ROLL[0] = roll
        room = Room(vnum=ROOM, manager=srv.zone_manager)
        srv.zone_manager.rooms[ROOM] = room
        learns = LEARNS.get(skill, skill)
        actor_kw: dict[str, Any] = {"skill_percentages": {learns: learned}, "class_levels": {OWN_CLASS.get(skill, "warrior"): 20}}
        actor_kw.update(CLASSES.get(setup, {}))
        if skill in OWN_CLASS and "warrior" in actor_kw["class_levels"]:  # immortale, primo livello, gigante: con la classe dell'abilita'
            actor_kw["class_levels"] = {OWN_CLASS[skill]: actor_kw["class_levels"]["warrior"]}
        if setup == "mob_actor":
            actor: Any = mob("Alfa", room, level=20)
            actor.skill_percentages = {learns: learned}
        else:
            actor = person("Alfa", language, room, **actor_kw)
        watcher = person("Beta", language, room)
        victim: Any = person("Gamma", language, room, preferences=["racewar"]) if setup == "duel" else mob("Orco", room, **VICTIMS.get(setup, {}))
        if setup == "duel":
            actor.preferences = ["racewar"]
        words: tuple[str, ...] = (victim.name.lower(),)
        if setup in ("fighting", "duel", "wounded", "dies", "fight_sitting", "berserked", *CLASSES):
            set_fighting(actor, victim)
            set_fighting(victim, actor)
            words = ()
            if skill == "springleap" and setup != "fighting":  # si salta solo da seduti: "fighting" resta in piedi (posizione sbagliata)
                actor.position = Position.SITTING
        elif setup == "no_target":
            words = ()
        elif setup == "unknown":
            words = ("drago",)
        elif setup == "self":
            words = ("alfa",)
        elif setup == "two_words":
            words = ("orco", "subito")
        if setup == "asleep":
            victim.position = Position.SLEEPING
        if setup == "victim_mounted":
            victim.mounted_on = mob("Cavallo", room)
        if setup == "actor_mounted":
            actor.mounted_on = mob("Cavallo", room)
        if setup == "crowded_actor":
            for i in range(4):
                set_fighting(mob(f"Lupo{i}", room), actor)
        if setup == "crowded_victim":
            for i in range(9):
                set_fighting(mob(f"Lupo{i}", room), victim)
        if setup == "peaceful":
            room.flags = ["PEACEFUL"]
        if setup in ("sitting", "sleeping", "resting"):
            actor.position = {"sitting": Position.SITTING, "sleeping": Position.SLEEPING, "resting": Position.RESTING}[setup]
        if setup == "waiting":
            actor.wait_until = NOW + 5
        if setup == "fight_sitting":
            actor.position = Position.SITTING
        if setup == "berserked":
            actor.affects["BERSERK"] = 9999
        COMMANDS[skill](actor, *words)
        return {"actor": state(actor), "victim": state(victim), "watcher": state(watcher)}

    out: dict[str, Any] = {}
    for skill in SKILLS:
        for setup in SETUPS:
            for language in LANGUAGES:
                for roll in ROLLS:
                    for learned in LEARNED:
                        out[f"{skill}/{setup}/{language}/{roll}/{learned}"] = run(skill, setup, language, roll, learned)
    return out


CLASSES: dict[str, dict[str, Any]] = {
    "monk": {"class_levels": {"monk": 20}}, "barbarian": {"class_levels": {"barbarian": 20}}, "mage": {"class_levels": {"mage": 20}},
    "immortal": {"class_levels": {"warrior": 55}}, "low_level": {"class_levels": {"warrior": 1}},
    "giant": {"class_levels": {"warrior": 20}, "race_id": "giant"}, "mob_actor": {},
}
"""Scenari che cambiano chi agisce (tutti in combattimento con l'orco)."""
VICTIMS: dict[str, dict[str, Any]] = {
    "huge": {"flags": ["HUGE"]}, "giant": {"flags": ["HUGE"]}, "strong": {"level": 30, "dexterity": 18, "armor_class": -5},
    "clumsy": {"level": 13, "dexterity": 3, "armor_class": 12}, "wounded": {"hp": 1}, "dies": {"hp": -9},
}
"""Scenari che cambiano la vittima (un mob)."""
SETUPS = ("fighting", "named", "no_target", "unknown", "self", "two_words", "asleep", "victim_mounted", "actor_mounted", "crowded_actor",
          "crowded_victim", "huge", "strong", "clumsy", "wounded", "dies", "duel", "peaceful", "sitting", "sleeping", "resting", "waiting", "fight_sitting", "berserked", *CLASSES)


if __name__ == "__main__":
    json.dump(snapshot(), sys.stdout, ensure_ascii=False, sort_keys=True, indent=0)
    sys.stdout.write("\n")
