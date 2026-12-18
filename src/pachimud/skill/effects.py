"""Gli effetti delle magie descritti nei dati (`effects:` di `skills/*.yaml`): danno, cura, effetto temporaneo, veleno."""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

from pachimud.character.enums import Position
from pachimud.hooks import spell_blocked
from pachimud.character.preferences import is_on
from pachimud.character.saving import is_immortal, saves_spell
from pachimud.fight.combat import can_fight, damage, has_flag, hit_or_miss, stop_fighting, update_pos
from pachimud.fight.hatred import add_hated
from pachimud.fight.immunity import holds_immune
from pachimud.character.equipment import mods_mask
from pachimud.character.race.enums import FormFlags, ResistanceFlags
from pachimud.object.trap import apply_poison, cure_poison
from pachimud.skill.expr import evaluate
from pachimud.zone.room.flag_helpers import room_has_flag
from pachimud.skill.handlers import run_handler, run_object_handler
from pachimud.skill.schema.loader_skill import LoaderSkill
from random import randint
from pachimud.character.light import is_dark
from pachimud.weather.calendar import calendar

if TYPE_CHECKING:
    from pachimud.character.character import Character
    from pachimud.character.creature import Creature
    from pachimud.object.object import Object

DERIVED = ("ac", "hitroll", "damroll", "saving_", "spellfail", "immune", "susc", "m_immune", "poly_")
"""Modificatori che non cambiano un punteggio ma si leggono dagli effetti attivi (CA, tiro per colpire, tiri salvezza, bit
`immune`/`susc`/`m_immune`...)."""


def _derived(stat: str) -> bool:
    return stat.startswith(DERIVED)


def apply_affect(target: Creature, name: str, duration: int, mods: dict[str, int], join: bool = False) -> None:
    """L'effetto `name` dura `duration` tick e cambia `mods` (`ac`, `hitroll`,
    `saving_<tipo>` o un punteggio, es. `strength`); con `join` un effetto gia' attivo fa la media delle durate e somma i
    modificatori."""
    if name == "FLYING" and room_has_flag(target.room, "NO_FLY"):  # `NOVOLO`: qui non si vola
        target.message(target.t("commands.movement.move.no_fly.denied"))
        return
    if name == "HASTE" and not target.is_mob:
        target.trigger_vars["hasted"] = "1"  # DURO E PURO: ha ricevuto velocita' (persiste con il personaggio)
    old = target.affect_mods.get(name, {})
    if join and name in target.affects:
        duration = (duration + target.affects[name]) // 2
    applied = dict(old) if join else {}
    if not join and name in target.affects:
        revert_affect(target, name)
    for stat, value in mods.items():
        if not _derived(stat):  # un punteggio non scende sotto zero
            value = max(value, -getattr(target, stat))
            setattr(target, stat, getattr(target, stat) + value)
        applied[stat] = applied.get(stat, 0) + value
    target.affects[name] = duration
    target.affect_mods[name] = applied


def revert_affect(target: Creature, name: str) -> None:
    """Toglie l'effetto `name` e ridona i punteggi che aveva cambiato."""
    mods = target.affect_mods.pop(name, {})
    ratio = target.hit_points_current / max(1, target.hit_points_max)
    for stat, value in mods.items():
        if not _derived(stat):
            setattr(target, stat, getattr(target, stat) - value)
    if "poly_vnum" in mods:  # al ritorno (`polymorph self`): la vita resta in proporzione
        target.hit_points_current = min(target.hit_points_max, int(ratio * target.hit_points_max))
    elif "hit_points_max" in mods:  # es. fine di `growth`: la vita non resta sopra il nuovo massimo
        target.hit_points_current = min(target.hit_points_current, target.hit_points_max)
    target.affects.pop(name, None)


def heat_blind(who: Creature) -> None:
    """Il fuoco accieca per 1-4 tick chi ha l'infravisione in una stanza buia (non gli immortali, non chi
    ha la vista vera ne' chi e' gia' cieco): -4 al colpire."""

    if (who.is_affected("BLIND") or is_immortal(who) or who.is_affected("TRUE_SIGHT") or not who.is_affected("INFRARED")
            or not is_dark(who.room)):
        return
    who.message(who.t("magic.heat_blind"))
    apply_affect(who, "BLIND", randint(1, 4), {"hitroll": -4})


