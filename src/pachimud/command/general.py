"""Comandi semplici: land (`atterro`), light (`luce`), compare (`confronto`), colors
(`colori`), channels (`canali`), followers (`seguaci`) ed experience (`esperienza`).

I nomi italiani sono alias in `definitions/commands/aliases.it.yaml`; i comandi stanno in coda al registro (`move_to_tail`) per non rubare le
abbreviazioni dei comandi inglesi gia' esistenti (`li` resta `list`)."""

from pachimud.character.character import Character
from pachimud.character.creature import Creature
from pachimud.character.leveling import exp_for, race_max
from pachimud.character.light import is_dark
from pachimud.object.object import Object
from pachimud.skill.effects import revert_affect
from pachimud.skill.memorize import stop_learning

from .registry import COMMANDS, command

GROUP = "general"
GROUP_DESCRIPTION = "Comandi generali"

NAMES = ("stop", "land", "light", "compare", "colors", "channels", "followers", "experience")
"""Comandi di questo modulo, da spostare in coda al registro."""
COLOR_NAMES = ("black", "red", "green", "ochre", "blue", "purple", "aqua", "light_gray", "dark_gray", "bright_red", "lime",
               "light_yellow", "electric_blue", "cyclamen", "sky_blue", "white")
"""I 16 colori, nell'ordine dei codici 00-15."""
CHANNEL_FLAGS = (("say", ""), ("gossip", "nogossip"), ("shout", "noshout"), ("auction", "noauction"), ("tell", "notell"))
"""Canali udibili: (nome, preferenza che lo spegne; vuota = sempre acceso)."""


def move_to_tail() -> None:
    """Rimette in fondo al registro i comandi di questo modulo (le abbreviazioni scelgono il primo che combacia)."""
    for name in NAMES:
        if name in COMMANDS:
            COMMANDS[name] = COMMANDS.pop(name)


@command("stop")
def stop(character: Creature, *_: str) -> None:
    """Interrompe lo studio degli incantesimi in corso (`memorize`): il pulsante `stop` del client italiano.
    usage: stop
    """
    character.message(character.t("commands.memorize.stop" if stop_learning(character) else "commands.general.stop.nothing"))


@command("land")
def land(character: Creature, *_: str) -> None:
    """Torna a terra: termina l'incantesimo di volo attivo.
    usage: land
    """
    if not character.is_affected("FLYING"):
        character.message(character.t("commands.general.land.not_flying"))
        return
    revert_affect(character, "FLYING")
    character.message(character.t("commands.general.land.done"))
    character.room.echo("commands.general.land.room", exclude=[character], actor=character, player=character.name)


@command("light")
def light(character: Creature, *_: str) -> None:
    """Dice se nella stanza c'e' almeno una sorgente di luce.
    usage: light
    """
    character.message(character.t("commands.general.light.dark" if is_dark(character.room) else "commands.general.light.lit"))


def _carried(character: Creature, word: str) -> Object | None:
    """Il primo oggetto portato o indossato con una parola chiave che inizia per `word`."""
    word = word.lower()
    for item in (*character.inventory, *character.equipped.values()):
        if any(k.startswith(word) for k in item.keywords.lower().split()):
            return item
    return None


def _power(item: Object) -> float | None:
    """Danno medio di un'arma o CA di un'armatura (a vista); `None` per gli altri oggetti."""
    kind = item.proto.object_type
    if kind == "WEAPON":
        dice, size = item.weapon_dice
        return dice * (size + 1) / 2
    return float(item.armor_class) if kind == "ARMOR" else None


@command("compare")
def compare(character: Creature, *words: str) -> None:
    """Confronta a vista due armi o due armature che porti.
    usage: compare <primo oggetto> <secondo oggetto>
    """
    t = character.t
    if len(words) < 2:
        character.message(t("commands.general.compare.usage"))
        return
    first, second = _carried(character, words[0]), _carried(character, words[1])
    if first is None or second is None:
        character.message(t("commands.general.compare.not_found"))
        return
    a, b = _power(first), _power(second)
    if a is None or b is None or first.proto.object_type != second.proto.object_type:
        character.message(t("commands.general.compare.mismatch"))
        return
    result = "better" if a > b else "worse" if a < b else "equal"
    character.message(t(f"commands.general.compare.{result}", first=first.short_description, second=second.short_description))


@command("colors")
def colors(character: Creature, *_: str) -> None:
    """Elenca i 16 colori e i codici `$cSSTT` (sfondo SS, testo TT) per colorare il testo.
    usage: colors
    """
    t = character.t
    lines = [t("commands.general.colors.header")]
    lines += [f"  {code:02d}  $c00{code:02d}{t(f'commands.general.colors.names.{name}')}$c0007" for code, name in enumerate(COLOR_NAMES)]
    lines.append(t("commands.general.colors.footer"))
    character.tell(*lines)


@command("channels")
def channels(character: Creature, *_: str) -> None:
    """Elenca i canali che senti e quelli che hai spento.
    usage: channels
    """
    prefs = getattr(character, "preferences", [])
    t = character.t
    lines = [t("commands.general.channels.header")]
    for name, flag in CHANNEL_FLAGS:
        on = not flag or flag not in prefs
        lines.append(t("commands.general.channels.row", channel=t(f"commands.general.channels.names.{name}"),
                       state=t(f"commands.general.channels.{'on' if on else 'off'}")))
    character.tell(*lines)


@command("followers")
def followers(character: Creature, *_: str) -> None:
    """Riassume i tuoi seguaci (creature affascinate o al tuo servizio): punti ferita e durata residua.
    usage: followers
    """
    t = character.t
    mine = [f for f in character.followers if f.is_mob and f.is_affected("CHARM")]
    if not mine:
        character.message(t("commands.general.followers.none"))
        return
    lines = [t("commands.general.followers.header")]
    for f in mine:
        lines.append(t("commands.general.followers.row", name=f.name, hp=f.hit_points_current, hp_max=f.hit_points_max,
                       ticks=f.affects.get("CHARM") or 0, here=t("commands.general.followers.here" if f.room is character.room else "commands.general.followers.away")))
    character.tell(*lines)


@command("experience")
def experience(character: Character, *_: str) -> None:
    """Esperienza accumulata e punti che mancano al livello successivo in ogni classe.
    usage: experience
    """
    t = character.t
    lines = [t("commands.general.experience.total", exp=character.experience)]
    for cid, level in character.levels.items():
        cls = character.class_defs.get(cid)
        name = cls.name if cls else cid
        target = exp_for(character, cid, level + 1)
        if level >= race_max(character, cid) or target is None:
            lines.append(t("commands.general.experience.max", name=name, level=level))
        else:
            lines.append(t("commands.general.experience.row", name=name, level=level, missing=max(0, target - character.experience)))
    character.tell(*lines)
