"""Le abilita' d'azione scritte in YAML (`action:` di `skills/*.yaml`): le esegue un comando `type: skill`
di `definitions/commands/*.yaml`, che porta alias, posizione minima e attese come ogni comando.

In ordine: la stanza pacifica (`peaceful`), la capacita' di classe (`ability`), il bersaglio (la creatura nominata o, senza parola, chi
combatte con chi agisce: `no_target`, `self_target`), i controlli (`checks`: il primo vero manda il suo testo e ferma), i passi di `before`,
il tiro (`roll`: fallisce se supera la percentuale imparata, al massimo 100) e i passi di `success` o di `failure`. Le formule
(`skill/expr.py`) leggono i fatti di `FACTS`, i nomi delle posizioni (`SITTING`), `affected_<effetto>` e, con ogni altro nome, il livello
di chi agisce in quella classe (`monk`: 0 se non e' monaco).

Il vocabolario e' piccolo apposta: cio' che non ci sta (cercare altre creature, oggetti, porte, tabelle) resta un comando Python
(`docs/abilita-yaml.md`)."""

from __future__ import annotations

from collections.abc import Callable, Iterator, Mapping
from logging import getLogger
from typing import TYPE_CHECKING

from pachimud.character.enums import Position
from pachimud.character.saving import is_immortal, max_level
from pachimud.command.fight_skills import _can, _learned, too_big
from pachimud.fight.combat import (
    armor_class, attackers, awake, check_peaceful, damage, hit_or_miss, learn_from_mistake, set_wait, tables, update_pos, violence_pulses,
)
from pachimud.skill.expr import evaluate

if TYPE_CHECKING:
    from pachimud.character.creature import Creature
    from pachimud.skill.schema.loader_skill import ActionStep, LoaderSkill

log = getLogger(__name__)

FACTS: dict[str, Callable[[Creature, Creature], int]] = {
    "level": lambda ch, v: max_level(ch),
    "victim_level": lambda ch, v: max_level(v),
    "immortal": lambda ch, v: is_immortal(ch),
    "pulse": lambda ch, v: violence_pulses(ch),
    "mounted": lambda ch, v: ch.mounted_on is not None,
    "victim_mounted": lambda ch, v: v.mounted_on is not None,
    "attackers": lambda ch, v: attackers(ch),
    "victim_attackers": lambda ch, v: attackers(v),
    "victim_ac": lambda ch, v: armor_class(v),
    "victim_reaction": lambda ch, v: tables(v).reaction(v.dexterity) if v.dexterity else 0,
    "victim_awake": lambda ch, v: awake(v),
    "victim_alive": lambda ch, v: not v.is_dead,
    "too_big": lambda ch, v: too_big(ch, v),
    "peaceful": lambda ch, v: check_peaceful(ch, None),
    "self": lambda ch, v: v is ch,
    "fighting": lambda ch, v: ch.fighting is not None,
    "position": lambda ch, v: ch.position,
}
"""I nomi che le formule di un'azione leggono (chi agisce, la vittima `v`): valori interi, vero = 1. Si calcolano quando servono."""
AFFECTED = "affected_"
"""`affected_<effetto>` vale 1 se chi agisce ha quell'effetto (`affected_berserk`: `is_affected("BERSERK")`)."""


def is_fact(name: str) -> bool:
    """`name` e' un fatto, il nome di una posizione o `affected_<effetto>` (per `validate`; le classi le controlla a parte)."""
    return name in FACTS or name in Position.__members__ or (name.startswith(AFFECTED) and len(name) > len(AFFECTED))


class Facts(Mapping[str, int]):
    """I fatti di un'azione per le formule: `FACTS`, poi il livello di chi agisce nella classe con quel nome (0 se non la ha)."""

    def __init__(self, ch: Creature, victim: Creature) -> None:
        self.ch, self.victim = ch, victim

    def __getitem__(self, name: str) -> int:
        if (getter := FACTS.get(name)) is not None:
            return int(getter(self.ch, self.victim))
        if name in Position.__members__:
            return Position[name]
        if name.startswith(AFFECTED):
            return int(self.ch.is_affected(name[len(AFFECTED):].upper()))
        return self.ch.levels.get(name, 0)

    def __contains__(self, name: object) -> bool:
        return isinstance(name, str)  # i nomi sconosciuti li segnala `validate` (`action-invalid`)

    def __iter__(self) -> Iterator[str]:
        return iter(FACTS)

    def __len__(self) -> int:
        return len(FACTS)


