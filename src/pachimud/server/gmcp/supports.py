"""Quali pacchetti GMCP il client ha chiesto di ricevere (`Core.Supports.*`)."""


def package_supported(package: str, supports: set[str]) -> bool:
    """True se `package` si può inviare: `Core.*` sempre; gli altri se il client supporta il pacchetto
    stesso o un suo genitore (chi supporta `char` riceve `Char.Vitals`, ma non `Room.Info`)."""
    name = package.lower()
    if name == "core" or name.startswith("core."):
        return True
    return any(name == s or name.startswith(s + ".") for s in supports)


AUTO_PACKAGES = frozenset({"char.name", "char.info", "char.vitals", "char.status", "char.died", "room.info", "room.wrongdir"})
"""I pacchetti leggeri che arrivano a chi chiede il genitore (`Char`, `Room`); tutti gli altri solo a chi li nomina."""


def package_wanted(package: str, supports: set[str]) -> bool:
    """True se il client vuole ricevere `package`: un pacchetto `auto` basta che ne chieda il genitore (`Char`); gli altri vanno nominati
    o chiesti con un genitore di due segmenti (`Char.Items` porta `Char.Items.List`, ma `Char` non porta `Char.Items`). `Core.*` si invia sempre."""
    name = package.lower()
    if name in AUTO_PACKAGES or name.startswith("core"):
        return package_supported(name, supports)
    return any(name == s or (name.startswith(s + ".") and "." in s) for s in supports)  # un genitore di due segmenti (`Comm.Channel`) basta

