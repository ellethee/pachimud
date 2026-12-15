"""Soffi dei mob .

Un mob dichiara i suoi soffi nel YAML (`breath: [fire, frost]`, `breath_cost`); un'estensione ne aggiunge di nuovi con
`@breath_weapon("nome")`. In combattimento (`breath_tick`, dal giro dei mob) il mob soffia a caso su chi combatte e su chi sta
vicino: prima tutti si spaventano (`fear`), poi ogni bersaglio e' colpito con probabilita' diverse e puo' dimezzare il danno
con il tiro salvezza `breath`.

Fuoco e gelo rovinano anche lo zaino della vittima (il fuoco brucia, il gelo spezza):
dal primo oggetto, ognuno che non supera il tiro salvezza `breath` e' distrutto, e ci si ferma al primo rotolo, bacchetta,
bastone o barca (fuoco) o recipiente e pozione (gelo).

shortcut: le pozioni `dragon breath` e i soffi dei giocatori non ci sono."""

from __future__ import annotations

from collections.abc import Callable
from logging import getLogger
from random import choice, randint
from typing import TYPE_CHECKING

from pachimud.character.saving import is_immortal, max_level, saves_spell
from pachimud.common.helpers.dice import roll
from pachimud.common.registry import Registry
from pachimud.fight.combat import damage
from pachimud.skill.handlers import run_handler
from pachimud.fight.combat import flee
from pachimud.skill.polymorph import form_proto
from pachimud.fight.combat import awake

if TYPE_CHECKING:
    from pachimud.character.creature import Creature
    from pachimud.skill.schema.loader_skill import LoaderSkill

log = getLogger(__name__)

BreathFunc = Callable[["Creature", "Creature", int], None]
"""Un soffio: `(chi soffia, vittima, livello)`."""
_BREATHS: Registry[str, BreathFunc] = Registry("breath_weapon")

PROTECTIONS = {"fire": "PROT_BREATH_FIRE", "frost": "PROT_BREATH_FROST", "acid": "PROT_BREATH_ACID", "gas": "PROT_BREATH_GAS",
               "lightning": "PROT_BREATH_ELEC"}
"""L'effetto che protegge da ciascun soffio (oltre a `PROT_DRAGON_BREATH`, che li ferma tutti)."""


_RESISTANCES: Registry[str, Callable[["Creature", str], int]] = Registry("breath_resistance")
"""Regole di estensione che riducono i soffi: `(vittima, tipo) -> percentuale di danno tolta` (0..100)."""
breath_resistance = _RESISTANCES.add
"""Decoratore: registra una regola di resistenza ai soffi (le percentuali di tutte le regole si applicano in successione)."""


_WARNINGS: Registry[str, Callable[["Creature", "Creature"], None]] = Registry("breath_warning")
"""Regole di estensione che avvisano un presente prima del soffio: `(chi soffia, presente)`; l'avviso lo scrive la regola."""
breath_warning = _WARNINGS.add
"""Decoratore: registra una regola di avviso dei soffi in arrivo (si chiama per ogni presente non immortale, dopo l'inspirazione)."""


def known_breaths() -> set[str]:
    """I nomi dei soffi registrati (quelli di serie e quelli delle estensioni)."""
    return set(_BREATHS)


def breath_weapon(name: str) -> Callable[[BreathFunc], BreathFunc]:
    """Decoratore: registra la funzione come soffio `name` (usabile in `breath:` dei mob; uno stesso nome sostituisce)."""

    def register(func: BreathFunc) -> BreathFunc:
        return _BREATHS.register(name, func)

    return register


def unregister_breath_weapon(name: str) -> bool:
    """Toglie il soffio `name` (`True` se c'era)."""
    return _BREATHS.unregister(name)


def _skill(ch: Creature, skill_id: str) -> LoaderSkill | None:
    manager = getattr(ch.srv, "skill_manager", None)
    return manager.skills.get(skill_id) if manager else None


