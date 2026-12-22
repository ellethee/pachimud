"""Canali e comunicazioni: shout, gossip, auction, commune, whisper, ask e i loro interruttori."""

from pachimud.common.helpers.online import find_online, online_characters
from pachimud.character.character import Character
from pachimud.character.creature import Creature
from pachimud.character.enums import Position
from pachimud.character.preferences import pref_flags
from pachimud.character.saving import is_immortal, max_level
from pachimud.character.soundproof import apply_soundproof, check_soundproof
from pachimud.common.helpers.target import get_character_target
from pachimud.config.balance import balance
from pachimud.server.gmcp.comm import send_text
from pachimud.zone.room.room import seen_as

from .registry import command
from random import randint
from pachimud.fight.combat import learn_from_mistake
from .fight_skills import _learned
from .socials import find_tell_target

GROUP = "channels"
GROUP_DESCRIPTION = "Canali"



def _listeners(ch: Creature) -> list[Creature]:
    """I giocatori collegati (non link dead) diversi da `ch`."""
    return [c for c in online_characters(ch.srv) if c is not ch]


def _same_zone(a: Creature, b: Creature) -> bool:
    return getattr(a.room, "zone", None) is getattr(b.room, "zone", None)


def _refused(ch: Creature, blocked: str | None = None) -> bool:
    """I rifiuti comuni dei canali: il personaggio con l'interruttore `blocked` o charmed, silenziato (soundproof)."""
    if blocked and blocked in pref_flags(ch):
        ch.message(ch.t(f"commands.channels.errors.{blocked}"))
        return True
    if apply_soundproof(ch):
        return True
    if getattr(ch.srv, "silence", False) and ch.is_affected("POLY_SELF") and not is_immortal(ch):
        ch.message(ch.t("commands.channels.errors.silenced"))
        return True
    if ch.following is not None and ch.is_affected("CHARM") and not is_immortal(ch):
        ch.message(ch.t("commands.channels.errors.charmed"))
        return True
    return False


def _send(ch: Creature, channel: str, text: str, recipients: list[Creature]) -> None:
    """Mostra `text` a chi parla (`self`) e ai destinatari (`other`, con il nome come lo vede ciascuno)."""
    line = ch.t(f"commands.channels.{channel}.player.said", message=text)
    ch.tell(line)
    send_text(ch, channel, ch.name, line)
    for other in recipients:
        line = other.t(f"commands.channels.{channel}.other.said", sender=seen_as(other, ch), message=text)
        other.tell(line)
        send_text(other, channel, seen_as(other, ch), line)


@command("shout")
def shout(character: Creature, *message: str) -> None:
    """Grida a tutto il gioco (costa mana e movimento).
    usage: shout <messaggio>
    """
    if "noshout" in pref_flags(character):
        character.message(character.t("commands.channels.errors.noshout"))
        return
    if _refused(character):
        return
    if not is_immortal(character) and (character.move_current < balance.channels.shout_cost or character.mana_current < balance.channels.shout_cost):
        character.message(character.t("commands.channels.shout.errors.tired"))
        return
    if not message:
        character.message(character.t("commands.channels.shout.errors.what"))
        return
    text = " ".join(message)
    character.room.echo("commands.channels.shout.room.raise", exclude=[character], actor=character, sender=character.name)
    if not is_immortal(character):
        character.move_current -= balance.channels.shout_cost
        character.mana_current -= balance.channels.shout_cost
    others = [o for o in _listeners(character) if "noshout" not in pref_flags(o) and "deaf" not in pref_flags(o) and not check_soundproof(o)]
    _send(character, "shout", text, others)


@command("gossip")
def gossip(character: Creature, *message: str) -> None:
    """Parla sul canale di zona (solo chi e' nella stessa zona, e gli immortali).
    usage: gossip <messaggio>
    """
    if "noshout" in pref_flags(character):
        character.message(character.t("commands.channels.errors.noshout"))
        return
    if _refused(character):
        return
    if not message:
        character.message(character.t("commands.channels.gossip.errors.what"))
        return
    others = [
        o for o in _listeners(character)
        if "nogossip" not in pref_flags(o) and not check_soundproof(o)
        and (_same_zone(character, o) or is_immortal(o) or is_immortal(character))
    ]
    _send(character, "gossip", " ".join(message), others)


