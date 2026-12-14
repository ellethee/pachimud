"""Gli agganci dell'estensione al nucleo (solo `pachimud.api`): lettura dei `wild*.yaml` di una zona, mappa nella stanza, file di zona per `validate`, GMCP `Wild.Info`."""

from typing import Any

from pachimud.api import area_info, gmcp_package, on_event, room_view, zone_file, zone_loader
from pachimud.character.preferences import is_on
from pachimud.config.loader import load_yaml
from pachimud.extras.wild.blocks import WildBlock, cells_of
from pachimud.extras.wild.check import check_wild
from pachimud.extras.wild.query import block_of, gmcp_info, neighbours, view_radius
from pachimud.extras.wild.schema import LoaderWildFile
from pachimud.extras.wild.spawn import spawn_wild


@zone_loader
def load_zone_wild(zone: Any, manager: Any) -> None:
    """Registra i blocchi di wild (`wild*.yaml`) della zona: le celle si creano su richiesta, tranne gli ingressi, che servono subito a far considerare la zona caricata."""
    cells = cells_of(manager.rooms)
    for wild_file in (f for path in zone.paths for f in sorted(path.rglob("wild*.yaml"))):
        for model in load_yaml(wild_file, LoaderWildFile).blocks:
            block = WildBlock(model, zone, manager)
            cells.blocks[model.block] = block
            for x, y in block.links:
                manager.rooms.get(block.vnum(x, y))


@room_view
def wild_map(room: Any, critter: Any) -> list[str]:
    """In wild la mappa attorno alla stanza, a visuale normale o ampliata (obiettivo AVVENTURIERO); le altre stanze non aggiungono
    nulla. Con `imposto senzagrafica si` al posto della mappa ci sono posizione e dintorni a parole, e l'avviso entrando e uscendo."""
    found = block_of(room)
    if is_on(critter, "senzagrafica"):
        was, critter._in_wild = getattr(critter, "_in_wild", False), found is not None
        if found is None:
            return [critter.t("commands.wild.blind.leave")] if was else []
        block, x, y = found
        around = ", ".join(f"{critter.t(f'directions.{d.name.lower()}')} {name}" for d, name in neighbours(block, x, y).items())
        lines = [] if was else [critter.t("commands.wild.blind.enter", name=block.model.name)]
        return [*lines, critter.t("commands.wild.blind.here", x=x, y=y, around=around)]
    if found is None:
        return []
    block, x, y = found
    return block.render(x, y, view_radius(critter))


@area_info
def wild_area_info(ch: Any) -> list[str] | None:
    """`area info` in wilderness: il nome del blocco; fuori dalla wild risponde il nucleo."""
    if (found := block_of(ch.room)) is None:
        return None
    return [ch.t("commands.wild.area.info.wild", name=found[0].model.name)]


def _gmcp(player: Any) -> dict[str, Any]:
    """`Wild.Info` della stanza del giocatore."""
    return gmcp_info(player.character.room)


def setup() -> None:
    """Idempotente: puo' essere richiamata dalla ricarica a caldo delle estensioni."""
    zone_file("wild", LoaderWildFile, check_wild, provides_rooms=True)
    gmcp_package("Wild.Info")(_gmcp)
    on_event("hour", spawn_wild)
