"""Esecuzione dei social e loro registrazione come comandi."""

from logging import getLogger

from pachimud.character.creature import Creature
from pachimud.character.enums import Position
from pachimud.common.helpers.target import get_character_target
from pachimud.zone.room.room import can_see, seen_as

from .loader import Social
from pachimud.command.registry import COMMANDS, command
from pachimud.command.layers import apply_aliases

log = getLogger(__name__)

GROUP = "social_actions"


def _lang(creature: Creature) -> str | None:
    return creature.player.language if creature.player else None


def _text(social: Social, key: str, to: Creature) -> str | None:
    """Il testo `key` nella lingua di `to`, con i nomi come li vede lui (`$n` chi agisce, `$N` il bersaglio)."""
    default = getattr(getattr(to.srv, "cfg", None), "default_language", "en")
    return social.text(key, _lang(to), default)


def _say(social: Social, key: str, to: Creature, actor: Creature, victim: Creature | None = None) -> None:
    """Manda a `to` il testo `key` (se c'e'), con `$n` e `$N` sostituiti; chi non vede `actor` non riceve i social `hide`."""
    text = _text(social, key, to)
    if not text or (to.player is None and not getattr(to, "triggers", None)):  # un mob con trigger "vede" (act)
        return
    if social.hide and to is not actor and not can_see(to, actor):
        return
    text = text.replace("$n", seen_as(to, actor)).replace("$N", seen_as(to, victim) if victim else "")
    to.message(text)


def run_social(character: Creature, social: Social, words: tuple[str, ...]) -> None:
    """Senza bersaglio i testi `no_arg`; con un bersaglio presente quelli `found` (a chi agisce, alla stanza, al
    bersaglio), se manca `not_found`, se e' lui stesso `auto`."""
    has_target = social.text("found", None) is not None
    room = character.room
    others = [c for c in room.characters_present if c is not character]
    if not words or not has_target:
        _say(social, "no_arg", character, character)
        for other in others:
            _say(social, "others_no_arg", other, character)
        return
    victim = get_character_target(character, words[0])
    if victim is None:
        _say(social, "not_found", character, character)
    elif victim is character:
        _say(social, "auto", character, character)
        for other in others:
            _say(social, "others_auto", other, character)
    elif victim.position < Position(social.victim_min_position):
        character.message(character.t("commands.social_actions.bad_position", target=victim.name))
    else:
        _say(social, "found", character, character, victim)
        for other in others:
            if other is victim:
                _say(social, "victim_found", other, character, victim)
            else:
                _say(social, "others_found", other, character, victim)


def register_socials(socials: dict[str, Social]) -> int:
    """Registra ogni social come comando (gruppo `social_actions`); un nome gia' preso da un comando vero non si tocca.
    Ritorna quanti ne ha registrati. Da chiamare dopo `discover_commands`: i social si cercano per ultimi nelle abbreviazioni."""

    count = 0
    for name, social in socials.items():
        names = [n for n in (name, *social.aliases) if n not in COMMANDS]
        if not names:
            continue
        try:
            position = Position[social.position.upper()]
        except KeyError:
            log.warning("Social '%s': posizione sconosciuta '%s'", name, social.position)
            continue

        def social_cmd(character: Creature, *words: str, _social: Social = social) -> None:
            """Un social (emote predefinito)."""
            run_social(character, _social, words)

        social_cmd.__name__ = f"social_{names[0]}"
        command(names[0], aliases=tuple(names[1:]), group=GROUP, group_description="Social", min_position=position,
                description=f"{names[0]}")(social_cmd)
        count += 1

    apply_aliases()  # alias di lingua (italiani) dei social appena registrati
    return count