def _area(caster: Creature) -> list[Creature]:
    """Chi subisce una magia ad area: tutti nella stanza tranne chi lancia, gli immortali e il suo gruppo."""
    return [c for c in caster.room.characters_present if c is not caster and not is_immortal(c) and can_fight(caster, c)
            and not (c.grouped and caster.grouped and c in (*caster.followers, caster.following))]


def _group_mates(caster: Creature) -> list[Creature]:
    """Chi, nella stanza, e' del gruppo di chi lancia (non subisce le magie ad area)."""
    return [c for c in caster.room.characters_present if c is not caster and not is_immortal(c)
            and c.grouped and caster.grouped and c in (*caster.followers, caster.following)]


Resisted = Callable[[dict, "Creature"], bool]
"""Il tiro salvezza di un effetto per un bersaglio (memorizzato: lo stesso tipo si tira una volta sola per magia)."""


def _blocks_effect(skill: LoaderSkill, effect: dict, caster: Creature, target: Creature) -> bool:
    """I controlli che fermano tutta la magia prima di un effetto (gia' attivo, solo giocatori, immune a `hold`, `MINDBLANK`):
    avvisa chi serve e ritorna vero se la magia si ferma qui."""
    if any(target.is_affected(n) for n in effect.get("unless_affected", ())):
        # l'effetto c'e' gia' (o ce n'e' uno che lo esclude); `already_to: target` avvisa lui
        _tell(skill, "already", target if effect.get("already_to") == "target" else caster)
        return True
    if effect.get("players_only") and target.is_mob:  # "It doesn't seem to work"
        _tell(skill, "no_effect", caster)
        return True
    if effect.get("hold_immune") and holds_immune(target):  # `IS_IMMUNE(victim, IMM_HOLD)`: haste e slow
        caster.qrm(to_me=f"skill:{skill.skill_id}.ignore.you", to_target=(target, f"skill:{skill.skill_id}.ignore.victim"))
        return True
    if (guard := effect.get("shielded_by")) and target.is_affected(guard) and saves_spell(target, "spell"):
        return True  # chi ha `MINDBLANK` e supera il tiro salvezza non viene toccato
    return False


def _fx_damage(skill: LoaderSkill, effect: dict, caster: Creature, target: Creature, level: int, resisted: Resisted) -> None:
    """Effetto `damage`: su un bersaglio o (`area`) su tutta la stanza tranne il gruppo."""
    if effect.get("area"):
        for mate in _group_mates(caster):
            _tell(skill, "avoid", mate)
            if effect.get("heat_blind"):
                heat_blind(mate)
    for victim in _area(caster) if effect.get("area") else [target]:
        if victim.is_dead:
            continue
        if effect.get("heat_blind"):
            heat_blind(victim)
        if effect.get("announce"):  # es. `mind burn`: "Vieni bruciato dalle fiamme ardenti!"
            _tell(skill, effect["announce"], victim)
        dam = evaluate(effect["amount"], level=level)
        if effect.get("heal_dying") and victim.hit_points_current < -4 and _living_humanoid(victim):
            victim.hit_points_current += dam  # su un morente umanoide cura invece di ferire
            update_pos(victim)
            _room(skill, "heal_dying.room", caster, victim)
            continue
        if effect.get("to_hit") and not hit_or_miss(caster, victim):
            dam = 0
        elif resisted(effect, victim):
            dam = 0 if effect.get("annul") else dam >> 1
        damage(caster, victim, dam, skill)


def _fx_heal(skill: LoaderSkill, effect: dict, caster: Creature, target: Creature, level: int, resisted: Resisted) -> None:
    """Effetto `heal`: punti ferita fino al massimo (con `max_minus` se lo raggiunge)."""
    limit = target.hit_points_max
    new = target.hit_points_current + evaluate(effect["amount"], level=level)
    if "max_minus" in effect and new >= limit:
        new = limit - evaluate(effect["max_minus"], level=level)
    healed = min(limit, new) - target.hit_points_current
    target.hit_points_current = min(limit, new)
    update_pos(target)
    if healed > 0 and target.fighting is not None and target in _group_mates(caster):  # CERUSICO
        from pachimud import objectives

        objectives.add(caster, "group_healed_in_combat", healed)
    _tell(skill, "heal", target)


