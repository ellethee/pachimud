"""I comandi psionici: mind, doorway, portal, summon, canibalize, flame, aura, great, blast, hypnotize, scry,
psinvis, adrenalize, meditate, shield, esp. Ogni testo e' nel YAML della skill (`skill:<id>.<chiave>`).

shortcut: niente piani astrali (come in `skill/travel.py`); `psinvis` e' il comando di "psionic invisibility"; in `blast` l'accecamento controlla la vittima e non chi attacca."""

from __future__ import annotations

from typing import TYPE_CHECKING

from random import randint
from typing import Any

from pachimud.character.character import Character
from pachimud.character.creature import Creature
from pachimud.character.enums import Position
from pachimud.character.classes.abilities import ability_level
from pachimud.character.saving import is_immortal, is_immortal_mob, max_level, saves_spell
from pachimud.command.equipment import condition
from pachimud.command.fight_skills import skill_param
from pachimud.command.consider import _hitroll
from pachimud.command.registry import command
from pachimud.fight.combat import can_fight, check_peaceful, damage, learn_from_mistake, set_fighting, set_wait, stop_fighting, update_pos, violence_pulses
from pachimud.fight.immunity import holds_immune, weapon_immunity
from pachimud.skill.casting import cast
from pachimud.skill.effects import _group_mates, apply_affect, run_effects
from pachimud.zone.room.enums import SectorType
from pachimud.common.helpers.numbers import is_uint
from pachimud.skill.travel import _find_world
from pachimud.common.helpers.target import get_character_target
from pachimud.skill.followers import _immune, circle_follow, stop_follower
from pachimud.config.balance import balance

if TYPE_CHECKING:
    from pachimud.skill.schema.loader_skill import LoaderSkill
    from pachimud.zone.room.room import Room

GROUP = "skills"


@command("mind")
def mind_cmd(character: Creature, *words: str) -> None:
    """Usa un potere psionico (`mind 'psychic crush' orco`): solo per gli psionici puri, senza parole e senza anti-magia."""

    cast(character, words, mode="mind")


def _say(ch: Creature, skill_id: str, key: str, **params: Any) -> None:
    ch.message(ch.t(f"skill:{skill_id}.{key}", **params))


def _room(ch: Creature, skill_id: str, key: str, **params: Any) -> None:
    ch.room.echo(f"skill:{skill_id}.{key}", exclude=[ch], actor=ch, player=ch.name, **params)


def _flags(room: Room) -> set[str]:
    return {f.upper() for f in getattr(room, "flags", ())}


def _level(ch: Creature) -> int:
    return ability_level(ch, "psionic")


def _gate(ch: Creature, sid: str, psi_only: bool = True, untrained: bool = True) -> int | None:
    """Le prime tre guardie di ogni abilita': serve la classe psionica (se `psi_only`), niente `feeblemind`, averla imparata.
    Ritorna la percentuale, o `None` se un controllo ha risposto."""
    if not isinstance(ch, Character) or not ch.player:
        return None
    if psi_only and not _level(ch) and not is_immortal(ch):
        _say(ch, sid, "no_psi")
    elif ch.is_affected("FEEBLEMIND"):
        _say(ch, sid, "feeble")
    elif untrained and not ch.skill_percentages.get(sid, 0):
        _say(ch, sid, "untrained")
    else:
        return ch.skill_percentages.get(sid, 0) if untrained else 100
    return None


def _need(ch: Creature, sid: str, key: str = "headache") -> bool:
    """Chi ha meno del `mana` dell'abilita' (e non e' immortale) riceve il messaggio `key`: ritorna se puo' proseguire."""
    if ch.mana_current < skill_param(ch, sid, "mana") and not is_immortal(ch):
        _say(ch, sid, key)
        return False
    return True


def _spend(ch: Creature, sid: str, key: str = "mana") -> None:
    """Toglie il mana indicato da `key` fra i `params` dell'abilita' (di norma `mana`, nei fallimenti `fail_mana`)."""
    ch.mana_current = max(0, ch.mana_current - skill_param(ch, sid, key))


def _wait(ch: Creature, sid: str, key: str = "wait") -> None:
    """Fa aspettare tanti round di violenza quanti dice `key` fra i `params` dell'abilita' (`wait` o `fail_wait`)."""
    set_wait(ch, violence_pulses(ch) * skill_param(ch, sid, key))


