"""Abilita' di campo: `swim`, `sign` e `carve`.

`tan` (pelli e armature dai cadaveri) e `disguise` (i mob dimenticano chi sei).

shortcut: `disguise` non toglie la paura dei mob: qui non c'e' un modello della paura."""

from __future__ import annotations

from random import randint

from pachimud.character import hides
from pachimud.character.creature import Creature
from pachimud.character.enums import Position
from pachimud.character.riding import is_humanoid
from pachimud.character.classes.abilities import classes_of, has_ability
from pachimud.character.saving import is_immortal
from pachimud.character.speech import RANDOM_WORDS
from pachimud.common.helpers.target import get_object_target
from pachimud.fight.combat import learn_from_mistake, set_wait, violence_pulses
from pachimud.fight.hatred import rem_hated
from pachimud.zone.room.room import seen_as

from .explore_skills import FOUND_FOOD
from .fight_skills import _can, _learned
from .registry import command
from pachimud.skill.effects import apply_affect

GROUP = "skills"
GROUP_DESCRIPTION = "Abilita'"
SWIM_TIRED = "SWIM_TIRED"
"""Effetto di `swim` che segna la fatica dopo aver nuotato: -10 di movimento massimo."""
SWIM_TIRED_TICKS = 13
CARCASS_MIN_WEIGHT = 70
"""Sotto questo peso un cadavere non ha piu' carne buona; ogni razione ne toglie 50."""
RATION_WEIGHT = 50
CORPSE_PREFIX = "il cadavere di "


@command("swim")
def swim_cmd(character: Creature, *_: str) -> None:
    """Nuoti per un po': respiri sott'acqua per un tempo che dipende dall'abilita', poi sei esausto."""
    ch = character
    ch.message(ch.t("skill:swim.player.try"))
    if ch.is_affected("WATER_BREATH"):  # gia' lo puoi fare, esce in silenzio (anche se esausto)
        return
    if SWIM_TIRED in ch.affects:
        ch.message(ch.t("skill:swim.errors.tired"))
        return
    learned = _learned(ch, "swim")
    if randint(1, 101) > learned:
        ch.message(ch.t("skill:swim.player.afraid"))
        if 0 < learned < 95 and randint(1, 101) > learned:
            ch.message(ch.t("skill:swim.player.braver"))
            ch.skill_percentages["swim"] = learned + 1  # type: ignore[attr-defined]
        return

    ch.affects["WATER_BREATH"] = learned // 10 + 1
    apply_affect(ch, SWIM_TIRED, SWIM_TIRED_TICKS, {"move_max": -10})


def _garble(text: str, learned: int) -> str:
    """Il testo dei segni: ogni parola riesce con probabilita' legata all'abilita', altrimenti e' una parola a caso."""
    return " ".join(w if randint(1, 75 + len(w)) < learned else RANDOM_WORDS[randint(0, 49)] for w in text.split())


@command("sign")
def sign_cmd(character: Creature, *words: str) -> None:
    """Parla con i segni: chi conosce l'abilita' `sign` capisce, gli altri vedono solo che muovi le mani in modo buffo.
    usage: sign <messaggio>
    """
    ch = character
    text = " ".join(words)
    if not text:
        ch.message(ch.t("skill:sign.errors.what"))
    elif not is_humanoid(ch):
        ch.message(ch.t("skill:sign.errors.hands"))
    else:
        shown = text if is_immortal(ch) else _garble(text, _learned(ch, "sign"))
        parts = text.split()
        diff = (len(parts[0]) if parts else 0) - len(parts)  # conta solo la prima parola del testo scritto, meno una per parola
        span = max(abs(diff), 1)  # `number(1, diff)`: con `diff` negativo `%` da' un resto in 0..|diff|-1; con 0 o 1 il tiro e' 1
        for listener in ch.room.characters_present:
            if listener is ch:
                continue
            sender = seen_as(listener, ch)
            if _learned(listener, "sign") > randint(1, span):
                listener.message(listener.t("skill:sign.room.message", sender=sender, message=shown))
            else:
                listener.message(listener.t("skill:sign.room.funny", sender=sender))
        ch.message(ch.t("skill:sign.player.said", message=text))


