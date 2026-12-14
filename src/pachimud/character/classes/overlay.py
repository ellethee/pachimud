"""Le "fette" che una classe porta alle razze e alle skill (`races`, `race_choices`, `skills` di `LoaderClass`).

Una classe di un pacchetto o di un'estensione dichiara da sola chi la ammette e a che livello impara le magie, senza riscrivere i file
di razza e di skill. Le fette si applicano ai dati grezzi letti a strati, prima della validazione, e **non sostituiscono mai** quanto
la razza o la skill scrive gia' per quella classe (`class_max_level[<classe>]`, `levels[<classe>]`): vince il file piu' specifico.
"""

from pathlib import Path
from typing import Any

from pachimud.config.layers import load_layered


def load_class_overlays(roots: list[Path]) -> dict[str, dict[str, Any]]:
    """I dati grezzi delle classi attive (non `disabled`) di ogni cartella di contenuti, per id."""
    return {cid: data for cid, data in load_layered(roots, "classes", "class_id", on_error=lambda p, e: None).items() if not data.get("disabled")}


def apply_race_overlay(race_id: str, race: dict[str, Any], classes: dict[str, dict[str, Any]]) -> None:
    """Aggiunge ai dati grezzi di una razza i livelli massimi e le combinazioni delle classi che la nominano (chiave `race_id` o jolly `"*"`).

    Una razza senza `class_max_level` (nessun limite) o senza `class_choices` non si tocca: aggiungere una voce la ridurrebbe a quella sola."""
    for cid, cls in classes.items():
        races = cls.get("races") or {}
        level = races.get(race_id, races.get("*"))
        table = race.get("class_max_level")
        if level is not None and table and cid not in table:
            table[cid] = level
        choices = cls.get("race_choices") or {}
        combos = choices.get(race_id) or choices.get("*") or []
        current = race.get("class_choices")
        if current:
            current.extend(c for c in combos if c not in current)


def apply_skill_overlay(skill_id: str, skill: dict[str, Any], classes: dict[str, dict[str, Any]]) -> None:
    """Aggiunge ai `levels` di una skill il livello a cui ogni classe la impara (`skills` della classe), se la skill non lo dice gia'."""
    for cid, cls in classes.items():
        level = (cls.get("skills") or {}).get(skill_id)
        if level is not None:
            skill.setdefault("levels", {}).setdefault(cid, level)