@command("auction")
def auction(character: Creature, *message: str) -> None:
    """Annuncia sul canale delle aste (come `gossip`, per chi non l'ha spento con `noauction`).
    usage: auction <messaggio>
    """
    if "noshout" in pref_flags(character):
        character.message(character.t("commands.channels.errors.noshout"))
        return
    if _refused(character):
        return
    if not message:
        character.message(character.t("commands.channels.auction.errors.what"))
        return
    others = [
        o for o in _listeners(character)
        if "noshout" not in pref_flags(o) and "noauction" not in pref_flags(o) and not check_soundproof(o)
        and (_same_zone(character, o) or is_immortal(o) or is_immortal(character))
    ]
    _send(character, "auction", " ".join(message), others)


@command("commune")
def commune(character: Creature, *message: str) -> None:
    """Comunica fra gli immortali.
    usage: commune <messaggio>
    """
    if not is_immortal(character):
        character.message(character.t("errors.level_required"))
        return
    if not message:
        character.message(character.t("commands.channels.commune.errors.what"))
        return
    others = [o for o in _listeners(character) if is_immortal(o) and "noshout" not in pref_flags(o)]
    _send(character, "commune", " ".join(message), others)


def _private(character: Creature, kind: str, words: tuple[str, ...]) -> None:
    """`whisper` e `ask`: a qualcuno nella stanza, con i controlli di `tell`."""
    if apply_soundproof(character):
        return
    if len(words) < 2:
        character.message(character.t(f"commands.channels.{kind}.errors.usage"))
        return
    victim = get_character_target(character, words[0])
    text = " ".join(words[1:])
    if victim is None:
        character.message(character.t("commands.channels.errors.not_here"))
    elif victim is character:
        character.qrm(to_me=f"commands.channels.{kind}.player.self", to_room=f"commands.channels.{kind}.room.self")
    elif refuse_listener(character, victim):
        return
    else:
        heard = victim.t(f"commands.channels.{kind}.target.said", sender=seen_as(victim, character), message=text)
        victim.tell(heard)
        send_text(victim, f"{kind} {character.name}", character.name, heard)  # come `tell`: l'id nomina l'altro
        sent = character.t(f"commands.channels.{kind}.player.said", target=victim.name, message=text,
                           afk=character.t("commands.channels.afk") if getattr(victim, "afk", False) else "")
        character.tell(sent)
        send_text(character, f"{kind} {victim.name}", character.name, sent)
        for other in character.room.characters_present:
            if other is not character and other is not victim:
                other.tell(other.t(f"commands.channels.{kind}.room.said", sender=seen_as(other, character), target=victim.name))


def refuse_listener(speaker: Creature, victim: Creature) -> bool:
    """I rifiuti di `tell`/`whisper`/`ask`: bersaglio che dorme, che non ascolta (`notell`), link dead o senza udito."""
    if victim.position == Position.SLEEPING and not is_immortal(speaker):
        speaker.message(speaker.t("commands.channels.errors.sleeping"))
    elif "notell" in pref_flags(victim) and (not is_immortal(speaker) or (is_immortal(victim) and max_level(speaker) < max_level(victim))):
        speaker.message(speaker.t("commands.channels.errors.notell", target=victim.name))
    elif isinstance(victim, Character) and victim.player is None:
        speaker.message(speaker.t("linkdead.cannot_hear", target=victim.name))
    elif check_soundproof(victim):
        speaker.message(speaker.t("soundproof.cannot_hear", target=victim.name))
    else:
        return False
    return True


@command("whisper")
def whisper(character: Creature, *words: str) -> None:
    """Sussurra a qualcuno nella stanza (gli altri sentono solo che lo fai).
    usage: whisper <bersaglio> <messaggio>
    """
    _private(character, "whisper", words)


