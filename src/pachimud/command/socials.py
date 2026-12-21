from logging import getLogger

from pachimud.config.balance import balance
from pachimud.character.creature import Creature
from pachimud.character.soundproof import apply_soundproof, check_soundproof
from pachimud.character.speech import always_understands, language_tag, spoken, understands
from pachimud.common.helpers.target import get_character_target
from pachimud.common.helpers.tasks import spawn
from pachimud.npc.dialogue import Busy


from pachimud.server.gmcp.comm import send_text
from pachimud.zone.room.room import seen_as

from .registry import command
from pachimud.zone.room.room import can_see
from pachimud.character.saving import is_immortal
from pachimud.trigger import engine

log = getLogger(__name__)

GROUP = "socials"
GROUP_DESCRIPTION = "Comunicazione"


def room_message(
    character: "Creature",
    key: str,
    **params,
):
    """Manda `key` a chi e' nella stanza, tradotto nella lingua di ciascun destinatario."""
    if character.room.is_void:
        return
    for obj in (
        o for o in character.room.characters_present if o != character
    ):
        args = {**params, **{k: seen_as(obj, character) for k in ("sender",) if k in params}}
        obj.message(obj.t(key, **args))


def find_tell_target(character: "Creature", name: str) -> "Creature | None":
    """Chi e' nella stanza, poi un giocatore collegato di nome `name` (anche abbreviato) che si vede."""

    if (found := get_character_target(character, name)) is not None:
        return found
    for player in list(getattr(character.srv, "pcs", {}).values()):
        other = getattr(player, "character", None)
        if other is not None and other.name.lower().startswith(name.lower()) and can_see(character, other):
            return other
    return None


@command("tell")
def tell(character: "Creature", target: str | None = None, *message: str) -> None:
    """Invia un messaggio privato a un altro giocatore (anche lontano, nella stessa zona).
    usage: tell <bersaglio> <messaggio>
    """

    from .channels import _same_zone, refuse_listener  # in funzione: rompe un ciclo di import

    if apply_soundproof(character):
        return
    if not target or not message:
        character.message(character.t("commands.socials.tell.help.usage"))
        return
    target_obj = find_tell_target(character, target.lower())
    if not target_obj:
        character.message(character.t("commands.socials.tell.errors.not_found"))
        return
    if target_obj is character:
        character.message(character.t("commands.socials.tell.errors.self"))
        return
    if refuse_listener(character, target_obj):
        return
    if not _same_zone(character, target_obj) and not is_immortal(character):
        character.message(character.t("commands.socials.tell.errors.too_far"))
        return
    text = " ".join(message)
    target_obj.last_teller = character.name
    heard = target_obj.t("commands.socials.tell.target.message", sender=seen_as(target_obj, character), message=text)
    target_obj.tell(heard)
    send_text(target_obj, f"tell {character.name}", character.name, heard)
    sent = character.t("commands.socials.tell.player.sent", target=target_obj.name, message=text,
                       afk=character.t("commands.socials.tell.player.afk") if target_obj.afk else "")
    character.tell(sent)
    send_text(character, f"tell {target_obj.name}", character.name, sent)
    for other in character.room.characters_present:
        if other is not character and other is not target_obj:
            other.message(other.t("commands.socials.tell.room.message", sender=seen_as(other, character), target=target_obj.name))
    if target_obj.is_mob and target_obj.is_awake:

        if engine.fire(target_obj, "tell", character, text):  # trigger `tell`: risponde lo script, non l'LLM
            return
    if character.player is not None and character.player.server.dialogue.can_reply(target_obj):
        # la risposta arriva quando l'LLM ha finito: il comando non aspetta
        spawn(npc_answer(character, target_obj, text))


@command("reply")
def reply(character: "Creature", *message: str) -> None:
    """Risponde all'ultimo che ti ha scritto con `tell` (estensione).
    usage: reply <messaggio>
    """
    if not character.last_teller:
        character.message(character.t("commands.socials.reply.errors.nobody"))
    elif not message:
        character.message(character.t("commands.socials.reply.help.usage"))
    else:
        tell(character, character.last_teller, *message)