def _failed(ch: Creature, sid: str, learned: int, room: bool = True, **params: str) -> bool:
    """Il tiro di riuscita: se fallisce toglie `fail_mana`, avvisa, ci si allena e aspetta `fail_wait` round; ritorna se e' fallito."""
    if randint(1, 101) <= learned:
        return False
    _say(ch, sid, "fail")
    if room and (ch.room and "fail_room" in ch.srv.skill_manager.skills[sid].messages):
        _room(ch, sid, "fail_room", **params)
    _spend(ch, sid, "fail_mana")
    learn_from_mistake(ch, sid)
    _wait(ch, sid, "fail_wait")
    return True


def _world_target(ch: Creature, sid: str, words: tuple[str, ...]) -> Creature | None:

    target = _find_world(ch, words[0]) if words else None
    if target is None:
        _say(ch, sid, "nobody")
    return target


def _jump(ch: Creature, dest: Creature) -> None:
    ch.move_to_room(dest.room.vnum)


@command("doorway")
def doorway_cmd(character: Creature, *words: str) -> None:
    """Apre un portale verso una persona e lo attraversa (psionici)."""
    ch, sid = character, "doorway"
    if (learned := _gate(ch, sid)) is None or (target := _world_target(ch, sid, words)) is None:
        return
    rp = target.room
    if (max_level(target) > balance.levels.max_mortal or rp is None or rp.is_void or _flags(rp) & {"PRIVATE", "NO_SUMMON", "NO_MIND", "TUNNEL"}
            or "NO_SUMMON" in _flags(ch.room)):
        _say(ch, sid, "weak")
    elif getattr(ch.srv, "noportal", False):  # `SYS_NOPORTAL`
        _say(ch, sid, "fuzzy")
    elif _need(ch, sid) and not _failed(ch, sid, learned):
        _spend(ch, sid)
        _say(ch, sid, "ok")
        _room(ch, sid, "ok_room")
        _jump(ch, target)
        _room(ch, sid, "arrive")
        _wait(ch, sid)


@command("portal")
def psi_portal_cmd(character: Creature, *words: str) -> None:
    """Apre un portale verso una persona e vi porta il gruppo (psionici)."""
    ch, sid = character, "psi_portal"
    if (learned := _gate(ch, sid)) is None or (target := _world_target(ch, sid, words)) is None:
        return
    rp = target.room
    if max_level(target) > balance.levels.max_mortal or rp is None or rp.is_void or _flags(rp) & {"PRIVATE", "NO_SUMMON", "NO_MAGIC", "TUNNEL"}:
        _say(ch, sid, "weak")
    elif getattr(ch.srv, "noportal", False):  # `SYS_NOPORTAL`
        _say(ch, sid, "fuzzy")
    elif _need(ch, sid) and not _failed(ch, sid, learned):
        _spend(ch, sid)
        _say(ch, sid, "ok")
        _room(ch, sid, "ok_room")
        for mate in _group_mates(ch):
            if not mate.fighting and not mate.is_mob:
                _say(mate, sid, "through")
                _room(mate, sid, "through_room")
                _jump(mate, target)
                _room(mate, sid, "out_room")
        if not ch.following:
            _say(ch, sid, "leader")
        _jump(ch, target)
        _wait(ch, sid)