def _fx_affect(skill: LoaderSkill, effect: dict, caster: Creature, target: Creature, level: int, resisted: Resisted) -> None:
    """Effetto `affect`: modificatori temporanei (annullati dal tiro salvezza salvo `annul: false`)."""
    _affect(skill, effect, caster, target, level, resisted(effect, target) and bool(effect.get("annul", True)))


def _fx_restore(skill: LoaderSkill, effect: dict, caster: Creature, target: Creature, level: int, resisted: Resisted) -> None:
    """Effetto `restore`: sale fino al massimo."""
    stat, limit = {"mana": ("mana_current", "mana_max"), "move": ("move_current", "move_max")}[effect["stat"]]
    setattr(target, stat, min(getattr(target, limit), getattr(target, stat) + evaluate(effect["amount"], level=level)))
    _tell(skill, "target", target)


def _fx_rejuvenate(skill: LoaderSkill, effect: dict, caster: Creature, target: Creature, level: int, resisted: Resisted) -> None:
    """Effetto `rejuvenate`: toglie `years` anni all'eta' del personaggio (mai sotto `balance.character.start_age`); i mob non hanno eta'."""
    from pachimud import objectives

    if target.is_mob:
        return
    ch: Character = target  # type: ignore[assignment]
    cut = min(evaluate(effect["years"], level=level) * calendar.secs_per_year, ch.age_played)
    if cut <= 0:
        _tell(skill, "already", target)
        return
    ch.rejuvenated_seconds += cut
    _tell(skill, "target", target)
    objectives.add(caster, "rejuvenated")


def _fx_summon(skill: LoaderSkill, effect: dict, caster: Creature, target: Creature, level: int, resisted: Resisted) -> None:
    """Effetto `summon`."""
    from pachimud.skill.summoning import summon

    summon(skill, effect, caster, level)


def _fx_charm(skill: LoaderSkill, effect: dict, caster: Creature, target: Creature, level: int, resisted: Resisted) -> None:
    """Effetto `charm` (persona, animali...)."""
    from pachimud.skill.followers import animal_friendship, charm

    if effect.get("kind") == "animal_friendship":
        animal_friendship(skill, caster, target, level)
    else:
        charm(skill, caster, target, level, effect.get("kind", "person"))


def _fx_poison(skill: LoaderSkill, effect: dict, caster: Creature, target: Creature, level: int, resisted: Resisted) -> None:
    """Effetto `poison`: immunita', tiro salvezza, veleno mortale dei mob `DEADLY`, altrimenti avvelenamento."""
    if mods_mask(target, "m_immune") & ResistanceFlags.POISON:  # immunita' al veleno
        target.message(target.t("magic.poison_immune"))
    elif resisted(effect, target):
        _tell(skill, "resisted", target)
    elif caster.is_mob and has_flag(caster, "DEADLY"):  # il veleno di un mob mortale uccide
        target.message(target.t("magic.deadly_poison"))
        add_hated(target, caster)  # il mob ricorda chi l'ha avvelenato, poi `damage(victim, victim, ...)`: nessuno uccide
        damage(target, target, max(10, target.hit_points_current * 2), skill)
    else:
        apply_poison(target, evaluate(effect["duration"], level=level))
        _tell(skill, "target", target)


def _fx_remove_affect(skill: LoaderSkill, effect: dict, caster: Creature, target: Creature, level: int, resisted: Resisted) -> None:
    """Effetto `remove_affect`: toglie gli effetti nominati (cure blind, remove paralysis...)."""
    removed = [n for n in effect["names"] if n in target.affects]
    for name in removed:
        revert_affect(target, name)
    if removed:
        if "PARALYSIS" in removed:
            update_pos(target)  # non e' piu' stordito dalla paralisi
        _tell(skill, "target", target)
        _room(skill, "room", caster, target)
    if effect.get("alignment") and not caster.is_mob and not target.is_mob and not is_immortal(caster):
        caster.alignment += effect["alignment"]  # `GET_ALIGNMENT(ch) += n` tra giocatori


