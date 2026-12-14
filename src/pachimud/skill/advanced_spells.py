"""Magie di valutazione, controllo e danno: valuta
(mostri, animali, insetti, vegetali, infernali, nonmorti), intralcia, ragnatela, folata di vento, raggio di sole, dardo di
luce, melma verde, nebbia fatata, banchetto degli eroi, controlla tempo, ventriloquo. I testi stanno nei YAML (`messages`).

shortcut: mana, lag e durate: i valori nei YAML sono prudenti ; rivederli
con i dati del gioco reale. Il tiro salvezza "contro blocco/controllo" usa `para`/`spell`."""

from __future__ import annotations

from typing import TYPE_CHECKING

from pachimud.character.character import Character
from pachimud.character.enums import Position
from pachimud.character.race.kinds import is_kind
from pachimud.character.saving import max_level, saves_spell
from pachimud.common.helpers.dice import roll
from pachimud.fight.combat import EVIL, damage, set_wait, stop_fighting, violence_pulses
from pachimud.skill.effects import _area, _group_mates, _room, _tell, apply_affect, revert_affect
from pachimud.skill.handlers import CAST_REST, spell_handler
from pachimud.weather import Event, get_weather
from pachimud.weather.state import SKY_CLOUDLESS, SKY_CLOUDY, SKY_LIGHTNING, SKY_RAINING
from pachimud.zone.room.enums import SectorType
from pachimud.zone.room.room import is_outside
from pachimud.command.consider import get_approx

if TYPE_CHECKING:
    from pachimud.character.creature import Creature
    from pachimud.skill.schema.loader_skill import LoaderSkill

INSECT_RACES = frozenset({"insect", "arachnid", "centipede"})
"""shortcut: `KINDS` non ha la categoria insetto; qui sono le razze che lo sono (animali piccoli)."""
APPRAISE_KINDS: dict[str, str | None] = {"appraise_monsters": None, "appraise_animals": "animal", "appraise_insects": "insect",
                                          "appraise_plants": "veggie", "appraise_infernals": "demon", "appraise_undead": "undead"}
"""`valuta ...` -> categoria della creatura (`None`: qualunque mostro)."""
WEB_IMMUNE_RACES = frozenset({"arachnid", "slime", "ghost"})
"""`web`: chi ride della ragnatela."""
WEB_MOVE_LOSS = 50
"""`web`: -50 punti movimento massimi per `livello` tick."""


def _in_category(target: Creature, kind: str | None) -> bool:
    """`target` e' della categoria `kind` di `valuta` (`insect` e' un insieme di razze locale)."""
    if kind is None:
        return True
    if kind == "insect":
        return (target.race_id or "").lower() in INSECT_RACES
    return is_kind(target, kind)


@spell_handler("appraise")
def appraise(skill: LoaderSkill, caster: Creature, target: Creature, level: int) -> None:
    """`valuta mostri/animali/insetti/vegetali/infernali/nonmorti` (11.6): informazioni cumulabili sul mob, piu' precise
    col livello di chi lancia: razza (sempre), punti esperienza (6), livello approssimativo (11), punti ferita (31), numero
    di attacchi (41), dadi a mani nude (46). Un giocatore non e' un mostro; la categoria sbagliata non da' nulla.
    shortcut: mancano `Conoscenze di classe`, razze/classi/allineamenti odiati (21-30) e suscettibilita'/resistenze/immunita'
    (dipendono dalle conoscenze specifiche, `consider <tipo>`): il mob non ha ancora un odio di categoria."""

    if isinstance(target, Character):
        _tell(skill, "not_monster", caster)
        return
    if not _in_category(target, APPRAISE_KINDS.get(skill.skill_id)):
        _tell(skill, "wrong_kind", caster, target=target.name)
        return
    race = target.race_def.name if target.race_def else (target.race_id or "?")
    acc, lines = 40 + level, [caster.t(f"skill:{skill.skill_id}.race", target=target.name, race=race)]
    if level >= 6:
        lines.append(caster.t(f"skill:{skill.skill_id}.exp", target=target.name, value=get_approx(getattr(target, "experience", 0), acc)))
    if level >= 11:
        lines.append(caster.t(f"skill:{skill.skill_id}.level", target=target.name, value=get_approx(max_level(target), acc)))
    if level >= 31:
        lines.append(caster.t(f"skill:{skill.skill_id}.hp", target=target.name, value=get_approx(target.hit_points_max, acc)))
    if level >= 41:
        lines.append(caster.t(f"skill:{skill.skill_id}.attacks", target=target.name, value=get_approx(int(getattr(target, "attacks", 1)), acc - 10)))
    if level >= 46:
        dice, size = getattr(target, "damage_dice_count", 0), getattr(target, "damage_die_size", 0)
        lines.append(caster.t(f"skill:{skill.skill_id}.dice", target=target.name, dice=get_approx(dice, acc - 10), size=get_approx(size, acc - 10)))
    caster.tell(*lines)


