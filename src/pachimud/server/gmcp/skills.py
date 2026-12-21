"""`Char.Skills` (forma IRE): le abilita' e le magie che il personaggio conosce, su richiesta (non si manda da solo).

- `Char.Skills.Get {}` -> `Char.Skills.Groups [{id, name}]`: i gruppi (`spell`, `skill`).
- `Char.Skills.Get {group}` -> `Char.Skills.List {group, list, desc, ids, learned}`: array paralleli, `list` i nomi (nella lingua del giocatore), `desc` le
  descrizioni, `ids` gli id, `learned` le percentuali (0-100; di piu' dello standard IRE).
- `Char.Skills.Get {group, name}` -> `Char.Skills.Info {group, skill, info}`: la descrizione (`name` e' il nome o l'id)."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pachimud.server.player import Player
    from pachimud.skill.schema.loader_skill import LoaderSkill

GROUPS = ("spell", "skill")
"""I gruppi: il `kind` delle voci (`LoaderSkill.kind`)."""


def _known(player: Player, group: str) -> list[LoaderSkill]:
    """Le voci del gruppo `group` che il personaggio conosce, in ordine alfabetico."""
    known = player.character.srv.skill_manager.known(player.character)
    return sorted((s for s in known if s.kind == group), key=lambda s: s.name)


def reply(player: Player, group: str | None, name: str | None) -> None:
    """Risponde a `Char.Skills.Get`: i gruppi, l'elenco di un gruppo o la scheda di una voce (niente se il gruppo o la voce non ci sono)."""
    if group is None:
        player.send_gmcp("Char.Skills.Groups", [{"id": g, "name": player.t(f"gmcp.skill_group.{g}")} for g in GROUPS], force=True)
        return
    group = group.lower()
    if group not in GROUPS:
        return
    skills, lang, default = _known(player, group), player.language, player.server.cfg.default_language
    if name is None:
        learned = player.character.skill_percentages
        player.send_gmcp("Char.Skills.List", {
            "group": group, "list": [s.title(lang, default) for s in skills], "desc": [s.description for s in skills],
            "ids": [s.skill_id for s in skills], "learned": [learned.get(s.skill_id, 0) for s in skills],
        }, force=True)
    elif skill := next((s for s in skills if name.lower() in (s.skill_id, *s.names(), s.title(lang, default).lower())), None):
        player.send_gmcp("Char.Skills.Info", {"group": group, "skill": skill.title(lang, default), "info": skill.description}, force=True)