@command("ask")
def ask(character: Creature, *words: str) -> None:
    """Fa una domanda a qualcuno nella stanza.
    usage: ask <bersaglio> <domanda>
    """
    _private(character, "ask", words)


def _toggle(character: Creature, flag: str, words: tuple[str, ...] = ()) -> None:
    """Accende o spegne l'interruttore `flag` del personaggio; con un argomento solo gli dei possono farlo
    a un altro."""
    prefs = getattr(character, "preferences", None)
    if prefs is None:
        return
    if words:
        character.message(character.t(f"commands.channels.{flag}.errors.only_gods"))
    elif flag in prefs:
        prefs.remove(flag)
        character.message(character.t(f"commands.channels.{flag}.player.hear"))
    else:
        prefs.append(flag)
        character.message(character.t(f"commands.channels.{flag}.player.mute"))




@command("noshout")
def noshout(character: Creature, name: str | None = None, *_: str) -> None:
    """Senza argomenti non ascolta (o torna ad ascoltare) gli urli; con un giocatore, un dio gli toglie o gli ridà la parola.
    usage: noshout [giocatore]
    """
    if not is_immortal(character):
        character.message(character.t("errors.level_required"))
        return
    if not name:
        _toggle(character, "noshout")
        return
    target = find_online(character.srv, name, prefix=True)
    if target is None:
        character.message(character.t("commands.channels.noshout.errors.not_found"))
    elif max_level(target) >= max_level(character):
        character.message(character.t("commands.channels.noshout.errors.object", target=target.name))
    elif max_level(character) < balance.levels.creator:
        character.message(character.t("commands.channels.noshout.errors.sorry"))
    elif "noshout" in target.preferences:
        target.preferences.remove("noshout")
        target.message(target.t("commands.channels.noshout.target.hear"))
        character.message(character.t("commands.channels.noshout.player.removed"))
    else:
        target.preferences.append("noshout")
        target.message(target.t("commands.channels.noshout.target.mute"))
        character.message(character.t("commands.channels.noshout.player.set"))




@command("sending")
def sending(character: Creature, name: str | None = None, *message: str) -> None:
    """Un messaggio telepatico a chiunque nel mondo si veda, con l'abilita' `sending` o `messenger`.
    usage: sending <giocatore> <messaggio>
    """

    ch = character
    skill = max(("sending", "messenger"), key=lambda s: _learned(ch, s))
    if not name or not message:  # senza bersaglio o testo non si paga mana ne' si tira l'abilita'
        ch.message(ch.t("skill:sending.errors.usage"))
    elif ch.is_affected("FEEBLEMIND"):
        ch.message(ch.t("skill:sending.errors.feeble"))
    elif not _learned(ch, skill):
        ch.message(ch.t("skill:sending.errors.unskilled"))
    elif ch.mana_current < balance.channels.sending_mana and not is_immortal(ch):
        ch.message(ch.t("skill:sending.errors.mana"))
    elif _learned(ch, skill) < randint(1, 101):
        ch.message(ch.t("skill:sending.errors.fail"))
        if not is_immortal(ch):
            ch.mana_current -= 3
        learn_from_mistake(ch, skill)
    else:
        if not is_immortal(ch):
            ch.mana_current -= balance.channels.sending_mana
        victim = find_tell_target(ch, name.lower())
        if victim is None or (victim.is_mob and getattr(victim, "player", None) is None):
            ch.message(ch.t("skill:sending.errors.not_found"))
        elif check_soundproof(victim):
            ch.message(ch.t("skill:sending.errors.soundproof"))
        elif "notell" in pref_flags(victim) and not is_immortal(ch):
            ch.message(ch.t("skill:sending.errors.notell"))
        elif isinstance(victim, Character) and victim.player is None:
            ch.message(ch.t("skill:sending.errors.linkdead"))
        else:
            text = " ".join(message)
            victim.tell(victim.t("skill:sending.target.received", sender=seen_as(victim, ch), message=text))
            ch.tell(ch.t("skill:sending.player.sent", target=victim.name, message=text,
                         afk=ch.t("skill:sending.afk") if getattr(victim, "afk", False) else ""))
