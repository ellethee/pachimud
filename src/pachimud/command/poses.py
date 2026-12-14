"""`pose`: una posa a caso fra quelle che il livello permette, nelle colonne della tabella (mago, chierico, ladro,
guerriero) delle classi che hanno `poses:`.

Le pose sono in `definitions/tables/poses.yaml` (testi inglesi) con le traduzioni in
`poses.<lingua>.yaml` (stessa forma e stesso ordine): chi non ha la sua lingua legge l'inglese."""

from __future__ import annotations

from pathlib import Path
from random import randint
from typing import Any

from pachimud.character.classes.abilities import classes_of
from pachimud.character.creature import Creature
from pachimud.character.saving import is_immortal
from pachimud.config.loader import load_yaml
from pachimud.zone.room.room import seen_as

from .registry import command

GROUP = "misc"
GROUP_DESCRIPTION = "Comandi vari"
IMMORTAL_LEVEL = 50
"""`LOW_IMMORTAL - 1`: un immortale posa come un mortale di quel livello."""
HE = {"male": ("his", "him"), "female": ("her", "her"), "other": ("its", "it")}


def load_poses(roots: list[Path]) -> list[dict[str, Any]]:
    """Legge `tables/poses.yaml` (l'ultima cartella che lo ha vince) e `tables/poses.<lingua>.yaml` (si aggiungono ai testi)."""
    poses: list[dict[str, Any]] = []
    for root in roots:
        folder = root / "tables"
        if (base := folder / "poses.yaml").is_file():
            poses = load_yaml(base, list)
    for root in roots:
        for path in sorted((root / "tables").glob("poses.*.yaml")):
            lang = path.name.split(".")[1]
            for pose, texts in zip(poses, load_yaml(path, list)):
                pose["messages"].setdefault(lang, {}).update(texts.get("messages", {}).get(lang, texts))
    return poses


def _text(pose: dict[str, Any], lang: str | None, default: str, cls: str, key: str) -> str:
    messages = pose["messages"]
    return (messages.get(lang or "") or messages.get(default) or messages["en"])[cls][key]


def _fill(text: str, actor: Creature, viewer: Creature) -> str:
    """`$n` il nome come lo vede `viewer`, `$s` e `$m` il pronome di chi posa (inglese)."""
    his, him = HE[actor.gender]
    return text.replace("$mself", f"{him}self").replace("$m", him).replace("$s", his).replace("$n", seen_as(viewer, actor))


@command("pose")
def pose_cmd(character: Creature, *_: str) -> None:
    """Fai una posa: ogni livello ne ha di diverse, per mago, chierico, ladro e guerriero."""
    ch = character
    cfg = getattr(ch.srv, "cfg", None)
    poses = load_poses(list(cfg.definition_roots)) if cfg else []
    own: dict[str, int] = {}
    for cid, cls in classes_of(ch).items():  # la colonna della classe, al livello nella classe
        if cls.poses:
            own[cls.poses] = max(own.get(cls.poses, 0), ch.levels.get(cid, 0))
    columns = list(poses[0]["messages"]["en"]) if poses else []
    levels = {c: (IMMORTAL_LEVEL if is_immortal(ch) else own.get(c, 0)) for c in columns}
    usable = [c for c, lv in levels.items() if poses and lv > poses[0]["level"]]
    if ch.is_mob or not poses:
        ch.message(ch.t("commands.misc.pose.errors.pardon"))
    elif not usable:
        ch.message(ch.t("commands.misc.pose.errors.none"))
    else:
        cls = usable[randint(0, len(usable) - 1)]
        candidates = [p for p in poses if p["level"] < levels[cls]]
        pose = candidates[randint(0, len(candidates) - 1)]
        default = getattr(cfg, "default_language", "en")
        for viewer in ch.room.characters_present:
            lang = viewer.player.language if viewer.player else None
            key = "poser" if viewer is ch else "room"
            viewer.message(_fill(_text(pose, lang, default, cls, key), ch, viewer))