@command("carve")
def carve_cmd(character: Creature, word: str | None = None, *_: str) -> None:
    """Ricava una razione da un cadavere (ranger, con l'abilita' `ration`): costa concentrazione e lascia meno carne."""
    ch = character
    if ch.is_mob or not _can(ch, "carve"):
        return
    corpse = get_object_target(ch, word) if word else None
    if not _learned(ch, "ration"):
        ch.message(ch.t("skill:ration.errors.unskilled"))
    elif corpse is None:
        ch.message(ch.t("skill:ration.errors.not_here"))
    elif not corpse.is_corpse:
        ch.message(ch.t("skill:ration.errors.not_corpse"))
    elif corpse.proto.weight < CARCASS_MIN_WEIGHT if "weight" not in corpse.overrides else corpse.overrides["weight"] < CARCASS_MIN_WEIGHT:
        ch.message(ch.t("skill:ration.errors.no_meat"))
    elif ch.mana_current < 10 and not is_immortal(ch):
        ch.message(ch.t("skill:ration.errors.mana"))
    elif randint(1, 101) > _learned(ch, "ration"):
        ch.message(ch.t("skill:ration.player.fail"))
        ch.mana_current -= 5
        learn_from_mistake(ch, "ration", 95)
        set_wait(ch, violence_pulses(ch) * 3)
    else:
        ch.qrm(to_me="skill:ration.player.done", to_room="skill:ration.room.done", params={"object": corpse.short_description})
        try:
            food = ch.srv.object_manager.get_new_instance(FOUND_FOOD)  # type: ignore[union-attr, attr-defined]
        except (ValueError, AttributeError):
            return  # la razione non esiste nel mondo
        name = corpse.short_description.removeprefix(CORPSE_PREFIX)
        food.overrides.update(
            keywords=f"ration slice filet food razione {name}", short_description=ch.t("skill:ration.object.short", name=name),
            long_description=ch.t("skill:ration.object.long", name=name),
        )
        corpse.overrides["weight"] = corpse.overrides.get("weight", corpse.proto.weight) - RATION_WEIGHT
        if randint(1, 6) == 6:
            food.state["poisoned"] = True
        ch.room.objects_present.append(food)
        set_wait(ch, violence_pulses(ch) * 3)


DISGUISE = "DISGUISE"
"""Effetto di `disguise`: dura 24 tick, un giorno."""


def _article(text: str) -> str:
    """La prima lettera maiuscola, il resto com'e'."""
    return text[:1].upper() + text[1:]


@command("tan")
def tan_cmd(character: Creature, word: str | None = None, kind: str | None = None, *_: str) -> None:
    """Conci la pelle di una carcassa e ne ricavi un'armatura (barbari, guerrieri e ranger): `tan <carcassa> <oggetto>`.
    Gli oggetti sono shield, jacket, boots, gloves, leggings, sleeves, helmet e bag.
    usage: tan <carcassa> <shield|jacket|boots|gloves|leggings|sleeves|helmet|bag>
    """
    ch = character
    if ch.is_mob:
        return
    if ch.mounted_on:
        ch.message(ch.t("skill:tan.errors.mounted"))
    elif not has_ability(ch, "tan"):
        ch.message(ch.t("skill:tan.errors.class"))
    elif not word:
        ch.message(ch.t("skill:tan.errors.what"))
    elif not kind:
        ch.message(ch.t("skill:tan.errors.kind"))
    elif (corpse := get_object_target(ch, word)) is None:
        ch.message(ch.t("skill:tan.errors.not_here"))
    elif not corpse.is_corpse:
        ch.message(ch.t("skill:tan.errors.not_corpse"))
    elif not corpse.state.get("race") or not corpse.state.get("level"):
        ch.message(ch.t("skill:tan.errors.nothing_left"))  # `affected[0/1]` azzerati: gia' conciata o rovinata
    elif not _learned(ch, "tan") or ch.position <= Position.SLEEPING:
        ch.message(ch.t("skill:tan.errors.unskilled"))
    elif randint(1, 101) > _learned(ch, "tan"):
        corpse.state["level"] = 0  # la carcassa non serve piu' ad altro
        ch.qrm(to_me="skill:tan.player.fail", to_room="skill:tan.room.fail", params={"object": corpse.short_description})
        learn_from_mistake(ch, "tan", 95)
        set_wait(ch, violence_pulses(ch) * 3)
    elif kind.lower() not in hides.KINDS:
        ch.message(ch.t("skill:tan.errors.illegal"))
    else:
        _tan(ch, corpse, kind.lower())


