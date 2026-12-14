"""Gli agganci dell'estensione al nucleo (solo `pachimud.api`): sincronizza il clan all'ingresso in gioco e fa la manutenzione all'avvio."""

from typing import Any

from sqlalchemy import delete

from pachimud.api import character_deleter, model_module, on_event
from pachimud.extras.clan import rules, service
from pachimud.extras.clan.models import ClanMember


async def on_enter(character: Any) -> None:
    """All'ingresso in gioco: carica sul personaggio la sua posizione nel clan e avvisa delle note del diario non lette."""
    srv = character.srv
    await service.sync_online(srv, character.name)
    if found := await service.membership(srv, character.name):
        if found[0].social_level < rules.ASPIRANT and (unread := sum(n.id > found[0].diary_read for n in await service.diary(srv, found[1].id))):
            character.tell(character.t("commands.clan.diary.unread", count=unread))


async def maintenance(srv: Any) -> None:
    """Al riavvio: via i mercenari di clan e, di sabato, l'elezione dei Capiclan (manuale 8.4.3 e 8.4.4); un DB non ancora migrato non impedisce l'avvio."""
    await service.startup_maintenance(srv)


@character_deleter
async def delete_membership(session: Any, name_key: str) -> None:
    """Alla cancellazione del personaggio: via la sua appartenenza al clan (un altro account che riusa il nome non deve ereditarla)."""
    await session.execute(delete(ClanMember).where(ClanMember.name_key == name_key))


def setup() -> None:
    """Idempotente: puo' essere richiamata dalla ricarica a caldo delle estensioni."""
    model_module("pachimud.extras.clan.models")
    on_event("enter", on_enter)
    on_event("startup", maintenance)
