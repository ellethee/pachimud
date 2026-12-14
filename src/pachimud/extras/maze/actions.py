"""Le azioni dei trigger dei labirinti: `mpgenerate`, `mpdestroy`, `mpclean` (`docs/labirinti.md`)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from pachimud.api import trigger_action
from pachimud.extras.maze import service
from pachimud.fight.combat import group_members

if TYPE_CHECKING:
    from pachimud.trigger.engine import Ctx


def _srv(ctx: Ctx) -> Any:
    return ctx.srv or ctx.owner.srv


def _here(ctx: Ctx) -> Any:
    """La stanza del trigger: dove sta il mob, o quella dell'oggetto o della stanza."""
    return ctx.owner.room if hasattr(ctx.owner, "is_mob") else ctx.room


def _alive(ctx: Ctx) -> bool:
    """Falso se il mob del trigger e' sparito con l'istanza (le azioni dopo non girano)."""
    return not hasattr(ctx.owner, "is_mob") or ctx.owner.room is not None


@trigger_action("mpgenerate")
def mpgenerate(args: list[str], ctx: Ctx) -> bool | None:
    """`mpgenerate <modello> [<chi>]`: crea un labirinto e ci porta il gruppo di `<chi>` (default `$n`) che sta nella stanza del trigger;
    la stanza e' dove si torna. Senza nessuno da portare, o con troppe istanze, non fa nulla."""
    if not args:
        return None
    here = _here(ctx)
    key = args[1].lower() if len(args) > 1 else ""
    leader = next((c for c in here.characters_present if c is not ctx.owner and key and key in (c.name.lower(), *str(c.keywords).lower().split())), None) \
        if key else ctx.actor
    if leader is None or leader.room is not here:
        return None
    travellers = [m for m in group_members(leader) if m.room is here]
    if (instance := service.generate(_srv(ctx), args[0], here)) is None:
        return None
    for traveller in travellers:
        service.enter(traveller, instance)
    return None


@trigger_action("mpdestroy")
def mpdestroy(args: list[str], ctx: Ctx) -> bool | None:
    """`mpdestroy [<modello>]`: distrugge il labirinto in cui si trova il trigger, o con `<modello>` tutte le sue istanze. Chi e' dentro torna
    alla stanza di partenza."""
    srv = _srv(ctx)
    if args:
        targets = service.of_model(service.state(srv.zone_manager), args[0])
    else:
        found = service.instance_at(srv.zone_manager, _here(ctx).vnum)
        targets = [found] if found is not None else []
    for instance in targets:
        service.destroy(srv, instance)
    return _alive(ctx)


@trigger_action("mpclean")
def mpclean(args: list[str], ctx: Ctx) -> bool | None:
    """`mpclean`: distrugge tutti i labirinti senza giocatori dentro."""
    service.clean(_srv(ctx))
    return _alive(ctx)
