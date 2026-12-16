"""Messaggi di colpo: livelli di danno, verbo del tipo di arma e punto colpito. Tipi d'attacco, punti colpiti e
soglie stanno in `definitions/tables/attacks.yaml`, a strati (`config/tables.py`); i testi nei cataloghi di traduzione."""

from __future__ import annotations

from random import randint
from typing import TYPE_CHECKING

from pydantic import BaseModel, Field

from pachimud.character.compose import Composed
from pachimud.config import tables
from pachimud.zone.room.room import seen_as

if TYPE_CHECKING:
    from pachimud.character.creature import Creature
    from pachimud.object.object import Object


class AttacksFile(BaseModel):
    """`tables/attacks.yaml`: tipi d'attacco, punti colpiti e soglie di danno."""

    attacks: dict[int, str] = Field(default_factory=dict)
    """`weapon_type` dell'arma -> tipo d'attacco (testi `fight.attack.<tipo>.*`)."""
    locations: list[str] = Field(default_factory=list)
    """I punti colpiti (testi `fight.hitloc.<punto>`)."""
    favoured: list[str] = Field(default_factory=list)
    """I punti che escono piu' spesso: se il primo tiro non ne prende uno si tira di nuovo."""
    damage_levels: list[int] = Field(default_factory=list)
    """Le soglie di danno di ogni livello di messaggio (testi `fight.dam.<livello>.*`), crescenti."""


ATTACKS: dict[int, str] = {}
"""`value[3]` dell'arma -> nome del tipo di attacco; ogni altro valore (e le mani nude) e' `hit`. Questa e le tabelle
sotto si aggiornano sul posto a ogni caricamento del catalogo."""
LOCATIONS: list[str] = []
_FAVOURED: set[str] = set()
_DAMAGE_LIMITS: list[int] = []


def _install(table: AttacksFile) -> None:
    """Copia il catalogo letto nelle strutture del modulo."""
    ATTACKS.clear()
    ATTACKS.update(table.attacks)
    LOCATIONS[:] = table.locations
    _FAVOURED.clear()
    _FAVOURED.update(table.favoured)
    _DAMAGE_LIMITS[:] = table.damage_levels


tables.register("attacks", AttacksFile, _install)


def attack_name(weapon: Object | None) -> str:
    """Il tipo di attacco dell'arma (`hit` a mani nude o per un tipo sconosciuto)."""
    return ATTACKS.get(getattr(weapon.proto, "weapon_type", -1), "hit") if weapon is not None else "hit"


def level(dam: int) -> int:
    """Il livello del messaggio (0 manca ... 8 devasta), con le soglie di `damage_levels`."""
    return next((i for i, top in enumerate(_DAMAGE_LIMITS) if dam <= top), len(_DAMAGE_LIMITS))


def hit_location() -> str:
    """Punto colpito a caso, con piu' probabilita' per quelli di `favoured` (corpo, petto e stomaco)."""
    loc = randint(0, len(LOCATIONS) - 1)
    if LOCATIONS[loc] not in _FAVOURED:
        loc = randint(0, len(LOCATIONS) - 1)
    return LOCATIONS[loc]


def send(ch: Creature, victim: Creature, dam: int, attack: str = "hit", far: bool = False) -> None:
    """Manda a chi colpisce, alla vittima e alla stanza il testo di `dam` danni inflitti con `attack`, nella lingua di ognuno.
    `far`: colpo a distanza, chi colpisce lo legge da un'altra stanza: lo vedono lui e la stanza della vittima."""
    lvl, loc = level(dam), hit_location()
    viewers = [ch, *(c for c in victim.room.characters_present if c is not ch)] if far else ch.room.characters_present
    composed = Composed()  # il testo si compone una volta per lingua, ruolo e nomi visti (non per destinatario)
    for viewer in viewers:
        if not getattr(viewer, "receives_messages", True):  # un mob senza trigger: il testo non lo legge nessuno, non si compone
            continue
        who = "you" if viewer is ch else "victim" if viewer is victim else "room"
        player, target = seen_as(viewer, ch), seen_as(viewer, victim)

        def build(viewer: Creature = viewer, who: str = who, player: str = player, target: str = target) -> str:
            """Compone il testo del colpo per `viewer`, nella sua lingua, con i nomi e il punto colpito."""
            return viewer.t(
                f"fight.dam.{lvl}.{who}", player=player, target=target,
                target_gender=victim.gender, verb3=viewer.t(f"fight.attack.{attack}.verb3"),
                verb2=viewer.t(f"fight.attack.{attack}.verb2"), noun=viewer.t(f"fight.attack.{attack}.noun"),
                loc=viewer.t(f"fight.hitloc.{loc}"),
            )

        viewer.message(composed.text(viewer, f"fight.dam.{lvl}.{who}", (player, target), build))
