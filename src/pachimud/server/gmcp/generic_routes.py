"""Le richieste `<Pacchetto>.Get`: rimandano lo stato corrente del pacchetto, anche se il client non lo ha chiesto con `Core.Supports.*`."""

from typing import Any, Callable

from . import comm, effects, items, people, schemas, skills
from .dispatcher import gmcp_router
from .state import STATE_PACKAGES


def reply_to_get(package: str, payload: Callable[[Any], Any]) -> None:
    """Registra `<package>.Get`: risponde con `payload(player)` anche se il client non ha chiesto il pacchetto (e' una richiesta)."""

    def handler(player: Any, data: schemas.GMCPBaseModel) -> None:
        """Rimanda `package` al client (niente prima del login)."""
        if getattr(player, "character", None) is not None:
            if (reply := payload(player)) is not None:
                player.gmcp_sent[package] = reply  # il giro periodico non lo rimanda subito dopo
                player.send_gmcp(package, reply, force=True)

    gmcp_router.route(f"{package}.Get", schemas.GMCPBaseModel)(handler)


for _name, _payload in STATE_PACKAGES.items():
    reply_to_get(_name, _payload)


def _logged_in(player: Any) -> bool:
    """Il giocatore ha un personaggio (prima del login le richieste non rispondono)."""
    return getattr(player, "character", None) is not None


@gmcp_router.route("Char.Items.Inv", schemas.GMCPBaseModel)
def handle_items_inv(player: Any, data: schemas.GMCPBaseModel) -> None:
    """Il client chiede l'inventario: `Char.Items.List` con `location: "inv"`."""
    if _logged_in(player):
        items.send_inventory(player, force=True)


@gmcp_router.route("Char.Items.Room", schemas.GMCPBaseModel)
def handle_items_room(player: Any, data: schemas.GMCPBaseModel) -> None:
    """Il client chiede gli oggetti a terra: `Char.Items.List` con `location: "room"`."""
    if _logged_in(player):
        items.send_room(player, force=True)


@gmcp_router.route("Char.Items.Contents", schemas.ItemsContents)
def handle_items_contents(player: Any, data: schemas.ItemsContents) -> None:
    """Il client chiede il contenuto di un contenitore: `Char.Items.List` con `location: "rep<id>"`."""
    if _logged_in(player):
        items.send_contents(player, data.value)


@gmcp_router.route("Char.Equipment.Get", schemas.GMCPBaseModel)
def handle_equipment_get(player: Any, data: schemas.GMCPBaseModel) -> None:
    """Il client chiede cio' che indossa: `Char.Equipment.List`."""
    if _logged_in(player):
        items.send_equipment(player, force=True)


@gmcp_router.route("Char.Effects.Get", schemas.GMCPBaseModel)
def handle_effects_get(player: Any, data: schemas.GMCPBaseModel) -> None:
    """Il client chiede gli effetti attivi: `Char.Effects.List`."""
    if _logged_in(player):
        effects.send_effects(player, force=True)


@gmcp_router.route("Char.Defences.Get", schemas.GMCPBaseModel)
def handle_defences_get(player: Any, data: schemas.GMCPBaseModel) -> None:
    """Il client chiede le difese attive: `Char.Defences.List`."""
    if _logged_in(player):
        effects.send_defences(player, force=True)


@gmcp_router.route("Char.Afflictions.Get", schemas.GMCPBaseModel)
def handle_afflictions_get(player: Any, data: schemas.GMCPBaseModel) -> None:
    """Il client chiede i malanni attivi: `Char.Afflictions.List`."""
    if _logged_in(player):
        effects.send_afflictions(player, force=True)


@gmcp_router.route("Char.Skills.Get", schemas.SkillsGet)
def handle_skills_get(player: Any, data: schemas.SkillsGet) -> None:
    """Il client chiede i gruppi, l'elenco o la scheda delle sue abilita' (`skills.reply`)."""
    if _logged_in(player):
        skills.reply(player, data.group, data.name)


@gmcp_router.route("Room.Players.Get", schemas.GMCPBaseModel)
def handle_players_get(player: Any, data: schemas.GMCPBaseModel) -> None:
    """Il client chiede chi c'e' nella stanza: `Room.Players`."""
    if _logged_in(player):
        people.send_players(player, force=True)


@gmcp_router.route("Comm.Channel.Enable", schemas.ChannelEnable)
def handle_channel_enable(player: Any, data: schemas.ChannelEnable) -> None:
    """Il client riaccende un canale che il giocatore aveva spento (`comm.switch`)."""
    if _logged_in(player):
        comm.switch(player, data.value, True)


@gmcp_router.route("Comm.Channel.Disable", schemas.ChannelEnable)
def handle_channel_disable(player: Any, data: schemas.ChannelEnable) -> None:
    """Il client spegne un canale, come il comando che lo spegne (`comm.switch`)."""
    if _logged_in(player):
        comm.switch(player, data.value, False)


@gmcp_router.route("Comm.Channel.Players", schemas.GMCPBaseModel)
def handle_channel_players(player: Any, data: schemas.GMCPBaseModel) -> None:
    """Il client chiede chi e' collegato e su quali canali: `Comm.Channel.Players`."""
    if _logged_in(player):
        player.send_gmcp("Comm.Channel.Players", comm.channel_players(player), force=True)