def _fx_cure_poison(skill: LoaderSkill, effect: dict, caster: Creature, target: Creature, level: int, resisted: Resisted) -> None:
    """Effetto `cure_poison`."""
    if cure_poison(target):
        _tell(skill, "target", target)
        _room(skill, "room", caster, target)


_EFFECTS: dict[str, Callable[[LoaderSkill, dict, Creature, Creature, int, Resisted], None]] = {
    "damage": _fx_damage, "heal": _fx_heal, "affect": _fx_affect, "restore": _fx_restore, "rejuvenate": _fx_rejuvenate, "summon": _fx_summon,
    "charm": _fx_charm, "poison": _fx_poison, "remove_affect": _fx_remove_affect, "cure_poison": _fx_cure_poison,
}
"""Gli effetti dei dati; `object_flag`/`object_flags`/`object_unflags` valgono solo per un oggetto bersaglio (`run_object_effects`)."""


def run_effects(skill: LoaderSkill, caster: Creature, target: Creature, level: int) -> None:
    """Esegue gli effetti della magia nell'ordine dei dati. Un effetto con `save` e' dimezzato (danno), annullato
    (`annul: true`, danno o altri) se il bersaglio supera il tiro salvezza di quel tipo."""
    if spell_blocked(skill, caster, target):
        return
    saved: dict[tuple[int, str], bool] = {}

    def resisted(effect: dict, who: Creature) -> bool:
        save = effect.get("save")
        if not save:
            return False
        key = (id(who), save)
        if key not in saved:
            saved[key] = saves_spell(who, save)
        return saved[key]

    for effect in skill.effects:
        if target.is_dead:
            break
        if _blocks_effect(skill, effect, caster, target):
            return
        if (handler := _EFFECTS.get(effect["type"])) is not None:
            handler(skill, effect, caster, target, level, resisted)
    run_handler(skill, caster, target, level)


def _obj_flag(skill: LoaderSkill, effect: dict, caster: Creature, obj: Object, level: int) -> None:
    """`object_flag`: mette `flag` se il livello per `weight_factor` supera il peso, chi lancia non combatte e manca `unless`."""
    flag, blocked = effect["flag"].upper(), {f.upper() for f in obj.extra_flags}
    if (level * effect.get("weight_factor", 1) > obj.weight and not caster.fighting
            and effect.get("unless", "").upper() not in blocked):
        if flag not in blocked:
            obj.state.setdefault("extra_flags", []).append(flag)
        _tell(skill, "object", caster, object=obj.short_description)


def _obj_flags(skill: LoaderSkill, effect: dict, caster: Creature, obj: Object, level: int) -> None:
    """`object_flags`: mette sempre tutti i `flags` e con `weapon_die` cambia la taglia dei dadi di un'arma."""
    obj.state["removed_flags"] = [f for f in obj.state.get("removed_flags", []) if f.upper() not in effect["flags"]]
    have = {f.upper() for f in obj.extra_flags}
    obj.state.setdefault("extra_flags", []).extend(f for f in effect["flags"] if f not in have)
    if effect.get("weapon_die") and obj.proto.object_type == "WEAPON":
        obj.overrides["die_size"] = max(1, obj.weapon_dice[1] + effect["weapon_die"])
    _tell(skill, "object", caster, object=obj.short_description)


def _obj_unflags(skill: LoaderSkill, effect: dict, caster: Creature, obj: Object, level: int) -> None:
    """`object_unflags`: toglie i `flags`."""
    gone = {f.upper() for f in effect["flags"]}
    if gone & {f.upper() for f in obj.extra_flags}:
        obj.state["extra_flags"] = [f for f in obj.state.get("extra_flags", []) if f.upper() not in gone]
        obj.state["removed_flags"] = [*obj.state.get("removed_flags", []), *gone]
        _tell(skill, "object", caster, object=obj.short_description)