@command("summon")
def psi_summon_cmd(character: Creature, *words: str) -> None:
    """Porta qui una persona (psionici)."""
    ch, sid = character, "psi_summon"
    if (learned := _gate(ch, sid)) is None or (target := _world_target(ch, sid, words)) is None:
        return
    rp, here = target.room, ch.room
    if target is ch:
        _say(ch, sid, "self")
    elif rp is None or rp.is_void or _flags(rp) & {"PRIVATE", "NO_SUMMON", "NO_MAGIC"}:
        _say(ch, sid, "locate")
    elif getattr(ch.srv, "nosummon", False):  # evocazioni spente dagli dei
        _say(ch, sid, "mist")
    elif rp.sector_type in (SectorType.FLYING, SectorType.WATER_SWIM):
        _say(ch, sid, "focus")
    elif _flags(here) & {"PRIVATE", "NO_SUMMON", "NO_MAGIC", "TUNNEL"}:
        _say(ch, sid, "here_blocked")
    elif here.sector_type in (SectorType.FLYING, SectorType.WATER_SWIM):
        _say(ch, sid, "here_focus")
    elif max_level(target) > balance.levels.max_mortal or (target.is_mob and target.hit_points_max > ch.hit_points_current):
        _say(ch, sid, "strong")
    elif can_fight(ch, target) and saves_spell(target, "spell"):
        _say(ch, sid, "saved", target=target.name)
        _say(target, sid, "saved_victim", player=ch.name)
    elif _need(ch, sid):
        if learned < randint(1, 101) or target.fighting:
            _say(ch, sid, "fail")
            _room(ch, sid, "fail_room")
            _spend(ch, sid, "fail_mana")
            learn_from_mistake(ch, sid)
            _wait(ch, sid, "fail_wait")
            return
        _spend(ch, sid)
        if saves_spell(target, "spell") and target.is_mob:
            _say(ch, sid, "resists", target=target.name)
            return
        _say(ch, sid, "ok", target=target.name)
        weak = max_level(target) < max_level(ch) + 2 and target.is_mob
        if weak:
            _say(ch, sid, "reeling")
        target.room.echo(f"skill:{sid}.vanish", exclude=[target], player=target.name)
        if not target.is_mob:
            _say(target, sid, "victim", player=ch.name)
        _jump(target, ch)
        ch.room.echo(f"skill:{sid}.arrive", exclude=[ch, target], player=ch.name, target=target.name)
        if weak:
            ch.room.echo(f"skill:{sid}.stunned", target=target.name)
            target.position = Position.STUNNED
        _wait(ch, sid)


@command("canibalize")
def canibalize_cmd(character: Creature, number: str = "", *_: str) -> None:
    """Converte punti ferita in mana, al doppio (`canibalize <punti>`)."""
    ch, sid = character, "canibalize"
    if (learned := _gate(ch, sid)) is None:
        return
    if not is_uint(number):
        _say(ch, sid, "number")
        return
    hit_points = int(number)
    if not 1 <= hit_points <= 65535:
        _say(ch, sid, "invalid")
    elif ch.hit_points_current < hit_points + skill_param(ch, sid, "hp_margin"):
        _say(ch, sid, "stamina")
    elif ch.mana_current + hit_points * skill_param(ch, sid, "mana_per_hp") > ch.mana_max:
        _say(ch, sid, "too_much")
    elif learned < randint(1, 101):
        _say(ch, sid, "fail")
        _room(ch, sid, "fail_room")
        ch.hit_points_current -= hit_points
        update_pos(ch)
        learn_from_mistake(ch, sid)
        _wait(ch, sid, "fail_wait")
        if ch.is_dead:
            ch.die()
    else:
        _say(ch, sid, "ok")
        _room(ch, sid, "ok_room")
        ch.hit_points_current -= hit_points
        ch.mana_current += hit_points * skill_param(ch, sid, "mana_per_hp")
        update_pos(ch)
        _wait(ch, sid)
        if ch.is_dead:
            ch.die()


