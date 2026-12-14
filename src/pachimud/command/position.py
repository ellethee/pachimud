from pachimud.character.creature import Creature
from pachimud.command.args import MaybeCritter
from pachimud.command.registry import command
from pachimud.common.helpers.target import get_param

GROUP = "position"
GROUP_DESCRIPTION = "Posizione"


@command("wake")
def wake_cmd(character: Creature, target: MaybeCritter, *_: str) -> None:
    """Fa svegliare il giocatore."""
    target = target or character
    params = get_param(character, target)
    is_self = target is character
    if target.is_awake:
        character.message(
            character.t(f"commands.position.wake.{'player' if is_self else 'target'}.already_awake", **params)
        )
        return
    if target.is_affected("SLEEP"):  # un sonno magico non si interrompe
        character.message(character.t(f"commands.position.wake.{'player' if is_self else 'target'}.cant_wake", **params))
        return
    target.is_awake = True
    if is_self:
        character.qrm(
            to_me="commands.position.wake.player.start",
            to_room="commands.position.wake.room.start",
            params=params,
        )
    else:
        character.qrm(
            to_me="commands.position.wake.player.start_by_target",
            to_target=(target, "commands.position.wake.target.start"),
            to_room="commands.position.wake.room.start_by_player",
            params=params,
        )