async def npc_answer(speaker: "Creature", mob: "Creature", text: str) -> None:
    """Risposta del `mob` a un `tell` di `speaker` (vedi `npc.dialogue`); niente se nel frattempo si sono separati."""
    player = speaker.player
    try:
        reply = await player.server.dialogue.reply(mob, speaker.name, text, player.language or player.server.cfg.default_language)
    except Busy:
        speaker.message(speaker.t("commands.socials.tell.errors.npc_busy", target=mob.name))
        return
    if speaker.player is not player or speaker.room.is_void or speaker.room is not mob.room:
        return  # il giocatore si e' scollegato o e' andato via
    if reply is None:
        speaker.message(speaker.t("commands.socials.tell.errors.npc_silent", target=mob.name))
        return
    line = speaker.t("commands.socials.tell.target.message", sender=mob.name, message=reply)
    speaker.tell(line)
    send_text(speaker, f"tell {mob.name}", mob.name, line)


@command("say")
def say(character: "Creature", *message: str) -> None:
    """Dice qualcosa a tutti nella stanza, nella lingua che parli (`speak`): chi la conosce poco storpia le parole e chi non la
    conosce abbastanza non capisce.
    usage: say <messaggio>
    """
    if not message:
        character.message(character.t("commands.socials.say.help.usage"))
        return
    if apply_soundproof(character):
        return
    text = " ".join(message)
    heard = text if character.is_mob else spoken(character, text)  # shortcut: un mob parla sempre bene (non ha abilita')
    for listener in character.room.characters_present:
        if listener is character:
            continue
        sender = seen_as(listener, character) + language_tag(listener, character)
        if always_understands(listener, character):
            line = listener.t("commands.socials.say.room.message", sender=sender, message=text)
        elif character.is_mob or understands(listener, character, text):
            line = listener.t("commands.socials.say.room.message", sender=sender, message=heard)
        else:
            line = listener.t("commands.socials.say.room.unknown", sender=sender)
        listener.message(line)
        send_text(listener, "say", seen_as(listener, character), line)
    line = character.t("commands.socials.say.player.message", sender=character.name, message=text)
    character.message(line)
    send_text(character, "say", character.name, line)

    engine.say(character.room, character, text)  # trigger `speech` dei mob presenti


@command("emote")
def emote(character: "Creature", *message: str) -> None:
    """Descrive un'azione tua alla stanza: `emote sorride` mostra "<nome> sorride".
    usage: emote <azione>
    """
    if check_soundproof(character):
        return
    if not message:
        character.message(character.t("commands.socials.emote.errors.what"))
        return
    text = " ".join(message)
    room_message(character, "commands.socials.emote.room.message", sender=character.name, message=text)
    character.message(character.t("commands.socials.emote.player.message", sender=character.name, message=text))


@command("speak")
def speak(character: "Creature", language: str | None = None, *_: str) -> None:
    """Cambia la lingua in cui parli: common, elvish, halfling, dwarvish, orcish, giantish, ogre, gnomish.
    usage: speak <lingua>
    """
    if not language:
        character.message(character.t("commands.socials.speak.errors.which"))
    elif (chosen := next((name for name in balance.character.languages if name in language.lower()), None)) is None:
        character.message(character.t("commands.socials.speak.errors.unknown"))
    else:
        character.speaks = chosen  # non controlla se la sai
        character.message(character.t("commands.socials.speak.player.done", language=chosen))


@command("echo")
def echo(character: "Creature", *message: str) -> None:
    """Invia un messaggio a tutti nella stessa stanza senza traduzione.
    usage: echo <messaggio>
    """
    if not message:
        character.message(character.t("commands.socials.echo.help.usage"))
        return
    room_message(character, "commands.socials.echo.room.message", sender=character.name, message=" ".join(message))
    character.message(
        character.t("commands.socials.echo.player.message", sender=character.name, message=" ".join(message))
    )
