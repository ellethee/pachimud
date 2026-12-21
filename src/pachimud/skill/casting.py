"""Lanciare una magia: classe, posizione, bersaglio, mana, riuscita ed effetti."""

from __future__ import annotations

from collections.abc import Callable
from random import randint
from typing import TYPE_CHECKING, Any

from pachimud.character.enums import Position
from pachimud.hooks import spell_blocked
from pachimud.character.saving import is_immortal, is_immortal_mob
from pachimud.character.soundproof import apply_soundproof
from pachimud.common.helpers.target import get_character_target
from pachimud.config.balance import balance
from pachimud.fight.combat import attackers, can_fight, check_peaceful, learn_from_mistake, set_fighting, set_wait
from pachimud.skill.effects import run_effects, run_object_effects
from pachimud.character.classes.abilities import best_magic_class, classes_of, levels_with, only_ability
from pachimud.skill.handlers import CAST_REST, CAST_WORD, run_object_handler
from pachimud.skill.schema.loader_skill import LoaderSkill
from pachimud.skill.syllables import garble
from pachimud.skill.travel import _find_world
from pachimud.skill.memorize import forget, is_memorized, only_sorcerer
from pachimud.zone.room.flag_helpers import room_has_flag

if TYPE_CHECKING:
    from pachimud.skill.manager import SkillManager
    from pachimud.character.creature import Creature
    from pachimud.object.object import Object

_DENIED = {
    Position.DEAD: "dead", Position.MORTALLY_WOUNDED: "wounded", Position.INCAPACITATED: "wounded",
    Position.STUNNED: "stunned", Position.SLEEPING: "sleeping", Position.RESTING: "resting",
    Position.SITTING: "sitting", Position.FIGHTING: "fighting",
}


def cast_level(ch: Creature) -> int:
    """`GET_LEVEL(ch, BestMagicClass(ch))`."""
    levels = ch.levels  # la classe che decide e' quella col `cast_order` piu' basso (non la classe piu' alta)
    return levels[best] if (best := best_magic_class(ch)) else max(levels.values(), default=ch.level)


def spell_level(ch: Creature, skill: LoaderSkill) -> int:
    """Il livello minimo piu' basso tra le classi che `ch` ha (subito sopra i mortali se nessuna la conosce)."""
    return min((v for c, v in skill.levels.items() if c in ch.levels), default=balance.levels.max_mortal + 1)


