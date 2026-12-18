"""Lingue parlate: chi parla una lingua che sa poco storpia le parole, chi ascolta la capisce secondo quanto
la conosce. Le lingue sono abilita' `lang_<nome>`; `speaks` e' quella in cui si parla (`player.speaks`)."""

from __future__ import annotations

from random import randint
from typing import TYPE_CHECKING

from pachimud.character.saving import is_immortal
from pachimud.config.balance import balance

if TYPE_CHECKING:
    from pachimud.character.character import Character
    from pachimud.character.creature import Creature

LANGUAGES = ("common", "elvish", "halfling", "dwarvish", "orcish", "giantish", "ogre", "gnomish",
             "necromantic", "draconic", "reptilian", "planar", "ancient", "mixed")
"""Le lingue parlate, comprese Necromantica, Draconica, Rettiloide,
Extra-planare, Antica, Mista), con le abilita' `lang_<nome>`. `gnomish` e' la Runica."""
RANDOM_WORDS = (
    "argle", "bargle", "glop", "glyph", "hussamah", "rodina", "mustafah", "angina", "il", "fribble", "fnort", "frobozz", "zarp",
    "ripple", "yrk", "yid", "yerf", "oork", "grapple", "rosso", "blu", "tu", "me", "ftagn", "hastur", "brob", "gnort", "lram",
    "truck", "uccidi", "cthulhu", "huzzah", "acetacitacilicio", "idroxipropilene", "summah", "hummah", "biscotti", "ema", "voglia",
    "wadapatang", "pterodactilo", "frob", "yuma", "gomma", "lo-pan", "sushi", "yaya", "yoyodine", "yaazr", "bipsnop",
)
"""Le parole che prendono il posto di quelle che non si riesce a pronunciare."""


def learned(ch: Creature, language: str) -> int:
    """La percentuale con cui `ch` conosce `language`."""
    return getattr(ch, "skill_percentages", {}).get(f"lang_{language}", 0)


def spoken(ch: Creature, text: str) -> str:
    """Il testo come esce di bocca a `ch`: ogni parola riesce con probabilita' legata a quanto conosce la lingua in cui parla, o
    e' una parola a caso (un immortale parla sempre bene)."""
    if is_immortal(ch):
        return text
    percent = learned(ch, getattr(ch, "speaks", "common"))
    return " ".join(w if randint(1, 75 + len(w)) < percent else RANDOM_WORDS[randint(0, 49)] for w in text.split())


def always_understands(listener: Creature, speaker: Creature) -> bool:
    """Chi capisce sempre, e sente il testo com'e' stato detto: mob, immortali (anche se parla un immortale), chi ha `ESP`
    (il potere psionico) o `COMP_LANGUAGES` e chiunque in una zona `civilized`."""
    room = listener.room
    return (listener.is_mob or is_immortal(listener) or is_immortal(speaker)
            or listener.is_affected("COMP_LANGUAGES") or listener.is_affected("ESP")
            or bool(getattr(getattr(room, "zone", None), "civilized", False)))  # zona `civilized`: si parla in Comune


def understands(listener: Creature, speaker: Creature, text: str) -> bool:
    """Se `listener` capisce `speaker`: chi `always_understands` sempre; altrimenti un tiro sulla sua conoscenza della lingua
    usata. Nel calcolo di `diff` conta solo la prima parola, meno una per parola."""
    if always_understands(listener, speaker):
        return True
    words = text.split()
    diff = (len(words[0]) if words else 0) - len(words)
    return randint(1, max(diff, 1)) < learned(listener, getattr(speaker, "speaks", "common"))


def language_tag(listener: Creature, speaker: Creature) -> str:
    """`conoscenza idiomi`: ` [lingua]` se `listener` ha l'abilita' e `speaker` non parla in Comune, altrimenti vuoto."""
    language = getattr(speaker, "speaks", "common")
    if language == "common" or not getattr(listener, "skill_percentages", {}).get("language_lore", 0):
        return ""
    return f" [{language}]"


def starting_language(ch: Character, language: str) -> None:
    """Parla (e sa al `balance.character.default_language_percent`) la lingua della razza."""
    ch.speaks = language
    ch.skill_percentages[f"lang_{language}"] = balance.character.default_language_percent