@spell_handler("entangle")
def entangle(skill: LoaderSkill, caster: Creature, target: Creature, level: int) -> None:
    """Solo all'aperto e in una foresta; se il bersaglio fallisce il tiro salvezza e' paralizzato
    per un tick, altrimenti si libera."""
    if not is_outside(caster.room):
        _tell(skill, "outdoors_only", caster)
        return
    if caster.room.sector_type != SectorType.FOREST:
        _tell(skill, "forest_only", caster)
        return
    if saves_spell(target, "para"):
        caster.qrm(to_me=f"skill:{skill.skill_id}.resisted.you", to_target=(target, f"skill:{skill.skill_id}.resisted.victim"))
        return
    apply_affect(target, "PARALYSIS", 1, {})
    if target.position > Position.STUNNED:
        stop_fighting(target)
        target.position = Position.STUNNED
    caster.qrm(to_me=f"skill:{skill.skill_id}.caster", to_target=(target, f"skill:{skill.skill_id}.target"),
               to_room=f"skill:{skill.skill_id}.room")


@spell_handler("web")
def web(skill: LoaderSkill, caster: Creature, target: Creature, level: int) -> None:
    """`web` (ragnatela): ragni, melme e fantasmi ridono; chi fallisce il tiro salvezza perde 50 punti di movimento
    massimi per `livello` tick. shortcut: manca la rabbia del bersaglio (`pissed`: lo attacca)."""
    if (target.race_id or "").lower() in WEB_IMMUNE_RACES:
        caster.qrm(to_me=f"skill:{skill.skill_id}.laughs.you", to_target=(target, f"skill:{skill.skill_id}.laughs.victim"),
                   to_room=f"skill:{skill.skill_id}.laughs.room")
        return
    if saves_spell(target, "para"):
        caster.qrm(to_me=f"skill:{skill.skill_id}.resisted.you", to_target=(target, f"skill:{skill.skill_id}.resisted.victim"))
        return
    loss = max(0, min(WEB_MOVE_LOSS, target.move_max - 1))  # il movimento massimo non scende sotto 1 (0 = nessun costo di passo)
    apply_affect(target, "WEB", level, {"move_max": -loss}, join=True)
    target.move_current = min(target.move_current, target.move_max)
    caster.qrm(to_me=f"skill:{skill.skill_id}.caster", to_target=(target, f"skill:{skill.skill_id}.target"),
               to_room=f"skill:{skill.skill_id}.room")


@spell_handler("gust_of_wind")
def gust_of_wind(skill: LoaderSkill, caster: Creature, target: Creature, level: int) -> None:
    """Chi, nella stanza, non e' del gruppo e non supera il tiro salvezza cade a
    terra (seduto) e perde un round."""
    for victim in _area(caster):
        if victim.is_dead or saves_spell(victim, "spell"):
            continue
        _room(skill, "fall.room", caster, victim)
        _tell(skill, "fall.victim", victim, player=caster.name)
        set_wait(victim, violence_pulses(victim))
        if victim.position > Position.SITTING:
            victim.position = Position.SITTING


