"""L'odio dei mob: aggiungere, togliere, controllare e trovare chi si odia.

Un mob che viene colpito (di persona o da lontano) si ricorda di chi l'ha fatto e, quando se lo trova davanti con la vita sopra
la meta', lo attacca. Si ricorda solo in memoria, non si salva: se il server riparte tutti
dimenticano. Un giocatore e' riconosciuto anche dopo un rientro, per nome.

shortcut: mancano gli odi di categoria (razza, sesso, classe...). L'odio non muove: insegue chi e' fuggito dal combattimento
(`mob/behavior.py`) e chi ha sparato da lontano (`charging`)."""

from __future__ import annotations

from random import randint  # noqa: F401 - tenuto per i test che fissano il tiro
from typing import TYPE_CHECKING

from pachimud.character.character import Character
from pachimud.character.saving import is_immortal
from pachimud.zone.room.flag_helpers import room_has_flag
from pachimud.zone.room.room import can_see
from pachimud.character.riding import is_humanoid
from pachimud.fight import combat
from pachimud.character.race.kinds import is_kind

if TYPE_CHECKING:
    from pachimud.character.creature import Creature

PEACEFUL = "PEACEFUL"


def same_clan(a: Creature, b: Creature) -> bool:
    """I due hanno lo stesso `clan_id`: non si attaccano ne' si odiano."""
    clan = getattr(a, "clan_id", None)
    return clan is not None and clan == getattr(b, "clan_id", None)


def hates(mob: Creature, target: Creature) -> bool:
    """`Hates`: `mob` odia `target` (la stessa creatura, o un giocatore con lo stesso nome)."""
    if mob is target:
        return False
    return any(ref is target or (isinstance(target, Character) and isinstance(ref, Character) and ref.name == target.name)
               for ref in getattr(mob, "hated", ()))


def add_hated(mob: Creature, target: Creature | None) -> bool:
    """`mob` si mette a odiare `target`, ma solo se lo vede; un giocatore (che non e' un mob) non odia, e non ci si
    odia da soli. Ritorna se `target` e' (adesso) odiato."""
    if target is None or mob is target or not mob.is_mob or not hasattr(mob, "hated") or same_clan(mob, target) or room_has_flag(mob, "NO_OPINIONS"):
        return False
    if hates(mob, target):
        return True
    if mob.room is None or target.room is None or not can_see(mob, target):
        return False
    mob.hated.insert(0, target)  # type: ignore[attr-defined]
    if is_immortal(target):
        target.message(target.t("fight.hatred.immortal_hated"))
    return True


def rem_hated(mob: Creature, target: Creature) -> bool:
    """`mob` smette di odiare `target`; ritorna se lo odiava."""
    hated = getattr(mob, "hated", None)
    if not hated:
        return False
    keep = [ref for ref in hated if not (ref is target or (isinstance(target, Character) and isinstance(ref, Character) and ref.name == target.name))]
    changed = len(keep) != len(hated)
    hated[:] = keep
    if changed and is_immortal(target):
        target.message(target.t("fight.hatred.immortal_forgiven"))
    return changed


def forget(target: Creature) -> None:
    """Nessun mob odia ne' insegue piu' `target` (e' morto o e' uscito dal gioco)."""
    manager = getattr(target.srv, "mob_manager", None)
    for mob in list(getattr(manager, "mobs", {}).values()):
        if getattr(mob, "quarry", None) is target:
            mob.quarry, mob.going_home = None, True
        if getattr(mob, "hated", None):
            rem_hated(mob, target)


def find_a_hatee(mob: Creature) -> Creature | None:
    """La prima creatura odiata e visibile nella stanza di `mob`."""
    if mob.room is None or not getattr(mob, "hated", None):
        return None
    return next((c for c in mob.room.characters_present if c is not mob and hates(mob, c) and can_see(mob, c)), None)


def hatred_tick(mob: Creature) -> bool:
    """L'odio nel giro dei mob: un mob con piu' di mezza vita che ha davanti un odiato lo attacca (in una
    stanza `PEACEFUL` lo sfida a uscire). Ritorna se ha agito."""

    if not getattr(mob, "hated", None) or mob.fighting or not combat.awake(mob) or mob.hit_points_current <= mob.hit_points_max // 2:
        return False
    if (victim := find_a_hatee(mob)) is None:
        return False
    from pachimud.mob.behavior import afraid_of  # in funzione: rompe un ciclo di import

    if afraid_of(mob, victim):
        return False
    if PEACEFUL in {f.upper() for f in getattr(mob.room, "flags", ())}:
        mob.room.echo("fight.hatred.challenge", exclude=[mob], player=mob.name, target=victim.name)
        return True
    if is_humanoid(mob):
        mob.room.echo("fight.hatred.shout", exclude=[mob], player=mob.name)
    elif is_kind(mob, "animal"):
        mob.room.echo("fight.hatred.roar", exclude=[mob], player=mob.name)
    combat.hit(mob, victim)
    return True