def _tan(ch: Creature, corpse: object, kind: str) -> None:
    """La parte riuscita di `tan`: l'oggetto di cuoio con la CA che dipende dal livello e dalla razza del morto."""
    race, level = corpse.state["race"], corpse.state["level"]  # type: ignore[attr-defined]
    hide, halve = hides.hide_for(race)
    acapply, acbonus = hides.armor_values(level, halve, kind, max((c.tan_bonus for c in classes_of(ch).values()), default=0))
    if level >= 41:  # SARTO: cadavere di un mob di livello minimo adepto
        from pachimud import objectives

        objectives.add(ch, "adept_skinned")
    corpse.state["level"] = 0  # type: ignore[attr-defined]
    try:
        item = ch.srv.object_manager.get_new_instance(hides.KINDS[kind][0])  # type: ignore[union-attr, attr-defined]
    except (ValueError, AttributeError):
        item = None  # l'oggetto non esiste nel mondo: non si ottiene niente
    if item is not None:
        names = {"hide": ch.t(f"skill:tan.hide.{hide}"), "kind": ch.t(f"skill:tan.kind.{kind}")}
        short = ch.t("skill:tan.object.short", **names)
        item.overrides.update(
            keywords=f"{kind} {hide} {short}", short_description=short,  # anche le parole del testo (es. `giacca`)
            long_description=ch.t("skill:tan.object.long", short=_article(short)),
        )
        if kind != "bag":
            item.overrides.update(armor_class=acapply, affects={"ARMOR": -acbonus})
        ch.inventory.append(item)
    ch.qrm(to_me="skill:tan.player.done", to_room="skill:tan.room.done",
           params={"object": corpse.short_description, "kind": ch.t(f"skill:tan.kind.{kind}")})  # type: ignore[attr-defined]
    set_wait(ch, violence_pulses(ch))


@command("disguise")
def disguise_cmd(character: Creature, *_: str) -> None:
    """Ti travesti: una volta al giorno, con la percentuale dell'abilita' i mob dimenticano chi sei (non ti cacciano piu' e non
    ti odiano piu'), e per un giorno i mob aggressivi ti ignorano una volta su due."""
    ch = character
    if ch.is_mob:  # un mob non ha abilita': nessun controllo sull'abilita', senza il tiro fallisce e l'effetto c'e' lo stesso
        return
    ch.message(ch.t("skill:disguise.player.try"))
    if DISGUISE in ch.affects:
        ch.message(ch.t("skill:disguise.errors.once"))
        return
    learned = _learned(ch, "disguise")
    if randint(1, 101) < learned:
        for mob in list(getattr(ch.srv.mob_manager, "mobs", {}).values()):  # type: ignore[union-attr, attr-defined]
            if mob.hunting is ch:
                mob.hunting = None
            if randint(1, 101) < learned:
                rem_hated(mob, ch)  # l'odio si dimentica davvero
    elif 0 < learned < 95 and randint(1, 101) > learned:
        ch.skill_percentages["disguise"] = learned + 1  # type: ignore[attr-defined]
    ch.affects[DISGUISE] = 24
