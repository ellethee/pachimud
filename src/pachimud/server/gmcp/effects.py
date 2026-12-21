"""`Char.Effects`: gli effetti attivi sul personaggio (magie, veleno, sonno...), con la forma delle liste di `keyed.py`.

`List {effects: [...]}`, poi `Add`, `Update` e `Remove` col messaggio che e' la riga stessa: `{id, name, expiring}`. `id` e' l'id dell'effetto in
minuscolo (`sanctuary`), `name` il nome della magia che lo mette nella lingua del giocatore, `expiring` e' vero all'ultimo tick. I tick rimasti non
si mandano: cambierebbero a ogni tick."""

from __future__ import annotations

from typing import TYPE_CHECKING

from .keyed import LISTS, Rows, send_list

if TYPE_CHECKING:
    from pachimud.server.player import Player


def _title(player: Player, effect: str) -> str:
    """Il nome dell'effetto `effect`: quello della magia che lo mette (nella lingua del giocatore), altrimenti l'id con gli spazi."""
    manager = getattr(player.server, "skill_manager", None)
    skill = manager.affect_skill(effect) if manager else None
    return skill.title(player.language, player.server.cfg.default_language) if skill else effect.replace("_", " ").lower()


def effect_rows(player: Player) -> Rows:
    """Una riga per ogni effetto attivo. Il nome dell'ultimo invio si riusa (cercare la magia scorre tutte le abilita')."""
    sent = player.gmcp_sent.get("Char.Effects") or {}
    rows: Rows = {}
    for effect, ticks in player.character.affects.items():
        eid = effect.lower()
        rows[eid] = {"id": eid, "name": sent[eid]["name"] if eid in sent else _title(player, effect), "expiring": ticks <= 1}
    return rows


def send_effects(player: Player, force: bool = False) -> None:
    """`Char.Effects`: la lista o la differenza dall'ultima volta."""
    send_list(player, "Char.Effects", effect_rows(player), list_field="effects", row_field=None, force=force)


LISTS["Char.Effects"] = send_effects
