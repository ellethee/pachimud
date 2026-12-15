"""Quali pacchetti GMCP il client ha chiesto di ricevere (`Core.Supports.*`)."""


def package_supported(package: str, supports: set[str]) -> bool:
    """True se `package` si può inviare: `Core.*` sempre; gli altri se il client supporta il pacchetto
    stesso o un suo genitore (chi supporta `char` riceve `Char.Vitals`, ma non `Room.Info`)."""
    name = package.lower()
    if name == "core" or name.startswith("core."):
        return True
    return any(name == s or name.startswith(s + ".") for s in supports)


SUPPORT_PACKAGES = frozenset({
    "char.base", "char.affects", "char.eq", "char.inv", "char.groups", "char.dpm", "char.death", "char.sri", "world.time", "world.weather",
    "char.stats", "char.look", "room.chars", "room.objs", "shop.objs", "mp", "config.layout", "clan.war", "clan.joust",
})
"""Pacchetti (minuscoli, senza versione) che solo il client italiano chiede: bastano per riconoscerlo."""