def _protected(victim: Creature, kind: str) -> bool:
    """`prot from dragon breath` ferma ogni soffio, le altre il loro (gas, fuoco, gelo, acido, fulmine)."""
    return victim.is_affected("PROT_DRAGON_BREATH") or victim.is_affected(PROTECTIONS[kind])


OBJECT_DAMAGE = {"fire": ("burns", {"SCROLL", "WAND", "STAFF", "BOAT"}), "frost": ("shatters", {"DRINKCON", "POTION"})}
"""Soffi che danneggiano lo zaino: il messaggio e i tipi di oggetto al primo dei quali ci si ferma."""


def _ruin_inventory(victim: Creature, kind: str) -> None:
    """Il ciclo sull'inventario dei soffi di fuoco e gelo: ogni oggetto che non supera il tiro salvezza
    `breath` e' distrutto (un solo messaggio a chi lo perde), fino al primo del tipo che ferma il ciclo."""
    message, stop = OBJECT_DAMAGE[kind]
    for item in list(victim.inventory):
        if item.proto.object_type in stop:
            break
        if not saves_spell(victim, "breath"):
            victim.inventory.remove(item)
            victim.message(victim.t(f"fight.breath.{message}", object=item.short_description))


def _fixed(ch: Creature, victim: Creature, level: int, kind: str) -> None:
    """`spell_<kind>_breath`: i punti ferita di chi soffia (in proporzione al livello, almeno 10); la meta' se la vittima
    supera il tiro salvezza `breath`; un quarto se ha la protezione giusta."""

    dam = max(10, ch.hit_points_max * level // max(1, max_level(ch)))
    if saves_spell(victim, "breath"):
        dam >>= 1
    if kind in OBJECT_DAMAGE:
        _ruin_inventory(victim, kind)
    if _protected(victim, kind):
        ch.qrm(to_me="fight.breath.deflect.you", to_target=(victim, "fight.breath.deflect.victim"),
               to_room="fight.breath.deflect.room")
        dam //= 4
    for rule in list(_RESISTANCES.values()):
        dam = dam * (100 - max(0, min(100, rule(victim, kind)))) // 100
    damage(ch, victim, dam, _skill(ch, f"{kind}_breath"))


@breath_weapon("fire")
def fire(ch: Creature, victim: Creature, level: int) -> None:
    """Soffio di fuoco."""
    _fixed(ch, victim, level, "fire")


@breath_weapon("frost")
def frost(ch: Creature, victim: Creature, level: int) -> None:
    """Soffio di gelo."""
    _fixed(ch, victim, level, "frost")


@breath_weapon("acid")
def acid(ch: Creature, victim: Creature, level: int) -> None:
    """Soffio acido."""
    _fixed(ch, victim, level, "acid")


@breath_weapon("gas")
def gas(ch: Creature, victim: Creature, level: int) -> None:
    """Soffio di gas."""
    _fixed(ch, victim, level, "gas")


@breath_weapon("lightning")
def lightning(ch: Creature, victim: Creature, level: int) -> None:
    """Soffio di fulmine."""
    _fixed(ch, victim, level, "lightning")


@breath_weapon("geyser")
def geyser(ch: Creature, victim: Creature, level: int) -> None:
    """`dice(livello, 3)` a ognuno (qui per ogni vittima scelta); gli immortali ne sentono solo il calore."""

    skill = _skill(ch, "geyser")
    if is_immortal(victim):
        victim.message(victim.t("skill:geyser.immune"))
        return
    damage(ch, victim, roll(level, 3), skill)


def in_group(a: Creature, b: Creature) -> bool:
    """`in_group`: stesso capogruppo e tutti e due in gruppo."""
    return a.grouped and b.grouped and (a.following or a) is (b.following or b)


def choose_victims(ch: Creature, first: Creature) -> list[Creature]:
    """`choose_victims`: chi viene colpito dal soffio. Il primo bersaglio sempre; chi soffia mai; i compagni di gruppo del
    bersaglio (e chi lo segue o e' seguito da lui) e chi combatte chi soffia 4 volte su 5; gli altri presenti 2 volte su 5."""
    hit: list[Creature] = []
    for cons in ch.room.characters_present:
        if cons is first:
            yes = True
        elif cons is ch:
            yes = False
        elif (in_group(first, cons) or cons is first.following or cons.following is first) and (yes := randint(1, 5) != 3):
            pass
        elif cons.fighting is ch:
            yes = randint(1, 5) != 3
        else:
            yes = randint(1, 5) < 3
        if yes:
            hit.append(cons)
    return hit


def _fear(ch: Creature, victim: Creature) -> None:
    """Paura, col livello di chi soffia: tutti i presenti (non immortali) rischiano di fuggire."""

    if (fear := _skill(ch, "fear")) is not None:
        run_handler(fear, ch, victim, max_level(ch))


def breathe(ch: Creature, target: Creature, cost: int, func: BreathFunc | None) -> None:
    """`breath_weapon`: chi soffia inspira, spaventa tutti, poi colpisce chi ha scelto (anche nessuno, se la paura li
    ha fatti scappare); senza soffio o senza nessun altro presente all'inizio tossisce e fugge. Il mana scende di `cost`
    (anche sotto zero)."""

    ch.room.echo("fight.breath.inhale", exclude=[ch], actor=ch, player=ch.name)
    others = [t for t in ch.room.characters_present if t is not ch and not is_immortal(t)]
    for other in others:
        for rule in list(_WARNINGS.values()):
            rule(ch, other)
        _fear(ch, other)
    victims = choose_victims(ch, target)
    if func is not None and others:  # la lista di `choose_victims` non e' mai vuota (c'e' chi soffia), anche se non colpisce nessuno
        ch.room.echo("fight.breath.breathe", exclude=[ch], actor=ch, player=ch.name)
        for victim in victims:
            if not is_immortal(victim) and victim.room is ch.room and not victim.is_dead:
                func(ch, victim, max_level(ch))
        ch.mana_current -= cost
    else:
        ch.room.echo("fight.breath.sputter", exclude=[ch], actor=ch, player=ch.name)
        flee(ch)


def use_breath_weapon(ch: Creature, target: Creature, cost: int, func: BreathFunc | None) -> None:
    """`use_breath_weapon`: con mana a zero o piu' si soffia; sotto zero solo se ferito (meta' dei punti ferita fino a `-cost`,
    un quarto fino a `-2*cost`); oltre `-3*cost` si tossisce soltanto."""
    mana, hp, limit = ch.mana_current, ch.hit_points_current, ch.hit_points_max
    if mana >= 0 or (hp < limit // 2 and mana >= -cost) or (hp < limit // 4 and mana >= -2 * cost):
        breathe(ch, target, cost, func)
    elif mana <= -3 * cost:
        breathe(ch, target, 0, None)


def breath_list(ch: Creature) -> tuple[list[str], int]:
    """I soffi di `ch` e il loro costo: quelli del mob, o della forma che ha preso con `polymorph self`."""

    if (names := getattr(ch, "breath", None)) is not None and names:
        return list(names), getattr(ch, "breath_cost", 30)
    proto = form_proto(ch)
    return (list(proto.breath), proto.breath_cost) if proto is not None else ([], 30)


def breath_tick(mob: Creature) -> None:
    """Un mob sveglio che combatte nella sua stanza soffia con uno dei suoi soffi."""

    names, cost = breath_list(mob)
    victim = mob.fighting
    if not names or victim is None or not awake(mob) or mob.is_dead or victim.room is not mob.room:
        return
    name = choice(names)
    func = _BREATHS.get(name)
    if func is None:
        log.warning("Il mob %s ha un soffio sconosciuto: %s", mob.name, name)
        return
    use_breath_weapon(mob, victim, cost, func)
