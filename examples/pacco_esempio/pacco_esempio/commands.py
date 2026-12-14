"""Un comando nuovo (`@command`): `fischia` fa fischiare chi lo scrive e ne ricorda il numero nello stato per personaggio."""

from pachimud.character.character import Character  # a runtime: l'iniezione degli argomenti legge i type hint
from pachimud.api import command


@command("fischia", description="Fischietta un motivetto.\nusage: fischia")
def fischia(character: Character) -> None:
    """Il personaggio fischietta un motivetto; la stanza lo sente. Il conto sta in `ch.ext["pacco_esempio"]` (tabella propria)."""
    character.ext["pacco_esempio"].whistles += 1
    character.qrm(to_me="pacco_esempio.fischia.you", to_room="pacco_esempio.fischia.room")
