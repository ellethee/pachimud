from pachimud.character.body import SECS_PER_YEAR, START_AGE, age_years, tier
from pachimud.character.character import Character
from pachimud.character.creature import Creature
from pachimud.character.enums import Position, Sex
from pachimud.character.equipment import age_bonus
from pachimud.command.args import MaybeCritter
from pachimud.command.registry import command
from pachimud.fight.combat import tables
from pachimud.mob.mob import Mob

GROUP = "stats"
GROUP_DESCRIPTION = "Statistiche"

EVIL, GOOD = -350, 350
"""Soglie dell'allineamento: sotto `EVIL` malvagio, sopra `GOOD` buono, in mezzo bilanciato."""


def age_months(played_seconds: int) -> int:
    """Eta' in mesi: parte da `START_AGE` e cresce con il tempo giocato."""
    return (START_AGE * 12) + (played_seconds // (SECS_PER_YEAR // 12))


def _alignment(character: Character) -> str:
    """Descrizione testuale dell'allineamento."""
    kind = "evil" if character.alignment <= EVIL else "good" if character.alignment >= GOOD else "neutral"
    return character.t(f"commands.stats.alignment.{kind}")


def _position(character: Character) -> str:
    """Descrizione testuale della posizione (`Sei in piedi.`)."""
    return character.t(f"commands.stats.position.{Position(character.position).name.lower()}")


def _abbr(character: Character, class_id: str) -> str:
    """Abbreviazione della classe (`W`, `T`...); senza definizione l'id."""
    cls = character.class_defs.get(class_id)
    return (cls.abbreviation or cls.name) if cls else class_id


def _tier(character: Character, value: int, limits: tuple[int, int, int, int]) -> str:
    """Giudizio a parole di `value` (`pessimo`..`eccellente`)."""
    return character.t(f"commands.stats.tier.{tier(value, limits)}")


def _played(character: Character) -> str:
    """`Hai giocato per N giorni e M ore.`"""
    days, hours = divmod(character.played // 3600, 24)
    return character.t("commands.stats.score.player.played", days=days, hours=hours)


def _vitals(character: Character) -> str:
    """Punti ferita e mana."""
    return character.t(
        "commands.stats.vitals",
        hp=character.hit_points_current,
        max_hp=character.hit_points_max,
        mana=character.mana_current,
        max_mana=character.mana_max,
        move=character.move_current,
        max_move=character.move_max,
    )


def _wealth(character: Character) -> str:
    """Esperienza e monete d'oro."""
    return character.t("commands.stats.wealth", exp=character.experience, gold=character.gold)


@command("attribute")
def attribute_cmd(character: Character, *_: str) -> None:
    """Carico trasportato e caratteristiche."""
    hit, damage = tables(character).tohit(character.strength), tables(character).todam(character.strength)
    spell = max(character.intelligence, character.wisdom)
    lines = [
        character.t("commands.stats.attribute.player.color"),
        character.t(
            "commands.stats.attribute.player.body",
            age=age_years(character.age_played) + age_bonus(character),
            months=age_months(character.played) % 12,  # solo i mesi oltre gli anni interi
            height=character.height,
            body_weight=character.weight,
        ),
        character.t(
            "commands.stats.attribute.player.weight",
            weight=character.carried_weight,
            max_weight=character.max_carry_weight,
        ),
        character.t(
            "commands.stats.attribute.player.number",
            number=character.carried_number,
            max_number=character.max_carry_number,
        ),
        character.t(
            "commands.stats.attribute.player.abilities",
            strength=character.strength,
            intelligence=character.intelligence,
            wisdom=character.wisdom,
            dexterity=character.dexterity,
            constitution=character.constitution,
            charisma=character.charisma,
        ),
        character.t(
            "commands.stats.attribute.player.bonus",
            hit=_tier(character, hit, (-3, -1, 1, 3)),
            damage=_tier(character, damage, (-3, -1, 1, 3)),
        ),
        character.t("commands.stats.attribute.player.spells", spell=_tier(character, spell, (8, 12, 16, 20))),
    ]
    if character.affects:
        lines.append("")
        lines.append(character.t("commands.stats.attribute.player.active_spells_header"))
        for spell in character.affects:
            lines.append(
                character.t("commands.stats.attribute.player.active_spell_line", spell=spell.lower())
            )
    character.tell(*lines)


@command("score")
def score_cmd(character: Character, *_: str) -> None:
    """Scheda del personaggio."""
    race = character.race.name if character.race else "-"
    levels = " ".join(f"{_abbr(character, cid)}:{lvl}" for cid, lvl in character.levels.items())
    missing = " ".join(
        f"{_abbr(character, cid)}:{cls.exp_to_next_level(character.levels[cid], character.experience)}"
        for cid, cls in character.class_defs.items()
    )
    lines = [
        character.t("commands.stats.score.player.color"),
        character.t(
            "commands.stats.score.player.age", age=age_years(character.age_played) + age_bonus(character)
        ),
        character.t("commands.stats.score.player.race", race=race),
        _vitals(character),
        character.t("commands.stats.score.player.alignment", alignment=_alignment(character)),
        _wealth(character),
        character.t("commands.stats.score.player.next_level", exp=missing),
        character.t("commands.stats.score.player.levels", levels=levels),
        _played(character),
        _position(character),
    ]
    character.tell(*lines)


@command("status")
def status_cmd(character: Character, *_: str) -> None:
    """Punti ferita, mana, esperienza e monete."""
    character.tell(_vitals(character), _wealth(character))


def _yn(creature: Creature, value: object) -> str:
    """Valore o `nessuno` se vuoto."""
    return str(value) if value else creature.t("common.none")


def stat_lines(viewer: Creature, k: Creature) -> list[str]:
    """Scheda tecnica di `k` (giocatore o mob), tradotta per `viewer`."""
    t = viewer.t
    mob = k if isinstance(k, Mob) else None
    pc = k if isinstance(k, Character) else None
    kind = "mob" if mob else "pc"
    levels = " ".join(f"{cid}:{lvl}" for cid, lvl in k.levels.items()) or str(k.level)
    hit, damage = tables(k).tohit(k.strength), tables(k).todam(k.strength)
    lines = [
        t("commands.stats.stat.color"),
        t(f"commands.stats.stat.sex.{Sex(k.sex).name.lower()}")
        + " "
        + t(f"commands.stats.stat.{kind}", name=k.name, room=k.current_room_vnum),
    ]
    if mob:
        lines += [
            t("commands.stats.stat.vnum", vnum=mob.vnum),
            t("commands.stats.stat.short", text=mob.short_description or t("common.none")),
            t("commands.stats.stat.long", text=(mob.long_description or t("common.none")).strip()),
        ]
    else:
        lines.append(t("commands.stats.stat.title", text=getattr(k, "title", "") or t("common.none")))
    lines.append(
        t(
            "commands.stats.stat.class",
            classes=" ".join(k.levels) or "-",
            levels=levels,
            alignment=k.alignment,
        )
    )
    if pc:
        lines += [
            t("commands.stats.stat.played", secs=pc.played, age=age_years(pc.age_played) + age_bonus(pc)),
            t("commands.stats.stat.body", height=pc.height, body_weight=pc.weight),
        ]
    lines += [
        t(
            "commands.stats.stat.abilities",
            strength=k.strength,
            intelligence=k.intelligence,
            wisdom=k.wisdom,
            dexterity=k.dexterity,
            constitution=k.constitution,
            charisma=k.charisma,
        ),
        t(
            "commands.stats.stat.points",
            hp=k.hit_points_current,
            max_hp=k.hit_points_max,
            mana=k.mana_current,
            max_mana=k.mana_max,
            move=k.move_current,
            max_move=k.move_max,
        ),
        t("commands.stats.stat.money", gold=k.gold, exp=k.experience, hit=hit, damage=damage),
    ]
    if mob:
        lines.append(
            t(
                "commands.stats.stat.mob_combat",
                ac=mob.armor_class,
                thac0=mob.thac0,
                dice=f"{mob.damage_dice_count}d{mob.damage_die_size}+{mob.damage_bonus}",
            )
        )
    lines.append(
        t("commands.stats.stat.position", position=Position(k.position).name.lower(), race=k.race_id or "-")
    )
    if pc:
        lines.append(t("commands.stats.stat.conditions", thirst=pc.thirst, hunger=pc.hunger, drunk=pc.drunk))
    lines += [
        t(
            "commands.stats.stat.carry",
            weight=k.carried_weight,
            max_weight=k.max_carry_weight,
            number=k.carried_number,
            max_number=k.max_carry_number,
            worn=len(k.equipped),
        ),
        t("commands.stats.stat.master", master=k.following.name if k.following else t("common.none")),
        t("commands.stats.stat.followers", followers=_yn(k, ", ".join(f.name for f in k.followers))),
    ]
    if mob:
        lines.append(t("commands.stats.stat.flags", flags=_yn(k, " ".join(mob.flags))))
    return lines


@command("stat")
def stat_cmd(character: Creature, target: MaybeCritter = None, *_: str) -> None:
    """Scheda tecnica di una creatura nella stanza (o di se stessi); solo per i livelli alti (`CREATOR`)."""
    character.tell(*stat_lines(character, target or character))