@command("flame")
def flame_cmd(character: Creature, *_: str) -> None:
    """Un'aura di fiamme (come `fireshield`, piu' lunga) intorno a te (psionici)."""
    ch, sid = character, "flame_shroud"
    if (learned := _gate(ch, sid)) is None:
        return
    if ch.is_affected("FIRESHIELD"):
        _say(ch, sid, "already")
    elif _need(ch, sid, "energy") and not _failed(ch, sid, learned):
        _say(ch, sid, "ok")
        _room(ch, sid, "ok_room")
        _spend(ch, sid)
        apply_affect(ch, "FIRESHIELD", _level(ch) // skill_param(ch, sid, "level_step") + skill_param(ch, sid, "duration"), {})
        _wait(ch, sid)


def _sight(ch: Creature, sid: str, spells: tuple[str, ...], blockers: tuple[str, ...]) -> None:
    """`aura` e `great`: se riesce lancia su se' stessi gli incantesimi `spells` al livello da psionico."""
    if (learned := _gate(ch, sid)) is None:
        return
    if any(ch.is_affected(b) for b in blockers):
        _say(ch, sid, "already")
    elif _need(ch, sid, "energy") and not _failed(ch, sid, learned):
        _spend(ch, sid)
        manager = ch.srv.skill_manager
        for name in spells:
            run_effects(manager.skills[name], ch, ch, _level(ch))
        if sid == "great_sight":
            _say(ch, sid, "ok")
        _wait(ch, sid)


@command("aura")
def aura_cmd(character: Creature, *_: str) -> None:
    """Vedi le aure (come `detect evil` e `detect magic`) (psionici)."""
    _sight(character, "aura_sight", ("detect_evil", "detect_magic"), ("DETECT_EVIL", "DETECT_MAGIC"))


@command("great")
def great_cmd(character: Creature, *_: str) -> None:
    """Vista potenziata: `detect invisible`, `sense life` e `true sight` insieme (psionici)."""
    _sight(character, "great_sight", ("detect_invisible", "sense_life", "true_sight"), ("DETECT_INVIS", "SENSE_LIFE", "TRUE_SIGHT"))


def _hit_roll(ch: Creature, victim: Creature, mod: int) -> None:
    """Effetto dell'assalto psionico: `mod` al colpire per `effect_ticks`, se il bonus al colpire (effetti e oggetti) e' sopra -50."""
    if _hitroll(victim) > -50:
        apply_affect(victim, "PSIONIC_BLAST", skill_param(ch, "psionic_blast", "effect_ticks"), {"hitroll": mod}, True)


@command("blast")
def blast_cmd(character: Creature, *words: str) -> None:
    """Esplosione di energia psionica contro un nemico: piu' forte coi livelli, puo' accecare, stordire o paralizzare (psionici)."""

    ch, sid = character, "psionic_blast"
    if _gate(ch, sid, untrained=False) is None or check_peaceful(ch):  # `check_peaceful` di do_blast
        return
    victim = ch.fighting or (get_character_target(ch, words[0]) if words else None)
    if victim is None:
        _say(ch, sid, "who")
    elif victim is ch:
        _say(ch, sid, "self")
    elif max_level(victim) >= balance.levels.low_immortal or is_immortal(victim):
        _say(ch, sid, "immortal")
    elif not can_fight(ch, victim):  # come `cast`: paralisi e accecamento non aggirano il divieto di PK (non basta fermare il danno)
        ch.message(ch.t("fight.no_pk"))
    elif not _need(ch, sid, "energy"):
        return
    elif randint(1, 101) > getattr(ch, "skill_percentages", {}).get(sid, 0):
        _spend(ch, sid, "fail_mana")
        _say(ch, sid, "fail")
        learn_from_mistake(ch, sid)
        _wait(ch, sid, "fail_wait")
    elif "NO_MIND" in _flags(ch.room) and not is_immortal(ch):
        ch.message(ch.t("skills.cast.errors.no_mind"))
    else:
        _blast(ch, victim, ch.srv.skill_manager.skills[sid])


def _blast(ch: Creature, victim: Creature, skill: LoaderSkill) -> None:
    """Il corpo di `blast`: la potenza dal livello da psionico (e un tiro contro il livello della vittima), poi danno ed effetti."""
    sid, level = skill.skill_id, _level(ch)
    _room(ch, sid, "blast_room", target=victim.name)
    _say(victim, sid, "blast_victim", player=ch.name)
    _say(ch, sid, "blast_you", target=victim.name)
    _spend(ch, sid)
    potency = (1 if level > 0 else 0) + (level > 1) + (level > 4) + (level > 7) + (level > 10) + 2 * (level > 20) + 2 * (level > 30) \
        + 2 * (level > 40) + 2 * (level > 49) + 2 * (level > 50)
    if max_level(ch) > 57:
        potency = 17
    if potency < 14 and randint(1, 50) < max_level(victim):
        potency -= 1
    blind = lambda: apply_affect(victim, "BLIND", skill_param(ch, sid, "effect_ticks"), {"hitroll": -4, "ac": 20}) if not victim.is_affected("BLIND") else None  # noqa: E731

    def stun() -> None:
        if victim.position > Position.STUNNED:
            victim.position = Position.STUNNED

    dam = (1, randint(1, 4), randint(2, 10), randint(3, 12), randint(4, 16), 20, 20, 35, 50, 70, 75, 100, 100, 150, 0, 0, 0, 0)[min(potency, 17)]
    if potency in (5, 7):
        blind()
    if potency in (7, 9, 11, 13, 14, 15, 16, 17):
        stun()
    if potency == 9:
        _hit_roll(ch, victim, -5)
    elif potency == 11:
        _hit_roll(ch, victim, -10)
    elif potency == 12:
        _hit_roll(ch, victim, -5)
    elif potency == 13 and not holds_immune(victim) and not victim.is_affected("PARALYSIS"):
        apply_affect(victim, "PARALYSIS", level, {}, True)
    elif potency >= 14:
        apply_affect(victim, "PARALYSIS", skill_param(ch, sid, "jelly_ticks"), {}, True)
        _say(victim, sid, "jelly_victim")
        _say(ch, sid, "jelly_you", target=victim.name)
    damage(ch, victim, dam, skill)
    if not victim.is_dead:
        _wait(ch, sid)


@command("hypnotize")
def hypnotize_cmd(character: Creature, *words: str) -> None:
    """Ipnotizza una creatura nella stanza: ti segue per `duration` tick (come un fascino)."""

    ch, sid = character, "hypnosis"
    if (learned := _gate(ch, sid, psi_only=False)) is None or check_peaceful(ch):  # `check_peaceful` di do_hypnosis
        return
    victim = get_character_target(ch, words[0]) if words else None
    if victim is None:
        _say(ch, sid, "nobody")
    elif victim is ch:
        _say(ch, sid, "self")
    elif is_immortal(victim):
        _say(ch, sid, "immortal")
    elif not can_fight(ch, victim):  # come `cast 'charm person'`: un giocatore non si ipnotizza senza PK
        ch.message(ch.t("fight.no_pk"))
    elif not _need(ch, sid, "rest"):
        _say(ch, sid, "rest")
    elif circle_follow(victim, ch):
        _say(ch, sid, "circle")
    elif victim.intelligence < skill_param(ch, sid, "min_intelligence"):
        _say(ch, sid, "stupid")
    elif not is_immortal(ch) and learned < randint(1, 101):
        _say(ch, sid, "fail")
        _room(ch, sid, "fail_room", target=victim.name)
        _spend(ch, sid, "fail_mana")
        learn_from_mistake(ch, sid)
        _wait(ch, sid, "fail_wait")
    elif max_level(victim) > max_level(ch) + skill_param(ch, sid, "level_margin"):
        _say(ch, sid, "headache")
        _spend(ch, sid, "fail_mana")
    elif (_immune(victim) or weapon_immunity(victim) >= 0 or is_immortal_mob(victim) or saves_spell(victim, "para")
          or (victim.is_affected("CHARM") and not ch.is_affected("CHARM"))):  # immunita' e mob immortali
        _say(ch, sid, "resist", target=victim.name)
        _spend(ch, sid)
        if victim.is_mob and victim.fighting is None:
            set_fighting(victim, ch)
    else:
        _spend(ch, sid)
        _room(ch, sid, "ok_room", target=victim.name)
        _say(ch, sid, "ok_you", target=victim.name)
        if not victim.is_mob:
            _say(victim, sid, "ok_victim", player=ch.name)
        for a, b in ((victim, None), (ch, victim)):
            if a.fighting is not None and (b is None or a.fighting is b):
                stop_fighting(a)
        if victim.following is not None:
            stop_follower(victim)
        victim.follow(ch)
        apply_affect(victim, "CHARM", skill_param(ch, sid, "duration"), {})
        _wait(ch, sid)


@command("scry")
def scry_cmd(character: Creature, *words: str) -> None:
    """Vedi la stanza di una persona lontana, senza spostarti (psionici)."""
    ch, sid = character, "scry"
    if (learned := _gate(ch, sid)) is None or (target := _world_target(ch, sid, words)) is None:
        return
    rp = target.room
    if is_immortal(target) or rp is None or rp.is_void or _flags(rp) & {"PRIVATE", "NO_MAGIC"}:
        _say(ch, sid, "weak")
    elif _need(ch, sid):
        if randint(1, 101) > learned:
            _say(ch, sid, "fail")
            _spend(ch, sid, "fail_mana")
            learn_from_mistake(ch, sid)
            _wait(ch, sid, "fail_wait")
            return
        _spend(ch, sid)
        ch.tell(ch.t(f"skill:{sid}.ok"), rp.show(ch))
        _wait(ch, sid)


@command("psinvis")
def psinvis_cmd(character: Creature, *_: str) -> None:
    """Psionic invisibility: diventi invisibile (come `invisibility`)."""
    ch, sid = character, "psi_invisibility"
    if (learned := _gate(ch, sid)) is None:
        return
    if not _need(ch, sid, "energy"):
        return
    if ch.is_affected("INVISIBLE"):
        _say(ch, sid, "already")
    elif not _failed(ch, sid, learned):
        _spend(ch, sid)
        run_effects(ch.srv.skill_manager.skills["invisible"], ch, ch, _level(ch))
        _wait(ch, sid)


@command("adrenalize")
def adrenalize_cmd(character: Creature, *words: str) -> None:
    """Carica di adrenalina una creatura nella stanza: piu' danno, meno precisione e difesa, per `duration` tick."""

    ch, sid = character, "adrenalize"
    if (learned := _gate(ch, sid)) is None:
        return
    target = get_character_target(ch, words[0]) if words else None
    if target is None:
        _say(ch, sid, "nobody")
    elif _need(ch, sid, "energy") and not _failed(ch, sid, learned, target=target.name):
        if target.is_affected("ADRENALIZE"):
            _say(ch, sid, "already")
            _spend(ch, sid)
            return
        strength = min(skill_param(ch, sid, "max_strength"), 1 + _level(ch) // skill_param(ch, sid, "level_step"))
        apply_affect(target, "ADRENALIZE", skill_param(ch, sid, "duration"), {"hitroll": -strength, "damroll": strength, "ac": 20})
        _spend(ch, sid)
        _say(ch, sid, "ok", target=target.name)
        ch.room.echo(f"skill:{sid}.ok_room", exclude=[ch, target], player=ch.name, target=target.name)
        _say(target, sid, "ok_victim", player=ch.name)


@command("meditate")
def meditate_cmd(character: Creature, *_: str) -> None:
    """Ti metti a riposare e svuoti la mente per `duration` tick, con 3 mana in piu' di recupero (a digiuno, assetato o
    ubriaco non si puo'); alla fine senti di aver meditato abbastanza."""
    ch, sid = character, "meditate"
    if (learned := _gate(ch, sid)) is None:
        return
    if learned < randint(1, 101):
        _say(ch, sid, "fail")
        learn_from_mistake(ch, sid)
    elif condition(ch, "hunger") == 0 or condition(ch, "thirst") == 0 or condition(ch, "drunk") > 0:
        _say(ch, sid, "needs")
    elif ch.is_affected("MEDITATE"):
        _say(ch, sid, "already")
    else:
        ch.position = Position.RESTING  # `POSITION_RESTING /* is meditating */`
        _say(ch, sid, "ok")
        _room(ch, sid, "ok_room")
        apply_affect(ch, "MEDITATE", skill_param(ch, sid, "duration"), {})


@command("shield")
def shield_cmd(character: Creature, *_: str) -> None:
    """Uno scudo psionico: migliora la CA di `ac_step` ogni `level_step` livelli, per tanti tick quanti sono i tuoi livelli."""
    ch, sid = character, "psi_shield"
    if (learned := _gate(ch, sid)) is None:
        return
    if _need(ch, sid, "energy"):
        if ch.is_affected("PSI_SHIELD"):
            _say(ch, sid, "already")
        elif not _failed(ch, sid, learned, room=False):
            _spend(ch, sid)
            _room(ch, sid, "ok_room")
            _say(ch, sid, "ok")
            steps = max_level(ch) // skill_param(ch, sid, "level_step")
            apply_affect(ch, "PSI_SHIELD", max_level(ch), {"ac": steps * -skill_param(ch, sid, "ac_step")})
            _wait(ch, sid)


@command("esp")
def esp_cmd(character: Creature, *_: str) -> None:
    """Apri la mente ai pensieri altrui per un `duration_divisor`-esimo del tuo livello in tick."""
    ch, sid = character, "esp"
    if (learned := _gate(ch, sid)) is None:
        return
    if _need(ch, sid, "energy"):
        if ch.is_affected("ESP"):
            _say(ch, sid, "already")
        elif not _failed(ch, sid, learned, room=False):
            _spend(ch, sid)
            _say(ch, sid, "ok")
            apply_affect(ch, "ESP", max_level(ch) // skill_param(ch, sid, "duration_divisor"), {})
