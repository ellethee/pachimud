"""`Char.Effects`, `Char.Defences`, `Char.Afflictions`: gli effetti attivi sul personaggio (magie, veleno, sonno...), con la forma delle liste di `keyed.py`.

`List {effects: [...]}`, poi `Add`, `Update` e `Remove` col messaggio che e' la riga stessa: `{id, name, expiring}`. `id` e' l'id dell'effetto in
minuscolo (`sanctuary`), `name` il nome della magia che lo mette nella lingua del giocatore, `expiring` e' vero all'ultimo tick. I tick rimasti non
si mandano: cambierebbero a ogni tick.

`Char.Defences` (le difese: `sanctuary`, `bless`...) e `Char.Afflictions` (i malanni: `blindness`, `curse`...) sono gli stessi effetti divisi in due, nella
forma dello standard IRE: `List` e' la lista nuda di `{name, desc}` (`name` e' l'id, `desc` il nome nella lingua del giocatore), `Add` una riga, `Remove` la
lista dei `name` tolti, niente `Update` (una riga cambiata si rimanda con `Add`). Un effetto e' un malanno se la magia che lo mette e' violenta (`violent`
nel file della skill), una difesa se no. Il veleno (di una magia, di un morso o di una trappola) e' un malanno come la magia `poison`; un effetto che nessuna magia mette (`SNEAK`, `FIRST_AID`...) sta solo in `Char.Effects`."""

from __future__ import annotations

from typing import TYPE_CHECKING

from pachimud.character.look import AFFECT_SKILL

from .keyed import LISTS, Rows, send_list

if TYPE_CHECKING:
    from pachimud.server.player import Player


GOOD, BAD = "defence", "affliction"
"""Le due classi di effetti oltre a `Char.Effects`."""


def effect_rows(player: Player, kind: str | None = None) -> Rows:
    """Una riga per ogni effetto attivo; con `kind` (`GOOD`, `BAD`) solo quelli di quella classe. Il nome e' quello della magia che lo mette nella
    lingua del giocatore, altrimenti l'id con gli spazi."""
    manager = getattr(player.server, "skill_manager", None)
    rows: Rows = {}
    for effect, ticks in player.character.affects.items():
        skill = (manager.skills.get(AFFECT_SKILL.get(effect, "")) or manager.affect_skill(effect)) if manager else None  # il veleno di un morso o di una trappola e' quello della magia
        if kind and (skill is None or (BAD if skill.violent else GOOD) != kind):
            continue
        eid = effect.lower()
        name = skill.title(player.language, player.server.cfg.default_language) if skill else effect.replace("_", " ").lower()
        rows[eid] = {"id": eid, "name": name, "expiring": ticks <= 1}
    return rows


def ire_rows(rows: Rows) -> Rows:
    """Le righe di `effect_rows` nella forma IRE: `{name: id, desc: nome nella lingua del giocatore}`."""
    return {eid: {"name": eid, "desc": row["name"]} for eid, row in rows.items()}


def send_effects(player: Player, force: bool = False) -> None:
    """`Char.Effects`: la lista o la differenza dall'ultima volta."""
    send_list(player, "Char.Effects", effect_rows(player), list_field="effects", row_field=None, force=force)


def send_defences(player: Player, force: bool = False) -> None:
    """`Char.Defences`: come `send_effects`, solo le difese."""
    send_list(player, "Char.Defences", ire_rows(effect_rows(player, GOOD)), ire="name", force=force)


def send_afflictions(player: Player, force: bool = False) -> None:
    """`Char.Afflictions`: come `send_effects`, solo i malanni."""
    send_list(player, "Char.Afflictions", ire_rows(effect_rows(player, BAD)), ire="name", force=force)


LISTS["Char.Effects"], LISTS["Char.Defences"], LISTS["Char.Afflictions"] = send_effects, send_defences, send_afflictions