@spell_handler("sunray")
def sunray(skill: LoaderSkill, caster: Creature, target: Creature, level: int) -> None:
    """Accieca chi non e' del gruppo (tiro salvezza) e infligge `3d6` (la meta' se salva); i
    non morti e gli uomini-vegetali, con `6d8` (questi ultimi senza dimezzarlo)."""
    for victim in _area(caster):
        if victim.is_dead:
            continue
        saved = saves_spell(victim, "spell")
        if not saved and not victim.is_affected("BLIND"):
            apply_affect(victim, "BLIND", level // 2, {"hitroll": -4, "ac": 20})
            _tell(skill, "blind", victim)
        vegman = (victim.race_id or "").lower() == "vegman"
        weak = is_kind(victim, "undead") or vegman
        dam = roll(6, 8) if weak else roll(3, 6)
        damage(caster, victim, dam >> 1 if saved and not vegman else dam, skill)


@spell_handler("light_dart")
def light_dart(skill: LoaderSkill, caster: Creature, target: Creature, level: int) -> None:
    """`dardo di luce`: `(livello/2 + 1)d4 + livello/3 + 1` danni ai soli malvagi (meta' col tiro salvezza)."""
    if target.alignment > EVIL:
        _tell(skill, "not_evil", caster, target=target.name)
        return
    dam = roll(level // 2 + 1, 4) + level // 3 + 1
    damage(caster, target, dam >> 1 if saves_spell(target, "spell") else dam, skill)


@spell_handler("green_slime")
def green_slime(skill: LoaderSkill, caster: Creature, target: Creature, level: int) -> None:
    """`melma verde`: `pf_attuali/10` danni, da 10 a 1.000, dimezzati col tiro salvezza contro incantesimi."""
    dam = min(1000, max(10, target.hit_points_current // 10))
    damage(caster, target, dam >> 1 if saves_spell(target, "spell") else dam, skill)


@spell_handler("faerie_fog")
def faerie_fog(skill: LoaderSkill, caster: Creature, target: Creature, level: int) -> None:
    """Chi non e' del gruppo e' invisibile o nascosto viene svelato; con il tiro salvezza
    solo per un istante, altrimenti perde invisibilita' e nascondiglio."""
    for victim in _area(caster):
        if not (victim.is_affected("INVISIBLE") or victim.hidden):
            continue
        briefly = saves_spell(victim, "spell")
        if not briefly:
            if victim.is_affected("INVISIBLE"):
                revert_affect(victim, "INVISIBLE")
            victim.hidden = False
        key = "brief" if briefly else "revealed"
        _tell(skill, f"{key}.victim", victim)
        caster.room.echo(f"skill:{skill.skill_id}.{key}.room", exclude=[victim], target=victim.name)


@spell_handler("heroes_feast")
def heroes_feast(skill: LoaderSkill, caster: Creature, target: Creature, level: int) -> None:
    """`banchetto degli eroi`: chi e' in gruppo con chi lancia (e sveglio) non ha piu' ne' fame ne' sete e ha tutto il movimento."""
    for who in (caster, *_group_mates(caster)):
        if who.position <= Position.SLEEPING:
            continue
        if isinstance(who, Character):
            who.hunger = who.thirst = 24
        who.move_current = who.move_max
        _tell(skill, "feast", who)


_SKY_STEPS = (SKY_CLOUDLESS, SKY_CLOUDY, SKY_RAINING, SKY_LIGHTNING)
"""Dal cielo sereno alla tempesta: `better` scende di un passo, `worse` sale di uno."""


@spell_handler("control_weather")
def control_weather(skill: LoaderSkill, caster: Creature, target: Creature, level: int) -> None:
    """Controllo del tempo (controlla tempo `meglio|peggio`): solo all'aperto, il cielo migliora o peggiora di un passo e
    lo sentono tutti quelli all'aperto. shortcut: un passo alla volta, non fino alla tempesta in un colpo."""
    word = (CAST_REST.get() or ("",))[0].lower()
    if word not in ("better", "worse", "meglio", "peggio"):
        _tell(skill, "usage", caster)
        return
    weather = get_weather()
    if not is_outside(caster.room) or weather is None:
        _tell(skill, "outdoors_only", caster)
        return
    new = max(SKY_CLOUDLESS, min(SKY_LIGHTNING, _SKY_STEPS.index(weather.sky) + (-1 if word in ("better", "meglio") else 1)))
    if new == weather.sky:
        _tell(skill, "no_change", caster)
        return
    weather.sky = new
    caster.srv.send_weather([Event(f"skill:{skill.skill_id}.sky.{new}")])  # type: ignore[attr-defined]


@spell_handler("ventriloquate")
def ventriloquate(skill: LoaderSkill, caster: Creature, target: Creature, level: int) -> None:
    """`ventriloquo bersaglio testo`: se il bersaglio fallisce il tiro salvezza i presenti lo sentono dire il testo; se lo
    supera sentono che qualcuno lo fa sembrare (senza sapere chi). shortcut: "contro controllo" usa il tiro `spell`."""
    text = " ".join(CAST_REST.get()[1:])
    if not text:
        _tell(skill, "usage", caster)
        return
    key = "hear.safe" if saves_spell(target, "spell") else "hear.fooled"
    caster.room.echo(f"skill:{skill.skill_id}.{key}", target=target.name, message=text)
    _tell(skill, "said" if key == "hear.fooled" else "failed", caster)
