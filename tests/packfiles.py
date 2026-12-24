"""Dove stanno i file dei pacchetti di contenuti nei test: `classic` comprende `base`, quindi una skill puo' essere in una cartella o nell'altra."""

from pathlib import Path

from pachimud.packs import classic
from pachimud.skill.schema.loader_skill import LoaderSkill

CLASSIC_ROOTS: list[Path] = list(classic.definitions_path)
"""Le cartelle di contenuti del pacchetto `classic` nell'ordine in cui si applicano (prima `base`)."""


def pack_file(kind: str, name: str) -> Path:
    """Il file `<kind>/<name>.yaml` (`skills`, `classes`, `races`) nell'ultima cartella di `classic` che lo ha (se manca, il percorso nell'ultima)."""
    for root in reversed(CLASSIC_ROOTS):
        if (path := root / kind / f"{name}.yaml").exists():
            return path
    return CLASSIC_ROOTS[-1] / kind / f"{name}.yaml"  # non c'e': chi legge se ne accorge (o cerca altrove, come fanno le estensioni)


def pack_skill(name: str) -> LoaderSkill:
    """La skill `name` come la vede il gioco con `classic`: a strati (`extends`) e con i livelli che le classi le danno (`skills:` delle classi)."""
    from fakes import stock_skills

    return stock_skills()[name]
