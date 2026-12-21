from pachimud.character.character import Character
from pachimud.character.leveling import exp_for, gain_level, guildmaster_in_room
from pachimud.character.saving import is_immortal
from pachimud.command.registry import command
from pachimud.config.balance import balance

GROUP = "leveling"
GROUP_DESCRIPTION = "Livelli"


@command("gain")
def gain_cmd(character: Character, *_: str) -> None:
    """In gilda: sale di livello nelle classi che il maestro presente insegna (come le gilde: il maestro deve
    avere almeno `balance.skills.teacher_margin` livelli piu' dell'allievo)."""
    if not character.player or is_immortal(character):
        return
    masters = guildmaster_in_room(character)
    taught = [(m, cid) for m in masters for cid in m.teaches_class_ids if cid in character.levels]
    if not taught:
        character.message(character.t("commands.leveling.gain.errors.no_guildmaster"))
        return
    for master, cid in taught:
        level = character.levels[cid]
        if level >= master.level - balance.skills.teacher_margin:
            character.message(character.t("commands.leveling.gain.errors.cannot_train", master=master.name))
        elif (needed := exp_for(character, cid, level + 1)) is not None and character.experience < needed:
            character.message(character.t("commands.leveling.gain.errors.not_ready", master=master.name))
        else:
            gain_level(character, cid)