def mana_cost(ch: Creature, skill: LoaderSkill) -> int:
    """`max(mana minimo, 100 / max(2, 2 + livello di lancio - livello della magia))`."""
    return max(skill.mana, 100 // max(2, 2 + cast_level(ch) - spell_level(ch, skill)))


def can_cast_class(ch: Creature, skill: LoaderSkill) -> bool:
    """Basta una classe che abbia il livello minimo (il controllo e' sul livello, non sull'abilita')."""
    return any(ch.levels.get(c, 0) >= v for c, v in skill.levels.items())


def find_spell(manager: SkillManager, words: tuple[str, ...]) -> tuple[LoaderSkill | None, tuple[str, ...]]:
    """La magia il cui nome inizia per le prime parole date (la piu' lunga che trova) e le parole che restano."""
    for n in range(len(words), 0, -1):
        text = " ".join(words[:n]).lower()
        spells = [s for s in manager.skills.values() if s.kind == "spell"]
        skill = next((s for s in spells if s.name.lower().startswith(text)), None) or next(
            (s for s in spells if any(n.startswith(text) for n in s.names())), None
        )
        if skill:
            return skill, words[n:]
    return None, words


def spell_fail_max(ch: Creature, skill: LoaderSkill) -> int:
    """101 di base, piu' il malus in combattimento e l'ubriachezza; un immortale non fallisce quasi mai."""
    learned = getattr(ch, "skill_percentages", {}).get(skill.skill_id, 0)
    if is_immortal(ch):
        return max(1, learned)
    fail = 101 + sum(m.get("spellfail", 0) for m in ch.affect_mods.values()) + max(0, getattr(ch, "drunk", 0)) * 10
    if attackers(ch) > 0:
        fail += skill.fail
    elif ch.fighting:
        fail += skill.fail // 2
    return fail


def _target(ch: Creature, skill: LoaderSkill, name: str) -> Creature | None:
    """Il bersaglio di `cast`: per nome (nella stanza) o, senza nome, quello di default secondo i `targets`."""
    t = set(skill.targets)
    if "IGNORE" in t or "OBJ_WORLD" in t:  # magie ad area o su una parola (`locate object`): nessun bersaglio
        return ch
    if name and "CHAR_WORLD" in t:  # `summon`, `portal`: chi e' in qualunque stanza del mondo

        found = _find_world(ch, name)
        if found is None:
            ch.message(ch.t("skills.cast.errors.nobody"))
        return found
    if name:
        if "SELF_ONLY" in t:
            return ch if ch.name.lower().startswith(name.lower()) else None
        found = get_character_target(ch, name)
        if found is None:
            ch.message(ch.t("skills.cast.errors.nobody"))
        elif found is not ch and found.fighting is not ch and ch.fighting is not found and attackers(found) >= 6:
            ch.message(ch.t("skills.cast.errors.too_much_fighting"))
            return None
        return found
    if "FIGHT_VICT" in t and ch.fighting:
        return ch.fighting
    if "FIGHT_SELF" in t and ch.fighting or "SELF_ONLY" in t:
        return ch
    ch.message(ch.t("skills.cast.errors.who"))
    return None


def _object_target(ch: Creature, skill: LoaderSkill, name: str) -> Object | None:
    """L'oggetto bersaglio (`OBJ_INV` nell'inventario, `OBJ_ROOM` nella stanza, `OBJ_EQUIP` tra quelli indossati) se `name` non e' una creatura qui."""
    wants = {"OBJ_INV", "OBJ_ROOM", "OBJ_EQUIP"} & set(skill.targets)
    if not name or not wants or get_character_target(ch, name) is not None:
        return None
    pools = [ch.inventory if "OBJ_INV" in wants else [], ch.room.objects_present if "OBJ_ROOM" in wants else [],
             list(ch.equipped.values()) if "OBJ_EQUIP" in wants else []]
    return next((o for pool in pools for o in pool if any(k.startswith(name.lower()) for k in o.keywords.lower().split())), None)


def say_spell(ch: Creature, skill: LoaderSkill) -> None:
    """`say_spell`: chi e' nella stanza sente le parole; solo chi e' della stessa razza ne legge il nome vero."""
    garbled = garble(skill.name)
    for other in ch.room.characters_present:
        if other is not ch and other.player:
            words = skill.name if other.race_id == ch.race_id else garbled
            other.message(other.t("skills.say_spell", player=ch.name, words=words))


def must_recall(ch: Creature, skill: LoaderSkill) -> bool:
    """Gli incantesimi del libro (classi con `spellbook`) si lanciano solo con `recall`. Qui: chi ha una di quelle classi e
    la magia e' sua; se un'altra classe del personaggio la lancia comunque (mago, chierico...) vale come `cast`.
    shortcut: si decide al lancio dalle classi, non alla pratica con un flag per magia; da rivedere con i flag per classe."""
    book = [c for c in levels_with(skill.levels, classes_of(ch), "spellbook") if ch.levels.get(c, 0) > 0]
    if not book:
        return False
    return not any(ch.levels.get(c, 0) >= v for c, v in skill.levels.items() if c not in book)


def _may_cast(ch: Creature, skill: LoaderSkill, mode: str, immortal: bool) -> bool:
    """I controlli di `cast` su posizione, silenzio, tipo di lancio (`cast`/`recall`/`mind`) e classe; avvisa e ritorna falso se nega."""

    if ch.position < Position[skill.min_position]:
        ch.message(ch.t(f"fight.denied.{_DENIED.get(ch.position, 'standing')}"))
        return False
    if mode != "mind" and apply_soundproof(ch):  # chi e' silenziato non lancia
        return False
    psi_only = bool(classes_of(ch)) and only_ability(ch, "psionic")  # solo classi psioniche: `mind`, non `cast`
    denied = None
    if mode == "mind" and not psi_only:
        denied = "not_psi"
    elif mode != "mind" and psi_only:
        denied = "use_mind"
    elif mode != "recall" and not immortal and (only_sorcerer(ch) or must_recall(ch, skill)):
        denied = "use_recall"
    elif not immortal and not can_cast_class(ch, skill):
        denied = "class"
    if denied is not None:
        ch.message(ch.t(f"skills.cast.errors.{denied}"))
    return denied is None


def _cast_target(ch: Creature, skill: LoaderSkill, word: str) -> tuple[Any, Creature] | None:
    """L'oggetto (o `None`) e il personaggio bersaglio della magia; `None` se il bersaglio non va bene (con l'avviso)."""
    obj = _object_target(ch, skill, word)
    target = ch if obj is not None else _target(ch, skill, word)
    if target is None:
        return None
    if obj is not None:
        return obj, target
    if is_immortal_mob(target):
        ch.message(ch.t("skills.cast.errors.immortal"))
        return None
    if skill.violent and target is not ch and not can_fight(ch, target):
        ch.message(ch.t("fight.no_pk"))
        return None
    if "SELF_NONO" in skill.targets and target is ch:
        ch.message(ch.t("skills.cast.errors.self_nono"))
        return None
    return None, target


def _concentrate(ch: Creature, skill: LoaderSkill, mode: str, immortal: bool, cost: int) -> bool:
    """Mana (o magia memorizzata), parole, attesa e tiro di riuscita; falso (con l'avviso) se manca il mana o la concentrazione salta."""

    if mode == "recall":
        if not is_memorized(ch, skill.skill_id):
            ch.message(ch.t("skills.cast.errors.not_memorized"))
            return False
    elif not immortal and (ch.mana_current < cost or ch.mana_current <= 0):
        ch.message(ch.t("skills.cast.errors.mana"))
        return False
    if mode != "mind":  # gli psionici non pronunciano parole
        say_spell(ch, skill)
    set_wait(ch, skill.beats)  # l'attesa c'e' anche se la concentrazione salta
    learned = getattr(ch, "skill_percentages", {}).get(skill.skill_id, 0)
    if not immortal and randint(1, spell_fail_max(ch, skill)) > learned and (mode != "recall" or randint(0, 3)):
        ch.message(ch.t("skills.cast.errors.concentration"))
        if mode == "recall":  # c'e' la possibilita' di dimenticarla
            if randint(1, 101) > learned:
                forget(ch, skill.skill_id)
        else:
            ch.mana_current = max(0, ch.mana_current - (cost >> 1))
        learn_from_mistake(ch, skill.skill_id)
        return False
    return True


def _start_fight_after_cast(ch: Creature, skill: LoaderSkill, target: Creature) -> None:
    """Un atto ostile fa iniziare il combattimento (se la magia non ha charmato il bersaglio ne' l'ha portato via: telekinesis,
    teleport)."""
    charmed = target.following is ch and target.is_affected("CHARM")  # il fascino ha appena fermato lo scontro
    if skill.violent and target is not ch and "IGNORE" not in skill.targets and not charmed and target.room is ch.room:
        for a, b in ((target, ch), (ch, target)):
            if not a.is_dead and a.fighting is None and a.position > Position.STUNNED and not b.is_dead:
                set_fighting(a, b)


def _room_forbids(ch: Creature, mode: str) -> bool:
    """La stanza non ammette questo lancio (`NO_MIND` per `mind`, `NO_MAGIC` per il resto); avvisa chi lancia e chi guarda.
    Niente mana speso, la copia memorizzata resta."""
    if mode == "mind":
        denied = "no_mind" if "NO_MIND" in {f.upper() for f in getattr(ch.room, "flags", ())} else None
    else:
        denied = "no_magic" if room_has_flag(ch.room, "NO_MAGIC") else None
    if denied is None:
        return False
    ch.message(ch.t(f"skills.cast.errors.{denied}"))
    ch.room.echo(f"skills.cast.room_{denied}", exclude=[ch], player=ch.name)
    return True


def cast(ch: Creature, words: tuple[str, ...], mode: str = "cast") -> None:
    """`cast '<magia>' [bersaglio]` (`mode`: `cast`, `recall` per gli stregoni, `mind` per gli psionici): i controlli
    in ordine, poi tiro di riuscita ed effetti."""
    manager = ch.srv.skill_manager
    if not words:
        ch.message(ch.t("skills.cast.errors.usage"))
        return
    skill, rest = find_spell(manager, words)
    if skill is None:
        ch.message(ch.t("skills.cast.errors.nothing"))
        return
    immortal = is_immortal(ch)
    if not _may_cast(ch, skill, mode, immortal):
        return
    if skill.violent and check_peaceful(ch, "skills.cast.errors.peaceful"):  # magie violente nelle stanze pacifiche
        return
    word = rest[0] if rest else ""
    picked = _cast_target(ch, skill, word)
    if picked is None:
        return
    obj, target = picked
    if obj is None and spell_blocked(skill, ch, target):  # prima di spendere mana; `run_effects` lo richiede per le altre strade
        return
    cost = mana_cost(ch, skill)
    if not _concentrate(ch, skill, mode, immortal, cost):
        return
    if target.is_dead:
        ch.message(ch.t("skills.cast.errors.dead"))
        return
    if not immortal and _room_forbids(ch, mode):
        return
    ch.message(ch.t("skills.cast.ok"))
    if mode == "recall":
        forget(ch, skill.skill_id)
    elif not immortal:
        ch.mana_current -= cost
    _cast_text(skill, "cast", ch)
    if obj is not None:
        run_object_effects(skill, ch, obj, cast_level(ch))
        return
    if "OBJ_WORLD" in skill.targets:  # `locate object`: la parola e' il bersaglio
        run_object_handler(skill, ch, word, cast_level(ch))
        return
    token, token_rest = CAST_WORD.set(word), CAST_REST.set(rest)
    try:
        run_effects(skill, ch, target, cast_level(ch))
    finally:
        CAST_WORD.reset(token)
        CAST_REST.reset(token_rest)
    _start_fight_after_cast(ch, skill, target)


def _cast_text(skill: LoaderSkill, key: str, ch: Creature) -> None:
    """I testi `cast.you` e `cast.room` della magia (chi lancia e chi guarda)."""
    if skill.message(f"{key}.you") is not None:
        ch.message(ch.t(f"skill:{skill.skill_id}.{key}.you"))
    if skill.message(f"{key}.room") is not None:
        ch.room.echo(f"skill:{skill.skill_id}.{key}.room", exclude=[ch], player=ch.name)


def _trigger_target(ch: Creature, skill: LoaderSkill, target_name: str, find: Callable[[str], Creature | None]) -> Creature | None:
    """Il bersaglio di `cast_for_trigger`, o `None` se la magia non puo' partire (posizione, bersagli non ammessi, immortale, niente PK)."""
    wanted = set(skill.targets)
    if ch.position < Position[skill.min_position] or not {"CHAR_ROOM", "FIGHT_VICT", "SELF_ONLY", "IGNORE"} & wanted or {"OBJ_WORLD", "CHAR_WORLD"} & wanted:
        return None
    target = find(target_name) if target_name else (ch.fighting if "FIGHT_VICT" in wanted and ch.fighting else None)
    if "IGNORE" in wanted or (target is None and not target_name and "SELF_ONLY" in wanted):  # magie ad area o su se' stessi: come `cast`
        target = ch
    if target is None or target.is_dead or is_immortal_mob(target) or (skill.violent and target is not ch and not can_fight(ch, target)):
        return None
    return target


def cast_for_trigger(ch: Creature, name: str, target_name: str, find: Callable[[str], Creature | None], silent: bool = False) -> bool:
    """`MPCAST` di MUDProg: un mob lancia la magia `name` senza classe, mana, lag, ne' tiro di riuscita (restano la posizione, i bersagli
    ammessi e i tiri salvezza degli effetti) al livello della sua classe migliore. `find` cerca il bersaglio per nome nella stanza.
    Ritorna se la magia e' partita; niente magie su oggetti o lontane. `silent` (`MPSCAST`): senza il "pronuncia le parole"."""
    skill, _rest = find_spell(ch.srv.skill_manager, tuple(name.split()))
    if skill is None:
        return False
    target = _trigger_target(ch, skill, target_name, find)
    if target is None:
        return False
    if not silent:
        say_spell(ch, skill)
    _cast_text(skill, "cast", ch)
    token, token_rest = CAST_WORD.set(target_name), CAST_REST.set((target_name,) if target_name else ())
    try:
        run_effects(skill, ch, target, cast_level(ch))
    finally:
        CAST_WORD.reset(token)
        CAST_REST.reset(token_rest)
    _start_fight_after_cast(ch, skill, target)  # come `cast`: non dopo un fascino, ne' se la magia ha portato via il bersaglio
    return True
