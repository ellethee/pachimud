"""Caricamento dei social: `tables/socials.yaml` (testi) e `tables/socials.<lingua>.yaml` (traduzioni)."""

from pathlib import Path

from pydantic import BaseModel, Field

from pachimud.config.loader import load_yaml

KEYS = ("no_arg", "others_no_arg", "found", "others_found", "victim_found", "not_found", "auto", "others_auto")
"""I testi di un social, nell'ordine del file."""


class Social(BaseModel):
    """Un social: come si chiama, da che posizione si usa e i suoi testi per lingua (`$n` chi agisce, `$N` il bersaglio)."""

    aliases: list[str] = []
    position: str = "resting"
    """Posizione minima di chi agisce (nome di `Position`)."""
    victim_min_position: int = 0
    """Posizione minima del bersaglio (numero di `Position`)."""
    hide: bool = False
    """Non lo vede chi non vede chi agisce ."""
    messages: dict[str, dict[str, str]] = Field(default_factory=dict)

    def text(self, key: str, lang: str | None, default: str = "en") -> str | None:
        """Il testo `key` nella lingua `lang`, poi in `default`, poi in una qualsiasi."""
        for code in (lang, default, *self.messages):
            if code and (text := self.messages.get(code, {}).get(key)):
                return text
        return None


def load_socials(roots: list[Path]) -> dict[str, Social]:
    """Legge `tables/socials.yaml` e `tables/socials.<lingua>.yaml` da ogni cartella: un social con lo stesso nome sostituisce,
    le traduzioni si aggiungono ai testi gia' presenti."""
    socials: dict[str, Social] = {}
    for root in roots:
        folder = root / "tables"
        if (base := folder / "socials.yaml").is_file():
            socials.update({name: Social.model_validate(raw) for name, raw in load_yaml(base, dict).items()})
        for path in sorted(folder.glob("socials.*.yaml")):
            lang = path.name.split(".")[1]
            for name, texts in load_yaml(path, dict).items():
                if name in socials:
                    socials[name].messages.setdefault(lang, {}).update(texts)
    return socials
