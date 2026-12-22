"""Combattimento: tiro per colpire, danno, posizione, round, aggressivita' e fuga.

`AbilityTables` da' i bonus di Forza e Destrezza. Attacchi multipli, doppia arma, haste/slow,
assist/rescue, resistenze (`fight/immunity.py`) e messaggi per tipo di arma (`fight/messages.py`) ci sono."""

from __future__ import annotations

import logging
import time
from collections.abc import Iterator
from random import choice, randint
from typing import TYPE_CHECKING

from pachimud.character.classes.abilities import ability_level, classes_of, defined_classes, has_ability, levels_with
from pachimud.character.ability_tables import AbilityTables
from pachimud.character.creature import is_mob, is_player
from pachimud.character.enums import Position
from pachimud.character.progression import band_value, progression_of
from pachimud.character.preferences import flees_now
from pachimud.character.riding import fall_off, ride_check
from pachimud.character.equipment import ARMOR_FACTOR, equip_bonus, unequip
from pachimud.config.balance import balance
from pachimud.fight import messages
from pachimud.fight.nodeath import saved_by_room
from pachimud.skill.memorize import interrupt_study
from pachimud.fight.immunity import attack_element, pre_proc_dam, weapon_check
from pachimud.character.saving import is_immortal, is_immortal_mob, max_level
from pachimud.common.helpers.dice import parse_dice, roll
from pachimud.object.enums import ObjectWearPosition
from pachimud.zone.room.flag_helpers import room_has_flag
from pachimud.zone.room.enums import Direction, DoorFlag
from pachimud.hooks import pvp_error
from pachimud.trigger import engine
from pachimud.fight.hatred import add_hated
from pachimud.quest import missions, state
from pachimud import objectives
from pachimud.character.leveling import drop_level
from pachimud.character.leveling import change_class
from pachimud.fight.ranged import charge_tick
from pachimud.fight.hatred import hatred_tick
import asyncio
from pachimud.character.race.kinds import is_kind

log = logging.getLogger(__name__)

if TYPE_CHECKING:
    from pachimud.server.pachimud_server import PachimudServer
    from pachimud.character.creature import Creature
    from pachimud.mob.mob import Mob
    from pachimud.object.object import Object
    from pachimud.skill.schema.loader_skill import LoaderSkill
    from pachimud.zone.room.room import Exit

_ARMOR_FACTOR = ARMOR_FACTOR
"""Il corpo conta 3 volte il valore dell'armatura, testa e gambe 2, ogni altro punto 1."""


def everyone(srv: PachimudServer) -> list[Creature]:
    """Tutte le creature in gioco: mob, giocatori connessi e link dead."""
    pcs = [p.character for p in getattr(srv, "pcs", {}).values() if getattr(p, "character", None)]
    return [*getattr(srv, "mobs", {}).values(), *pcs, *(c for c, _ in getattr(srv, "linkdead", {}).values())]


def tables(ch: Creature) -> AbilityTables:
    """Le tabelle di Forza e Destrezza del mondo (azzerate se la creatura e' fuori dal gioco, come nei test)."""
    return getattr(ch.srv, "ability_tables", None) or AbilityTables()


def form_proto(ch: Creature):  # noqa: ANN201 - `LoaderMob | None`
    """Il mob di cui `ch` ha la forma (`polymorph self`), o `None`; import tardivo: `skill` importa questo modulo."""
    from pachimud.skill.polymorph import form_proto as proto  # in funzione: rompe un ciclo di import

    return proto(ch)


def awake(ch: Creature) -> bool:
    """Sopra `SLEEPING`."""
    return ch.position > Position.SLEEPING


def has_flag(ch: Creature, flag: str) -> bool:
    """Il mob ha il flag `flag` (nei YAML sono minuscoli, es. `aggressive`, `stay-zone`)."""
    return any(f.upper().replace("-", "_") == flag for f in getattr(ch, "flags", ()))


