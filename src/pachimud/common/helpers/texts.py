"""Testi lunghi del gioco (`news`, `credits`, `info`, `wizlist`) in `definitions/texts/<nome>.<lingua>.txt`."""

from pathlib import Path


def read_text(roots: list[Path], name: str, lang: str | None, default: str = "en") -> str | None:
    """Il testo `name` nella lingua `lang`, poi in `default`, poi senza lingua (`<nome>.txt`): lo strato di contenuti piu'
    in fondo alla lista vince; `None` se non esiste."""
    for suffix in (f".{lang}" if lang else None, f".{default}", ""):
        if suffix is None:
            continue
        for root in reversed(roots):
            path = root / "texts" / f"{name}{suffix}.txt"
            if path.is_file():
                return path.read_text(encoding="utf-8").rstrip("\n")
    return None
