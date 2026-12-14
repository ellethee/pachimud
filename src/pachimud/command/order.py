"""`order`: chi ha dei seguaci affascinati puo' dar loro ordini."""

from pachimud.character.creature import Creature
from pachimud.character.saving import is_immortal
from pachimud.common.helpers.target import get_character_target
from pachimud.fight.combat import set_wait, violence_pulses

from .registry import execute_command, command

GROUP = "fight"
GROUP_DESCRIPTION = "Combattimento"


def _obey(ch: Creature, follower: Creature, text: str) -> None:
    """Il seguace esegue il comando come se lo avesse scritto lui (`quit` solo se l'ordine viene da un immortale)."""
    name, *args = text.split()
    if follower.ridden_by is ch and name in ("follow", "seguo") and args[:1] in (["rider"], ["cavaliere"]):
        args = [ch.name]  # `ordino <cavalcatura> segui cavaliere`
    if name == "quit" and not is_immortal(ch):
        ch.message(ch.t("commands.fight.order.errors.quit"))
        return
    ch.message(ch.t("commands.fight.order.ok"))
    execute_command(follower, name, *args)


@command("order")
def order_cmd(character: Creature, *words: str) -> None:
    """`order <chi|followers> <comando>`: un seguace affascinato obbedisce, gli altri ti guardano indifferenti."""
    ch = character
    if len(words) < 2:
        ch.message(ch.t("commands.fight.order.errors.usage"))
        return
    who, text = words[0], " ".join(words[1:])
    everyone_ = who.lower() in ("follower", "followers")
    victim = None if everyone_ else get_character_target(ch, who)
    if victim is None and not everyone_:
        ch.message(ch.t("commands.fight.order.errors.not_here"))
    elif victim is ch:
        ch.message(ch.t("commands.fight.order.errors.self"))
    elif ch.is_affected("CHARM"):
        ch.message(ch.t("commands.fight.order.errors.charmed"))
    elif victim is not None:
        victim.message(victim.t("commands.fight.order.you", master=ch.name, order=text))
        ch.room.echo("commands.fight.order.room", exclude=[ch, victim], player=ch.name, target=victim.name)
        if victim.ridden_by is ch or (victim.following is ch and victim.is_affected("CHARM")):  # la cavalcatura obbedisce a chi la monta
            _obey(ch, victim, text)
            set_wait(victim, (19 - ch.charisma) * violence_pulses(ch))  # dopo: l'ordine pesa sull'azione seguente del seguace
        else:
            ch.room.echo("commands.fight.order.indifferent", exclude=[victim], player=victim.name)
            victim.message(victim.t("commands.fight.order.indifferent_me"))
    else:
        ch.room.echo("commands.fight.order.room_all", exclude=[ch], player=ch.name, order=text)
        loyal = [f for f in ch.followers if f.room is ch.room and f.is_affected("CHARM")]
        if not loyal:
            ch.message(ch.t("commands.fight.order.errors.nobody"))
        for follower in loyal:
            _obey(ch, follower, text)