_OBJECT_EFFECTS: dict[str, Callable[[LoaderSkill, dict, Creature, Object, int], None]] = {
    "object_flag": _obj_flag, "object_flags": _obj_flags, "object_unflags": _obj_unflags,
}
"""Gli effetti che valgono per un oggetto bersaglio."""


def run_object_effects(skill: LoaderSkill, caster: Creature, obj: Object, level: int) -> None:
    """Gli effetti di una magia lanciata su un oggetto: `object_flag` mette `flag` all'istanza se il livello di lancio per
    `weight_factor` supera il suo peso, chi lancia non combatte e l'oggetto non ha `unless`;
    `object_flags` mette sempre tutti i `flags` (es. `ANTI_GOOD` e `NODROP`) e con `weapon_die` cambia la
    taglia dei dadi di un'arma; `object_unflags` toglie i `flags` (es. `NODROP`)."""
    run_object_handler(skill, caster, obj, level)
    for effect in skill.effects:
        if (handler := _OBJECT_EFFECTS.get(effect["type"])) is not None:
            handler(skill, effect, caster, obj, level)


def _living_humanoid(who: Creature) -> bool:
    """Umanoide e non morto vivente: la forma della razza ha `HUMANOID` e non `UNDEAD`."""
    race = who.race_def
    if race is None:  # un mob senza razza e' un umano (come per i personaggi con una razza sconosciuta)
        return True
    form = getattr(race, "form", None) or 0
    if isinstance(form, int):  # le razze caricate dai dati hanno `FormFlags`; i test passano un elenco di nomi
        return form & FormFlags.HUMANOID == FormFlags.HUMANOID and not form & FormFlags.UNDEAD  # HUMANOID e' una somma di bit
    names = {f.upper() for f in form}
    return "HUMANOID" in names and "UNDEAD" not in names


def _tell(skill: LoaderSkill, key: str, who: Creature, **params: str) -> None:
    """Manda a `who` il testo `key` della magia, se ce l'ha (nella sua lingua)."""
    if skill.message(key) is not None:
        who.message(who.t(f"skill:{skill.skill_id}.{key}", **params))


def _room(skill: LoaderSkill, key: str, caster: Creature, target: Creature) -> None:
    """Il testo `key` per chi e' nella stanza (non per chi lancia ne' per il bersaglio)."""
    if skill.message(key) is not None:
        caster.room.echo(f"skill:{skill.skill_id}.{key}", exclude=[caster, target], player=caster.name, target=target.name,
                         target_gender=target.gender)


def _affect(skill: LoaderSkill, effect: dict, caster: Creature, target: Creature, level: int, resisted: bool) -> None:
    """Un effetto temporaneo: `apply` dei modificatori, `duration` in tick, `join` per sommare a uno gia' attivo,
    `not_fighting` (non vale in combattimento), `position` (porta il bersaglio in quella posizione)."""
    name: str = effect["name"]
    if resisted:
        _tell(skill, "resisted", target)
        return
    if name == "HASTE" and target is not caster and is_on(target, "novelocita"):  # `imposto novelocita si`
        caster.message(caster.t("commands.misc.set.refuses_haste", target=target.name))
        return
    if (target.is_affected(name) and not effect.get("join")) or (effect.get("not_fighting") and target.fighting):
        caster.message(caster.t("skills.nothing_happens"))
        return
    mods = {k: sum(int(ResistanceFlags[n]) for n in str(v).split("|")) if k in ("immune", "susc", "m_immune")
            else evaluate(v, level=level, strength=target.strength) for k, v in effect.get("apply", {}).items()}
    apply_affect(target, name, evaluate(effect["duration"], level=level), mods, bool(effect.get("join")))
    if effect.get("position") and target.position > Position[effect["position"]]:
        target.position = Position[effect["position"]]
        if target.fighting:
            stop_fighting(target)
            target.position = Position[effect["position"]]
    if effect.get("alignment") and not caster.is_mob and not target.is_mob and not is_immortal(caster):
        caster.alignment += effect["alignment"]  # es. `curse`: -2 tra giocatori
    if caster is not target:
        _tell(skill, "caster", caster, target=target.name)
    _tell(skill, "target", target)
    _room(skill, "room", caster, target)
