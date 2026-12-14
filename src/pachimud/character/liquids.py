"""I liquidi di `DRINKCON`, in `definitions/tables/liquids.yaml`."""

from pathlib import Path

from pydantic import BaseModel

from pachimud.config.loader import load_yaml


class Liquid(BaseModel):
    """Effetto di un'unita' di liquido e suo nome per lingua."""

    drunk: int = 0
    full: int = 0
    thirst: int = 0
    names: dict[str, str] = {}

    def name(self, lang: str | None, default: str = "en") -> str:
        """Il nome nella lingua `lang`, poi in `default`, poi in una qualsiasi."""
        return self.names.get(lang or "") or self.names.get(default) or next(iter(self.names.values()), "?")


def load_liquids(roots: list[Path]) -> dict[str, Liquid]:
    """Legge `tables/liquids.yaml` da ogni cartella: i liquidi si sommano, uno con lo stesso nome sostituisce."""
    liquids: dict[str, Liquid] = {}
    for root in roots:
        path = root / "tables" / "liquids.yaml"
        if path.is_file():
            liquids.update({k: Liquid.model_validate(v) for k, v in load_yaml(path, dict).items()})
    return liquids