def _who(step: ActionStep, ch: Creature, victim: Creature) -> Creature:
    return victim if step.who == "victim" else ch


def _damage(skill: LoaderSkill, step: ActionStep, ch: Creature, victim: Creature, facts: Facts) -> None:
    """Un colpo di chi agisce (i testi del colpo, come un pugno): anche 0 fa iniziare il combattimento; con `to_hit` 0 se manca."""
    amount = evaluate(step.amount or 0, facts)
    damage(ch, victim, 0 if step.to_hit and not hit_or_miss(ch, victim) else amount)


def _message(skill: LoaderSkill, step: ActionStep, ch: Creature, victim: Creature, facts: Facts) -> None:
    """I testi `player.<key>` (chi agisce), `target.<key>` (la vittima) e `room.<key>` (gli altri) della skill, quelli che ci sono."""
    key = f"skill:{skill.skill_id}.%s.{step.key}"
    has = {part: skill.message(f"{part}.{step.key}") is not None for part in ("player", "target", "room")}
    ch.qrm(to_me=key % "player" if has["player"] else None, to_target=(victim, key % "target") if has["target"] else None,
           to_room=key % "room" if has["room"] else None)


def _position(skill: LoaderSkill, step: ActionStep, ch: Creature, victim: Creature, facts: Facts) -> None:
    _who(step, ch, victim).position = Position[step.position or "STANDING"]


def _wait(skill: LoaderSkill, step: ActionStep, ch: Creature, victim: Creature, facts: Facts) -> None:
    set_wait(_who(step, ch, victim), evaluate(step.pulses or 0, facts))


def _learn(skill: LoaderSkill, step: ActionStep, ch: Creature, victim: Creature, facts: Facts) -> None:
    learn_from_mistake(ch, skill.skill_id, step.cap or 95)


def _mana(skill: LoaderSkill, step: ActionStep, ch: Creature, victim: Creature, facts: Facts) -> None:
    who = _who(step, ch, victim)
    who.mana_current = max(0, who.mana_current - evaluate(step.amount or 0, facts))


def _affect(skill: LoaderSkill, step: ActionStep, ch: Creature, victim: Creature, facts: Facts) -> None:
    """Un effetto senza modificatori (come `affects[...]` del berserk); per i modificatori ci sono gli `effects:` delle magie."""
    _who(step, ch, victim).affects[step.name or ""] = evaluate(step.duration or 0, facts)


def _update_pos(skill: LoaderSkill, step: ActionStep, ch: Creature, victim: Creature, facts: Facts) -> None:
    update_pos(_who(step, ch, victim))


STEPS: dict[str, Callable[[LoaderSkill, ActionStep, Creature, Creature, Facts], None]] = {
    "damage": _damage, "message": _message, "position": _position, "wait": _wait, "learn": _learn, "mana": _mana, "affect": _affect,
    "update_pos": _update_pos,
}
"""Il `type` di un passo -> cosa fa."""


def perform(ch: Creature, skill_id: str, target: Creature | None) -> None:
    """Esegue l'azione della skill `skill_id` (cercata a ogni uso: un'estensione o una ricarica la possono cambiare) contro `target`."""
    manager = getattr(ch.srv, "skill_manager", None)
    skill = manager.skills.get(skill_id) if manager is not None else None
    if skill is None or skill.action is None:
        log.warning("Il comando della skill '%s' non trova la sua azione (skill tolta o senza `action:`)", skill_id)
        ch.message(ch.t("fight.skill.wrong_class"))
        return
    action = skill.action
    if action.peaceful and check_peaceful(ch):
        return
    if action.ability and not _can(ch, action.ability):
        return
    victim = target or ch.fighting
    if victim is None or (victim is ch and action.self_target):
        ch.message(ch.t(action.no_target if victim is None else action.self_target or ""))
        return
    facts = Facts(ch, victim)
    for check in action.checks:
        if evaluate(check.if_, facts):
            ch.message(ch.t(check.say, target=victim.name))
            return
    _run(skill, action.before, ch, victim, facts)
    _run(skill, action.failure if evaluate(action.roll, facts) > min(100, _learned(ch, skill.skill_id)) else action.success, ch, victim, facts)


def _run(skill: LoaderSkill, steps: list[ActionStep], ch: Creature, victim: Creature, facts: Facts) -> None:
    """I passi, in ordine: quelli senza `if` o con `if` vero."""
    for step in steps:
        if step.if_ is None or evaluate(step.if_, facts):
            STEPS[step.type](skill, step, ch, victim, facts)
