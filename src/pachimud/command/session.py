from pachimud.character.creature import Creature
from pachimud.character.enums import Position
from pachimud.command.registry import command
from pachimud.hooks import quit_block

GROUP = "session"
GROUP_DESCRIPTION = "Sessione"


@command("quit")
def quit_cmd(character: Creature, *_: str) -> None:
    """Esce dal gioco: il personaggio viene salvato e tolto dal mondo, niente link dead."""
    player = character.player
    if player is None:
        return
    if getattr(character, "affects", None) and character.is_affected("CHARM"):  # chi e' affascinato non lascia il padrone uscendo
        character.message(character.t("commands.session.quit.errors.charmed"))
        return
    if character.position < Position.STUNNED:  # uscire da morenti vuol dire morire
        character.message(character.t("commands.session.quit.errors.dying"))
        character.die()
        return
    if character.is_fighting:
        character.message(character.t("commands.session.quit.errors.fighting"))
        return

    if (reason := quit_block(character)) is not None:  # per esempio durante una sfida non si esce dal gioco
        character.message(character.t(reason))
        return
    character.message(character.t("commands.session.quit.player.start"))
    character.room.echo("commands.session.quit.room.start", exclude=[character], actor=character, player=character.name)
    player.quitting = True
    player.goodbye("quit")
    player.writer.close()


@command("afk")
def afk_cmd(character: Creature, *_: str) -> None:
    """Segna il personaggio come lontano dalla tastiera: scrivere un comando lo toglie."""
    if character.is_mob:
        return
    character.afk = True
    character.qrm(to_me="commands.session.afk.player.start", to_room="commands.session.afk.room.start")