def ave_level(ch: Creature) -> int:
    """Livello piu' alto + meta' del secondo + un terzo del terzo."""
    levels = sorted(ch.levels.values(), reverse=True) or [ch.level]
    return levels[0] + (levels[1] // 2 if len(levels) > 1 else 0) + (levels[2] // 3 if len(levels) > 2 else 0)


def update_pos(ch: Creature) -> None:
    """La posizione segue i punti ferita (da zero in giu' stordito, poi incapace, moribondo e morto secondo
    `balance.combat.hit_points`); chi torna sopra 0 si rialza in piedi."""
    hp = ch.hit_points_current
    limits = balance.combat.hit_points
    if hp > 0:
        if ch.position <= Position.STUNNED and not ch.is_affected("PARALYSIS"):  # un paralizzato resta stordito
            ch.position = Position.STANDING
    elif hp <= limits.dead:
        ch.position = Position.DEAD
    elif hp <= limits.mortally_wounded:
        ch.position = Position.MORTALLY_WOUNDED
    elif hp <= limits.incapacitated:
        ch.position = Position.INCAPACITATED
    else:
        ch.position = Position.STUNNED


def set_fighting(ch: Creature, victim: Creature) -> None:
    """`set_fighting`: `ch` combatte `victim` (si sveglia); non fa nulla se sta gia' combattendo."""
    if ch.fighting is None:
        interrupt_study(ch)  # combattere interrompe studio e meditazione
        ch.fighting = victim
        ch.position = Position.FIGHTING


def stop_fighting(ch: Creature) -> None:
    """`stop_fighting`: `ch` non combatte piu' e torna in piedi (e la furia del berserk passa)."""
    if ch.affects.pop("BERSERK", None) is not None:
        ch.qrm(to_me="skill:berserk.player.calm", to_room="skill:berserk.room.calm")
    ch.fighting = None
    if ch.position == Position.FIGHTING:
        ch.position = getattr(ch, "default_position", Position.STANDING) if ch.is_mob else Position.STANDING
    update_pos(ch)


def check_peaceful(ch: Creature, key: str | None = "fight.skill.peaceful") -> bool:
    """`ch` e' in una stanza `PEACEFUL` (vale per tutti, anche gli immortali); se si', riceve
    il testo `key` (nessuno con `None`)."""
    if not room_has_flag(ch.room, "PEACEFUL"):
        return False
    if key:
        ch.message(ch.t(key))
    return True


def stop_all_fighting_with(ch: Creature) -> None:
    """Chiunque stesse combattendo `ch` smette."""
    if ch.srv is None:
        return
    for other in everyone(ch.srv):
        if other.fighting is ch:
            stop_fighting(other)


def thac0(ch: Creature, victim: Creature | None = None) -> int:
    """Per un giocatore il migliore tra le sue classi al livello che ha in ognuna, per un mob quello del
    prototipo; meno il bonus di Forza. Un malvagio che colpisce chi ha `protection from evil` ha 4 in piu'."""
    defs = getattr(ch, "class_defs", None)
    if ch.is_mob or not defs:
        base = ch.thac0 if is_mob(ch) else 20
    else:
        base = min(
            (d.thac0[min(ch.levels[cid], len(d.thac0) - 1)] for cid, d in defs.items() if d.thac0 and cid in ch.levels),
            default=20,
        )
    if victim is not None and victim.is_affected("PROTECT_EVIL") and ch.alignment <= balance.alignment.evil:
        base += 4
    if ch.is_affected("BERSERK"):  # `berserkthaco`: la furia toglie precisione
        base += band_value(progression_of(ch).berserk_thac0, max_level(ch))
    return base - (tables(ch).tohit(ch.strength) if ch.strength else 0) - sum(m.get("hitroll", 0) for m in ch.affect_mods.values()) - equip_bonus(ch, "HITROLL", "HITNDAM")


def armor_class(ch: Creature) -> int:
    """Un mob ha la CA del prototipo (nei file e' in decine: si moltiplica per 10), un
    giocatore parte da 100 e ogni armatura indossata la abbassa."""
    spells = sum(m.get("ac", 0) for m in ch.affect_mods.values()) + equip_bonus(ch, "ARMOR", "AC")  # es. `armor`: -20
    if is_mob(ch):
        return ch.armor_class * 10 + spells
    return spells + 100 - sum(
        _ARMOR_FACTOR.get(pos, 1) * obj.armor_class for pos, obj in ch.equipped.items() if obj.proto.object_type == "ARMOR"
    )


def hit_or_miss(ch: Creature, victim: Creature, hitroll: int = 0) -> bool:
    """Il 20 colpisce sempre e l'1 manca sempre (se la vittima e' sveglia), altrimenti si colpisce se
    `thac0 - d20 <= CA` (la CA va da -10 a 10 dopo la Destrezza)."""
    d = randint(1, 20)
    ac = armor_class(victim)
    if awake(victim) and victim.dexterity:
        ac += tables(victim).defensive(victim.dexterity)  # la tabella e' negativa per chi e' agile: abbassa la CA
    ac = max(-10, int(ac / 10))
    return not (d < 20 and awake(victim) and (d == 1 or thac0(ch, victim) - hitroll - d > ac))


def weapon_damage(ch: Creature, victim: Creature, weapon: Object | None, multiplier: int = 1) -> int:
    """Bonus di Forza, poi i dadi dell'arma, o quelli del mob, o 0-2 a mani nude; raddoppia (o piu')
    contro chi e' seduto, a riposo, dorme o e' a terra. Almeno 1."""
    dam = (tables(ch).todam(ch.strength) if ch.strength else 0) + equip_bonus(ch, "DAMROLL", "HITNDAM") + sum(
        m.get("damroll", 0) for m in ch.affect_mods.values())
    form = form_proto(ch)
    if form is not None:  # `polymorph self`: i dadi del mob, le armi che porta non contano
        dam += roll(*parse_dice(form.damage_dice))
    elif weapon is not None:
        count, size = weapon.weapon_dice
        dam += roll(count, size) if size > 0 else 1
    elif is_mob(ch):
        dam += roll(ch.damage_dice_count, ch.damage_die_size, ch.damage_bonus)
    else:
        dam += randint(0, 2)
    if victim.position < Position.FIGHTING:
        dam *= 1 + (7 - victim.position) // 3
    return max(1, dam * multiplier)


def can_fight(ch: Creature, victim: Creature) -> bool:
    """Contro un mob si, tranne con `nokill` acceso (`SYS_NOKILL`); due giocatori solo se tutti e due
    hanno `racewar` (`RACE_WAR`, lo da' un immortale) o se la configurazione `pvp` lo consente (estensione)."""
    if not is_player(ch) or not is_player(victim):
        return True
    if getattr(ch.srv, "nokill", False):
        return False

    if ch.player and victim.player and pvp_error(ch, victim) is None:  # arena o sfida iniziata (`pvp_error` ignora chi non ha un client)
        return True
    both = "racewar" in ch.preferences and "racewar" in victim.preferences
    return both or bool(getattr(getattr(ch.srv, "cfg", None), "pvp", False))


def hit(ch: Creature, victim: Creature, hitroll: int = 0, multiplier: int = 1, weapon: Object | None = None) -> None:
    """`hit`: un attacco di `ch` a `victim` (se manca, danno 0); `hitroll` e `multiplier` per le abilita' (`backstab`). In una stanza
    `PEACEFUL` `ch` smette di combattere e non colpisce."""
    if ch.is_dead or victim.is_dead:
        return
    if room_has_flag(ch.room, "PEACEFUL"):  # prima di ogni altro controllo
        log.info("hit() in una stanza PEACEFUL: %s contro %s", ch.name, victim.name)
        stop_fighting(ch)
        return
    if ch.room is not victim.room or ch is victim:
        return
    if not can_fight(ch, victim):
        ch.message(ch.t("fight.no_pk"))
        return
    if ch.mounted_on is not None and not ride_check(ch, -5):  # in sella o sotto un cavaliere si puo' cadere
        fall_off(ch, ch.mounted_on)
        return
    if ch.ridden_by is not None and not ride_check(ch.ridden_by, -10):
        fall_off(ch.ridden_by, ch)
        return
    weapon = weapon or ch.equipped.get(ObjectWearPosition.WIELD)
    if weapon is not None and weapon.proto.object_type != "WEAPON":  # un arco in mano non e' un'arma da mischia: mani nude
        weapon = None
    dam = weapon_damage(ch, victim, weapon, multiplier) if hit_or_miss(ch, victim, hitroll) else 0
    if dam:
        dam = weapon_check(ch, victim, weapon, dam)  # mob immuni alle armi non magiche
    if dam and multiplier == 1:  # non vale per `backstab`
        dam = dodge_reduce(ch, victim, dam)
    if dam:

        engine.fight_objects(victim, ch, "fightwashit", victim)  # trigger `fightwashit` degli oggetti addosso a chi e' colpito
    damage(ch, victim, dam, attack=messages.attack_name(weapon))
    _weapon_spell(ch, victim, weapon)


def dodge_reduce(ch: Creature, victim: Creature, dam: int) -> int:
    """Abilita' `dodge`: con la percentuale imparata `victim` riduce il danno di 1-3 punti; chi ha la capacita' `martial_arts` (il
    monaco) puo' schivare del tutto (se un tiro 1-20000 e' sotto `dodge * livello da monaco`) o altrimenti assorbe un decimo del
    livello da monaco di chi attacca (e' il livello di `ch`, non di chi schiva)."""
    learned = getattr(victim, "skill_percentages", {}).get("dodge", 0)
    if not learned or randint(1, 101) > learned:
        return dam
    dam -= randint(1, 3)
    if monk := ability_level(victim, "martial_arts"):
        if randint(1, 20000) < learned * monk:
            ch.qrm(to_me="skill:dodge.dodged.you", to_target=(victim, "skill:dodge.dodged.victim"), to_room="skill:dodge.dodged.room")
            return 0
        dam -= ability_level(ch, "martial_arts") // 10
    return max(0, dam)


def _weapon_spell(ch: Creature, victim: Creature, weapon: Object | None, ranged: bool = False) -> None:
    """L'arma con una magia lancia la sua magia sulla vittima (livello almeno 4); in YAML
    l'incantesimo e' la chiave `WEAPON_SPELL:<id della magia>` degli `affects` dell'arma."""
    if weapon is None or victim.is_dead or (ch.room is not victim.room and not ranged):
        return
    from pachimud.skill.casting import cast_level  # in funzione: rompe un ciclo di import
    from pachimud.skill.effects import run_effects  # in funzione: rompe un ciclo di import

    manager = getattr(ch.srv, "skill_manager", None)
    for key in weapon.affects:
        name = key.removeprefix("APPLY_")
        if name.startswith("WEAPON_SPELL:") and manager and (spell := manager.skills.get(name.split(":", 1)[1])):
            run_effects(spell, ch, victim, max(4, cast_level(ch) // 6))


def _wimpy(victim: Creature) -> bool:
    """Un giocatore con `wimpy` sotto quella soglia, un mob `WIMPY` sotto un quinto dei punti ferita."""
    if victim.is_mob:
        return has_flag(victim, "WIMPY") and victim.hit_points_current < victim.hit_points_max // 5
    return 0 < victim.hit_points_current < getattr(victim, "wimpy_level", 0) or flees_now(victim)  # `fuga`: in percentuale


def _blocked_by_protection(ch: Creature, victim: Creature, skill: LoaderSkill | None) -> bool:
    """Le protezioni: lo `shield` devia il `magic missile`; lo `anti-magic shell` ferma ogni magia; il globo
    minore le magie di mago di livello fino a 5, quello maggiore da 6 a 10. Avvisa tutti e ritorna se il colpo e' fermato."""
    if skill is None or skill.kind != "spell" or ch is victim:
        return False
    mage = min(levels_with(skill.levels, defined_classes(ch), "spell_circle").values(), default=51)
    key = ("shield" if victim.is_affected("SHIELD") and skill.skill_id == "magic_missile" else
           "anti_magic" if victim.is_affected("ANTI_MAGIC_SHELL") else
           "minor" if victim.is_affected("GLOBE_MINOR_INV") and mage < 6 else
           "major" if victim.is_affected("GLOBE_MAJOR_INV") and 5 < mage < 11 else None)
    if key is None:
        return False
    ch.qrm(to_me=f"fight.protect.{key}.you", to_target=(victim, f"fight.protect.{key}.victim"),
           to_room=f"fight.protect.{key}.room", params={"spell": skill.name})
    return True


def _fireshield(ch: Creature, victim: Creature, dam: int) -> None:
    """Chi ha il `fireshield` rende al suo aggressore tutto il danno di un colpo fisico (come una `fireball`),
    a meno che anche l'aggressore non abbia il fireshield."""
    manager = getattr(ch.srv, "skill_manager", None)
    fireball = manager.skills.get("fireball") if manager else None
    damage(victim, ch, dam, fireball)


def _begin_damage(ch: Creature, victim: Creature, ranged: bool) -> None:
    """Prima del colpo: la cavalcatura colpita disarciona, il mob ricorda l'aggressore, chi colpisce non e' piu' furtivo e i due
    iniziano a combattere (non a distanza)."""
    if ch.mounted_on is victim:  # chi colpisce la propria cavalcatura cade di sella
        fall_off(ch, victim)
    if victim.is_mob and ch is not victim:

        add_hated(victim, ch)  # il mob si ricorda di chi lo ha colpito
    if victim.following is ch:  # chi colpisce un suo seguace lo libera
        from pachimud.skill.followers import stop_follower  # in funzione: rompe un ciclo di import

        stop_follower(victim)
    if ch.is_affected("INVISIBLE") or ch.is_affected("ANIMAL_INVIS"):  # `appear`: chi colpisce torna visibile
        from pachimud.skill.effects import revert_affect  # in funzione: rompe un ciclo di import

        ch.room.echo("fight.appear", exclude=[ch], actor=ch, player=ch.name)
        revert_affect(ch, "INVISIBLE")
        revert_affect(ch, "ANIMAL_INVIS")
        if is_mob(ch):  # `REMOVE_BIT(affected_by, AFF_INVISIBLE)`: vale anche per l'invisibilita' del prototipo
            ch.permanent_affects = ch.permanent_affects - {"INVISIBLE"}
    ch.affects.pop("SNEAK", None)  # chi colpisce non e' piu' furtivo ne' nascosto
    ch.hidden = False
    if ch is not victim and not ranged:
        for a, b in ((victim, ch), (ch, victim)):
            if a.fighting is None and a.position > Position.STUNNED:
                set_fighting(a, b)


def _damage_message(ch: Creature, victim: Creature, dam: int, skill: LoaderSkill | None, attack: str, ranged: bool) -> None:
    """Il messaggio del colpo: quelli della magia nel suo YAML (uccide / manca / colpisce) o quello generico per un colpo fisico."""
    base = None
    if skill:  # una magia ha i suoi messaggi nel file YAML: uccide / manca / colpisce, se li ha
        dies = victim.hit_points_current - dam <= balance.combat.hit_points.dead
        for name in (*(("kill",) if dies else ()), *(("miss",) if dam <= 0 else ()), "hit"):
            if skill.message(f"{name}.you") is not None:
                base = f"skill:{skill.skill_id}.{name}"
                break
    if base is None:  # un colpo: messaggio generico (livello di danno, verbo dell'arma, punto colpito)
        messages.send(ch, victim, dam, attack, far=ranged and ch.room is not victim.room)
    else:
        ch.qrm(to_me=f"{base}.you", to_target=(victim, f"{base}.victim"), to_room=f"{base}.room")


def _unseat_after_hit(victim: Creature, dam: int) -> None:
    """Il colpo puo' far cadere di sella chi cavalca o la cavalcatura colpita."""
    if victim.mounted_on is not None and not ride_check(victim, -(dam // 2)):
        set_wait(victim, violence_pulses(victim) * 2)
        fall_off(victim, victim.mounted_on)
    elif victim.ridden_by is not None and not ride_check(victim.ridden_by, -dam):
        set_wait(victim.ridden_by, violence_pulses(victim) * 2)
        fall_off(victim.ridden_by, victim)


def _on_mob_killed(ch: Creature, victim: Creature) -> None:
    """Un mob ucciso da `ch`: esperienza, quest, missioni, obiettivi ed evento `kill` delle estensioni."""
    reward(ch, victim)

    state.on_kill(ch, victim)  # obiettivi `kill` delle quest (anche dei compagni di gruppo presenti)
    missions.on_kill(ch, victim)  # missioni di tipo mob
    from pachimud.weather.events import emit
    from pachimud.fight.responsible import responsible

    emit("kill", ch, victim)  # estensioni: taglie, invasioni...

    if (who := responsible(ch)) is not None and not any(victim.is_affected(a) for a in ("CHARM", "SLEEP", "PARALYSIS")):
        if max(victim.levels.values(), default=victim.level) >= balance.levels.adept:  # STERMINATORE: mob di livello minimo adepto
            objectives.add(who, "adept_kills")
            if is_kind(victim, "undead"):  # CACCIATORE DI NONMORTI
                objectives.add(who, "adept_undead_kills")
            if is_kind(victim, "demon"):  # CACCIATORE DI INFERNALI
                objectives.add(who, "adept_demon_kills")
        if (race := victim.race_def) is not None and race.dragon:  # CACCIATORE DI DRAGHI
            objectives.add(who, "dragon_kills")


def _after_hit(victim: Creature, dam: int) -> None:
    """La vittima sopravvissuta: avviso di posizione o di ferita grave, poi smette di combattere se non e' sveglia o scappa se ferita."""
    if victim.position < Position.SLEEPING:
        key = {Position.MORTALLY_WOUNDED: "mortal", Position.INCAPACITATED: "incap", Position.STUNNED: "stunned"}[victim.position]
        victim.qrm(to_me=f"fight.position.{key}.you", to_room=f"fight.position.{key}.room")
    elif dam > victim.hit_points_max // 5:
        victim.message(victim.t("fight.really_hurt"))
    if not awake(victim) and victim.fighting:
        stop_fighting(victim)
    elif victim.position >= Position.SLEEPING and _wimpy(victim):
        flee(victim)


def _can_be_hurt(ch: Creature, victim: Creature, ranged: bool, skill: LoaderSkill | None) -> bool:
    """La vittima e' viva, raggiungibile (stessa stanza, o a distanza), non e' un mob immortale e `ch` puo' combatterla; `ch` non e'
    in una stanza `PEACEFUL` (anche un immortale, senza messaggi; salvo `balance.combat.peaceful_damage`)."""
    if room_has_flag(ch.room, "PEACEFUL") and (skill is None or skill.skill_id not in balance.combat.peaceful_damage):
        log.info("damage() in una stanza PEACEFUL: %s contro %s (%s)", ch.name, victim.name, skill.skill_id if skill else "colpo")
        return False
    if victim.is_dead or (ch.room is not victim.room and not ranged) or is_immortal_mob(victim):
        return False
    return ch is victim or can_fight(ch, victim)


def _kill_victim(ch: Creature, victim: Creature) -> None:
    """La vittima e' a zero: salvo la stanza `NO_DEATH`, premi per un mob ucciso e poi la morte."""
    if saved_by_room(victim, ch):  # stanza `NO_DEATH` o regola di un'estensione: niente morte e niente esperienza
        return
    if ch is not victim and victim.is_mob:
        _on_mob_killed(ch, victim)
    victim.die(killer=ch)


def damage(ch: Creature, victim: Creature, dam: int, skill: LoaderSkill | None = None, attack: str = "hit", element: str | None = None,
           ranged: bool = False) -> None:
    """`damage`: tutti e due iniziano a combattere, la vittima perde `dam` punti ferita, la posizione segue i punti
    e a zero ferita... morte, esperienza e cadavere. Gli immortali non subiscono danni. Il danno passa per le resistenze
    (conta l'`element` della magia, o quello dell'`attack`) e per le protezioni (`shield`, globi, `anti-magic shell`);
    un colpo fisico contro chi ha il `fireshield` ritorna all'aggressore. `ranged`: colpo a distanza, chi
    spara puo' essere in un'altra stanza e non entra in combattimento. Se `ch` e' in una stanza `PEACEFUL` non succede nulla."""
    if not _can_be_hurt(ch, victim, ranged, skill):
        return
    if is_immortal(victim):
        dam = 0
    _begin_damage(ch, victim, ranged)
    if skill is None and ch.is_affected("BERSERK"):  # `berserkdambonus`: un colpo con un'arma fa piu' danno
        if percent := band_value(progression_of(ch).berserk_damage, max_level(ch)):
            dam = dam * percent // 100
    dam = max(pre_proc_dam(victim, element or (skill.element if skill else attack_element(attack)), dam), 0)
    if _blocked_by_protection(ch, victim, skill):
        return
    if dam > 0 and victim.is_affected("SANCTUARY"):
        dam //= 2
    _damage_message(ch, victim, dam, skill, attack, ranged)
    victim.hit_points_current -= dam
    from pachimud.server.gmcp.combat import record_damage  # import tardivo: GMCP

    record_damage(ch, dam)
    _unseat_after_hit(victim, dam)
    if skill is None and not ranged and ch is not victim and victim.is_affected("FIRESHIELD") and not ch.is_affected("FIRESHIELD"):
        _fireshield(ch, victim, dam)
    update_pos(victim)
    if ch.is_dead:  # il fireshield ha ucciso l'aggressore
        return
    if victim.position == Position.DEAD:
        _kill_victim(ch, victim)
        return
    _after_hit(victim, dam)


def exp_for_kill(ch: Creature, victim: Creature, exp: int | None = None, cap: int | None = None) -> int:
    """L'esperienza del mob (o `exp`, la quota di gruppo), ridotta se `ch` ha oltre `balance.combat.exp_penalty_level`
    e il mob e' piu' debole (salvo mob aggressivi), al massimo `cap`."""
    exp = max(victim.experience, 1) if exp is None else exp
    if not has_flag(victim, "AGGRESSIVE") and max(ch.levels.values(), default=ch.level) > balance.combat.exp_penalty_level:
        exp = int(exp * min(1, ave_level(victim) / ave_level(ch)))
    return min(exp, balance.combat.exp_cap if cap is None else cap)


def group_members(ch: Creature) -> list[Creature]:
    """Il gruppo di `ch` nella sua stanza: il capo (chi guida, o chi `ch` segue) e i seguaci raggruppati."""
    leader = ch.following if ch.following and ch.grouped else ch
    members = [leader, *leader.followers] if leader.grouped or leader is ch else [ch]
    return [m for m in members if m.grouped and m.room is ch.room and not m.is_dead]


def _level_gap_share(m: Creature, exp: int, diff: int) -> int:
    """L'esperienza di `m` ridotta perche' e' `diff` livelli sotto il piu' alto del gruppo (`group_exp_gap` in `progression.yaml`)."""
    gap = progression_of(m).group_exp_gap
    if gap is None:
        return exp
    return 1 if diff >= gap.floor_from else exp // max(1, band_value(gap.divisors, diff))


def _pet_gain(pet: Creature, victim: Creature, share: int, cap: int) -> None:
    """Un seguace affascinato: meta' della sua parte va al padrone (il livello del seguace conta nel gruppo)."""
    from pachimud.character.leveling import gain_exp  # in funzione: rompe un ciclo di import

    master = pet.following
    assert master is not None
    exp = exp_for_kill(master, victim, share * ave_level(pet) // 2, cap)
    master.message(master.t("fight.exp_pet", exp=exp, pet=pet.name))
    if is_player(master):
        gain_exp(master, exp)
    change_alignment(pet, victim)


def _group_stats(members: list[Creature]) -> tuple[int, int, int]:
    """Del gruppo: il livello piu' alto, quanti giocatori ci sono oltre al capo (al massimo `group_exp.max_players`) e quanti
    stanno entro `group_exp.level_range` livelli dal piu' alto (meno il capo)."""
    leader = members[0]
    rules = balance.combat.group_exp
    top = max(max(m.levels.values(), default=m.level) for m in members)
    pcs = min(rules.max_players, sum(1 for m in members if not m.is_mob and m is not leader))
    count = max(0, sum(1 for m in members if not m.is_mob and max(m.levels.values(), default=m.level) > top - rules.level_range) - 1)
    return top, pcs, count


def group_gain(ch: Creature, victim: Creature) -> None:
    """L'esperienza del mob si divide tra i livelli medi dei membri presenti; il capo e i giocatori
    guadagnano un po' di piu' con piu' giocatori; chi e' molto piu' in basso del livello piu' alto del gruppo ne prende meno."""
    from pachimud.character.leveling import gain_exp  # in funzione: rompe un ciclo di import

    members = group_members(ch)
    leader = members[0]
    total_levels = sum(ave_level(m) for m in members) or 1
    share = max(victim.experience, 1) // total_levels
    top, pcs, count = _group_stats(members)
    cap = progression_of(ch).group_exp_cap.cap(count)  # tetto, in `tables/progression.yaml`
    for m in members:
        if m.is_mob and m.is_affected("CHARM") and m.following is not None and m.following.room is m.room:
            _pet_gain(m, victim, share, cap)
            continue
        if not is_player(m) or is_immortal(m):
            continue
        exp = share * ave_level(m)
        if pcs:
            rules = balance.combat.group_exp
            exp = exp * (100 + (rules.leader_percent if m is leader else rules.member_percent) * pcs) // 100
        exp = exp_for_kill(m, victim, exp, cap)
        diff = abs(top - max(m.levels.values(), default=m.level))
        exp = _level_gap_share(m, exp, diff)
        m.message(m.t("fight.exp", exp=exp))
        if sum(1 for x in members if not x.is_mob) >= 3:  # L'UNIONE FA LA FORZA: gruppo di almeno tre pg in stanza
            from pachimud import objectives

            objectives.add(m, "group_exp", exp)
        gain_exp(m, exp)
        change_alignment(m, victim)


def _faith_check(ch: Creature, change: int) -> None:
    """Chi ha una classe con una via (`faith:` della classe: druidi, paladini e ranger) e devia e' avvisato e poi perde un livello; `change` e' lo spostamento che sta per essere applicato."""
    if not is_player(ch):
        return
    old, new = abs(ch.alignment), abs(ch.alignment - change)
    for cid, cls in list(classes_of(ch).items()):
        if (faith := cls.faith) is None or cid not in ch.levels:
            continue
        neutral = faith.keep == "neutral"  # deviare e' allontanarsi da 0; altrimenti e' avvicinarsi
        worse = new > old if neutral else new < old
        steps_hit = [i for i, t in enumerate(faith.steps, 1) if (new > t if neutral else new < t)]
        if not worse:
            continue
        ch.tell(ch.t("fight.align.stray"), *(ch.t(f"fight.align.step{i}") for i in steps_hit))
        if 3 in steps_hit:
            drop_level(ch, cid)


def change_alignment(ch: Creature, victim: Creature) -> None:
    """`change_alignment`: uccidere avvicina o allontana l'allineamento di `ch` secondo quello della vittima e la
    differenza di livello (-1000..1000). Le razze malvagie restano a -1000; druidi, paladini e ranger deviando dalla
    loro via perdono un livello. shortcut: un druido oltre +-600 non diventa chierico (solo l'avviso)."""
    diff = max(1, max(victim.levels.values(), default=victim.level) - max(ch.levels.values(), default=ch.level))
    good_ch, evil_ch = ch.alignment >= balance.alignment.good, ch.alignment <= balance.alignment.evil
    good_v, evil_v = victim.alignment >= balance.alignment.good, victim.alignment <= balance.alignment.evil
    if good_ch and good_v:
        change = int(victim.alignment / 200) * diff
    elif (evil_ch and good_v) or (evil_v and good_ch):
        change = int(victim.alignment / 30) * diff
    else:
        change = (int(victim.alignment / 200) + 1) * diff
    if change == 0:
        change = (victim.alignment > 0) - (victim.alignment < 0)
    _faith_check(ch, change)
    race = ch.race_def
    ch.alignment = -1000 if race is not None and race.always_evil else max(-1000, min(1000, ch.alignment - change))
    _excommunicate(ch)


def _excommunicate(ch: Creature) -> None:
    """Dopo lo spostamento chi esce dalla via cambia classe (`faith.convert` della classe: il druido oltre +-600 diventa chierico, il
    paladino sotto 350 e il ranger sotto -350 guerriero)."""
    if not is_player(ch):
        return
    for old, cls in list(classes_of(ch).items()):
        if cls.faith is None or (convert := cls.faith.convert) is None or old not in ch.levels:
            continue
        if (abs(ch.alignment) > convert.beyond) if convert.beyond is not None else (ch.alignment < (convert.below or 0)):
            change_class(ch, old, convert.to)
            ch.message(ch.t(f"fight.align.excommunicated.{old}"))


def reward(ch: Creature, victim: Creature) -> None:
    """Esperienza e allineamento a chi ha ucciso un mob (solo i giocatori; niente gruppo: `group_gain` da fare)."""
    if is_immortal(ch):
        return
    from pachimud.character.leveling import gain_exp  # in funzione: rompe un ciclo di import

    if ch.is_mob and not (ch.grouped and ch.following is not None and len(group_members(ch)) > 1):
        return  # un mob non guadagna; un seguace del gruppo che da' il colpo di grazia fa guadagnare il gruppo
    if ch.grouped and len(group_members(ch)) > 1:
        group_gain(ch, victim)
        return
    if not is_player(ch):  # un mob non guadagna (gia' escluso sopra): serve ai tipi
        return
    exp = exp_for_kill(ch, victim)
    ch.message(ch.t("fight.exp", exp=exp))
    gain_exp(ch, exp)
    change_alignment(ch, victim)


def _flee_exits(ch: Creature) -> list[tuple[Direction, Exit]]:
    """Le uscite da cui `ch` puo' fuggire: con una stanza oltre, aperte, e non verso una stanza mortale."""
    return [
        (d, e)
        for d, e in ch.room.exits.items()
        if e.target_vnum and (e.door_flag == DoorFlag.NONE or e.is_open)
        and not room_has_flag(getattr(e, "target_room", None), "DEATH")  # non si fugge in una stanza mortale
    ]


def _after_flee(ch: Creature, victim: Creature | None, pursuers: list[Mob], panic: bool) -> None:
    """Dopo la fuga: l'obiettivo MIRACOLATO, i mob che inseguono e la perdita di esperienza di chi e' fuggito in preda al panico."""
    if victim is not None and victim.is_mob and max_level(victim) >= balance.levels.adept and max_level(ch) >= balance.levels.adept and ch.hit_points_current * 10 < ch.hit_points_max:
        from pachimud import objectives  # MIRACOLATO: fuga da adepto, ferito sotto il 10%, da un mob adepto

        objectives.add(ch, "adept_desperate_flees")
    if pursuers:
        from pachimud.mob.behavior import start_hunt  # in funzione: rompe un ciclo di import

        for mob in pursuers:
            start_hunt(mob, ch)
    if panic and victim is not None and is_player(ch) and ave_level(ch) > 3 and has_ability(ch, "panic_flee"):
        from pachimud.character.leveling import gain_exp  # in funzione: rompe un ciclo di import

        loose = max(1, (ave_level(ch) - ave_level(victim)) * max(ch.levels.values()))
        gain_exp(ch, -loose)


def flee(ch: Creature) -> bool:
    """Fuga: fino a tre tentativi con un'uscita a caso; se riesce `ch` esce dal combattimento (con una perdita
    di esperienza per i guerrieri se aveva un avversario, salvo che riesca l'abilita' `retreat`: allora e' una ritirata
    senza perdite). Ritorna se e' riuscito."""
    if ch.position < Position.SLEEPING:
        ch.message(ch.t("fight.flee.cannot"))
        return False
    if ch.is_affected("BERSERK"):
        ch.message(ch.t("skill:berserk.errors.cannot_flee"))
        return False
    exits = _flee_exits(ch)
    if ch.position <= Position.SITTING or not exits:
        ch.position = Position.STANDING if exits and ch.position > Position.SLEEPING else ch.position
        ch.message(ch.t("fight.flee.failed"))
        return False
    direction: Direction = choice(exits)[0]
    victim = ch.fighting
    panic = ch.is_mob or randint(1, 101) > getattr(ch, "skill_percentages", {}).get("retreat", 0)  # abilita' `retreat`
    if panic:
        learn_from_mistake(ch, "retreat", 90)
        ch.qrm(to_me="fight.flee.player", to_room="fight.flee.room")
    else:  # una ritirata abilmente condotta: la prima uscita libera, senza perdere esperienza
        direction = min(exits, key=lambda de: de[0])[0]
        ch.qrm(to_me="skill:retreat.player", to_room="skill:retreat.room",
               params={"direction": ch.t(f"directions.{direction.name.lower()}")})
    pursuers = [] if ch.is_mob else [c for c in ch.room.characters_present if is_mob(c) and c.fighting is ch]
    stop_all_fighting_with(ch)
    stop_fighting(ch)
    ch.move_to_room(ch.room.exits[direction].target_vnum, direction.name.lower())  # type: ignore[arg-type]
    _after_flee(ch, victim, pursuers, panic)
    return True


def attackers(ch: Creature) -> int:
    """Quante creature stanno combattendo `ch`."""
    return sum(1 for c in everyone(ch.srv) if c.fighting is ch) if ch.srv else 0


def set_wait(ch: Creature, pulses: float) -> None:
    """Per `pulses` pulse `ch` non puo' ripetere azioni di combattimento."""
    pulse_s = getattr(getattr(ch.srv, "cfg", None), "pulse_ms", 250) / 1000
    ch.wait_until = time.monotonic() + pulses * pulse_s


def violence_pulses(ch: Creature) -> int:
    """I pulse di un round di combattimento."""
    return getattr(getattr(ch.srv, "cfg", None), "pulse_violence", 16)


def learn_cap(ch: Creature) -> int:
    """Percentuale oltre cui non si impara dagli errori: da `balance.combat.learn_caps` secondo il numero di classi."""
    caps = balance.combat.learn_caps
    return caps[min(max(1, len(ch.levels)), len(caps)) - 1]


def learn_from_mistake(ch: Creature, skill_id: str, cap: int | None = None, silent: bool = False) -> None:
    """Sbagliando si impara, 1% alla volta fino a `cap` (se manca, solo al tetto di `learn_cap`)."""
    percent = getattr(ch, "skill_percentages", None)
    if ch.is_mob or percent is None or skill_id not in percent or is_immortal(ch):
        return
    limit = learn_cap(ch)
    cap = limit if cap is None else min(cap, limit)
    if 0 < percent[skill_id] < cap and randint(1, 101) > percent[skill_id] // 2:
        percent[skill_id] += 1
        if not silent:
            ch.message(ch.t("fight.learned_from_mistake"))


def attacks_per_round(ch: Creature) -> float:
    """Un mob ha il suo (`attacks`); un giocatore parte da 1 e riceve gli `attacks` della sua classe (guerrieri
    0.05 per livello fino al 30, monaco 1/16 per livello; con piu' classi quella che ne da' di piu', una `unarmed` solo se nessun'altra
    ne da'); haste raddoppia, slow dimezza, a cavallo si dimezza salvo «Combattere a cavallo» (il monaco con un'arma impugnata ne ha 1)."""
    form = form_proto(ch)
    if ch.is_mob or form is not None:  # chi ha preso la forma di un mob (`polymorph self`) attacca come lui
        n = float(form.attacks if form is not None else getattr(ch, "attacks", 1))
    else:
        # (unarmed, -attacchi in piu'): il minimo e' la classe che conta
        bonuses = [(a.unarmed, -(min(lv, a.max_level or lv) * a.per_level)) for cid, cls in classes_of(ch).items()
                   if (a := cls.attacks) is not None and (lv := ch.levels.get(cid, 0))]
        unarmed, minus = min(bonuses, default=(False, 0.0))
        n = 1.0 if unarmed and ObjectWearPosition.WIELD in ch.equipped else 1.0 - minus
    if ch.is_affected("HASTE"):
        n *= 2
    if ch.is_affected("SLOW"):
        n /= 2
    return n * _mounted_factor(ch, ch.mounted_on) if ch.mounted_on else n


def _mounted_factor(ch: Creature, horse: Creature) -> float:
    """La parte di attacchi che resta in sella: meta', piu' quanto ne ridanno «Combattere a cavallo» e la sella."""
    skill = getattr(ch, "skill_percentages", {}).get("mounted_combat", 0)
    if skill and getattr(horse, "mount_owner", None) == getattr(ch, "name", None):
        skill += getattr(horse, "ride_bonus", 0)
    return 0.5 + min(100, skill) / 200


def attack_round(ch: Creature, victim: Creature) -> None:
    """`PCAttacks` / `NPCAttacks`: un giocatore colpisce una volta per attacco intero piu' una volta se resta una
    frazione; un mob con una frazione la tira a percentuale. Ci si ferma se la vittima muore."""
    n = attacks_per_round(ch)
    if ch.is_mob:
        while n > 0 and not victim.is_dead and ch.fighting is victim:
            if n < 1 and randint(1, 100) > int(n * 100):  # la frazione si tira una volta sola (senza ripetere il tiro finche' riesce)
                break
            hit(ch, victim)
            n -= 1
        return
    while n > 0.999 and not victim.is_dead and ch.fighting is victim:
        hit(ch, victim)
        n -= 1
    if n > 0.01 and not victim.is_dead and ch.fighting is victim:
        hit(ch, victim)  # un attacco in piu' garantito anche per una frazione piccola
    if not victim.is_dead and ch.fighting is victim:
        dual_wield(ch, victim)


def _is_weapon(obj: Object | None) -> bool:
    return obj is not None and obj.proto.object_type == "WEAPON"


def dual_wield(ch: Creature, victim: Creature) -> None:
    """Con un'arma in mano e una nell'altra, riesce un colpo in piu' con quella dell'altra mano se
    `1d101 < abilita'`; altrimenti puo' far cadere l'arma (chi ha la capacita' `ambidextrous`, il ranger, no se `1d20 <= Destrezza`)."""
    off, main = ch.equipped.get(ObjectWearPosition.HOLD), ch.equipped.get(ObjectWearPosition.WIELD)
    if not (_is_weapon(off) and _is_weapon(main)):
        return
    if randint(1, 101) < getattr(ch, "skill_percentages", {}).get("dual_wield", 0):
        hit(ch, victim, weapon=off)
        return
    ranger = has_ability(ch, "ambidextrous")
    dex = ch.dexterity or 10
    for slot, key in ((ObjectWearPosition.HOLD, "dropped"), (ObjectWearPosition.WIELD, "dropped_too")):
        if slot == ObjectWearPosition.HOLD and ranger and randint(1, 20) <= dex:
            return
        if slot == ObjectWearPosition.WIELD and randint(1, 20) <= dex:
            break
        item = unequip(ch, slot)
        assert item is not None  # lo slot e' occupato (controllato sopra)
        ch.room.objects_present.append(item)
        ch.qrm(to_me=f"fight.dual.{key}", to_room=f"fight.dual.{key}_room", params={"item": item.short_description})
        if ranger and slot == ObjectWearPosition.WIELD:
            learn_from_mistake(ch, "dual_wield")  # solo se perde anche l'arma principale


VIOLENCE_SLICE = 0.02
"""Secondi di lavoro dopo i quali il round di combattimento del Ticker cede il loop (`violence_steps`)."""


def perform_violence(srv: PachimudServer) -> None:
    """`perform_violence`: un round per ogni creatura che combatte, nella stessa stanza e sveglia. Una creatura con lo
    stato rotto viene loggata e fermata: non blocca i round di chi viene dopo. Tutto di fila, senza mai cedere il loop."""
    for _ in violence_steps(srv):
        pass


async def perform_violence_async(srv: PachimudServer) -> None:
    """Come `perform_violence`, ma ogni ~`VIOLENCE_SLICE` secondi cede il loop (`asyncio.sleep(0)`): in una stanza affollata (ogni
    colpo si scrive a tutti i presenti) i comandi dei giocatori non aspettano il round intero."""
    for _ in violence_steps(srv):
        await asyncio.sleep(0)


def violence_steps(srv: PachimudServer) -> Iterator[None]:
    """`perform_violence` come generatore: cede (`yield`) dopo ~`VIOLENCE_SLICE` secondi di lavoro. Chi tocca dopo una cessione si
    ricontrolla come sempre (morto, fuggito, in un'altra stanza: smette di combattere)."""
    started = time.perf_counter()
    for ch in everyone(srv):
        if time.perf_counter() - started > VIOLENCE_SLICE:
            yield
            started = time.perf_counter()
        try:
            victim = ch.fighting
            if victim is None:
                continue
            if room_has_flag(ch.room, "PEACEFUL"):  # nessun combattimento in una stanza PEACEFUL
                log.info("perform_violence: %s combatteva in una stanza PEACEFUL", ch.name)
                stop_fighting(ch)
                continue
            if ch.is_dead or victim.is_dead or victim.room is not ch.room or not awake(ch) or not can_fight(ch, victim):
                stop_fighting(ch)
                continue
            from pachimud.trigger import engine  # in funzione: rompe un ciclo di import

            if ch.is_mob and getattr(ch, "triggers", None):
                for kind in ("hitprcnt", "fight"):  # trigger del mob a ogni round; possono farlo scappare o morire
                    engine.fire(ch, kind, victim)
            engine.fight_objects(ch, victim, "fight", ch)  # trigger `fight` degli oggetti addosso a chi combatte
            if ch.is_dead or ch.fighting is not victim or victim.is_dead:
                continue
            attack_round(ch, victim)
        except Exception:
            log.exception("perform_violence: errore per %r, combattimento interrotto", getattr(ch, "name", ch))
            try:
                stop_fighting(ch)
            except Exception:  # noqa: BLE001 - l'ultima rete: il combattimento si ferma comunque
                ch.fighting = None


def mobile_steps(srv: PachimudServer) -> Iterator[None]:
    """`mobile_activity` come generatore: cede (`yield`) ogni `YIELD_EVERY` mob. Chi lo guida decide se cedere al loop
    (`mobile_activity_async`) o esaurirlo di fila (`mobile_activity`)."""
    from pachimud.fight.breath import breath_tick  # in funzione: rompe un ciclo di import

    try:
        charge_tick(srv)  # i mob colpiti da lontano corrono verso chi ha sparato
    except Exception:
        log.exception("mobile_activity: errore nel giro dei mob arrabbiati")
    for mob in list(srv.mobs.values()):
        try:
            if mob.fighting:
                breath_tick(mob)
        except Exception:
            log.exception("mobile_activity: errore nel soffio di %r", getattr(mob, "name", mob))
    from pachimud.mob.behavior import YIELD_EVERY, alive_steps  # in funzione: rompe un ciclo di import

    try:
        yield from alive_steps(srv)  # i mob vivi: aiutano, raccolgono, vagano (interruttore `mobs:` della configurazione)
    except Exception:
        log.exception("mobile_activity: errore nel giro dei mob vivi")

    for i, mob in enumerate(list(srv.mobs.values())):
        if i and i % YIELD_EVERY == 0:
            yield
        try:
            hatred_tick(mob)  # un mob con un odiato nella stanza lo attacca
        except Exception:
            log.exception("mobile_activity: errore nell'odio di %r", getattr(mob, "name", mob))
    for i, mob in enumerate(list(srv.mobs.values())):
        if i and i % YIELD_EVERY == 0:
            yield
        try:
            mob_aggressive(mob)
        except Exception:
            log.exception("mobile_activity: errore per %r", getattr(mob, "name", mob))


def mob_aggressive(mob: Mob) -> bool:
    """Un mob `AGGRESSIVE` o `META_AGG` sveglio e libero attacca chi ha nella stanza
    (`aggression_targets`); in una stanza `PEACEFUL` (`check_peaceful`) invece ruggisce impotente. Ritorna se ha trovato qualcuno."""
    from pachimud.mob.behavior import aggression_targets, has  # in funzione: rompe un ciclo di import

    if (mob.fighting or not awake(mob) or not (has_flag(mob, "AGGRESSIVE") or has(mob, "META_AGG"))
            or mob.following or mob.room is None or mob.room.is_void):
        return False
    victims = aggression_targets(mob)
    if not victims:
        return False
    if check_peaceful(mob, "fight.aggressive.peaceful"):
        mob.room.echo("fight.aggressive.roar", exclude=[mob], actor=mob, player=mob.name)
    else:
        hit(mob, choice(victims))
    return True


def mobile_activity(srv: PachimudServer) -> None:
    """I mob vivi (`mob/behavior.py`: aiutano, raccolgono, vagano), poi un mob `AGGRESSIVE` o `META_AGG`
    sveglio e libero attacca chi ha nella stanza (`aggression_targets`); un mob che combatte e ha un soffio soffia.
    Tutto di fila, senza mai cedere il loop."""
    for _ in mobile_steps(srv):
        pass


async def mobile_activity_async(srv: PachimudServer) -> None:
    """Come `mobile_activity`, ma ogni ~500 mob cede il loop (`asyncio.sleep(0)`): i comandi dei giocatori non aspettano il giro
    intero. Un mob morto nel frattempo e' gia' coperto dai controlli di ogni passo (`is_dead`, stanza, `fighting`)."""

    for _ in mobile_steps(srv):
        await asyncio.sleep(0)
