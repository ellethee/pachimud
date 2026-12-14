"""Lo schema YAML dei trasporti pubblici (file `transport*.yaml` nella cartella della zona)."""

from typing import Literal

from pydantic import BaseModel, Field, model_validator

KEYWORDS = {"coach": "carrozza coach", "ferry": "battello ferry"}
"""Le parole con cui si sale (`enter <parola>`) se la linea non ne ha di sue."""


class LoaderTransport(BaseModel):
    """Una linea: un mezzo (una stanza col flag `TRANSPORT`) che va avanti e indietro lungo una lista di fermate."""

    id: str = Field(pattern=r"^\w+$")
    """Unico nel mondo (`linea1`)."""
    name: str
    """Il nome mostrato (`Linea 1`)."""
    kind: Literal["coach", "ferry"] = "coach"
    """`coach` carrozza, `ferry` battello."""
    vehicle_room: int
    """Vnum della stanza del mezzo (deve avere il flag `TRANSPORT`): chi sale ci resta finche' non scende."""
    stops: list[int] = Field(min_length=2)
    """Vnum delle stanze delle fermate, nell'ordine del percorso: il mezzo va dalla prima all'ultima e torna indietro."""
    stop_seconds: int = Field(default=10, ge=1)
    """Quanti secondi reali resta fermo a ogni fermata (il manuale dice solo «qualche secondo»: e' una scelta di chi costruisce)."""
    fare: int = Field(default=0, ge=0)
    """Monete d'oro per salire (il manuale non parla di tariffe: 0, gratis, se non indicata)."""
    keywords: str = ""
    """Le parole con cui si sale (vuoto: quelle del tipo, `carrozza coach` o `battello ferry`)."""

    @model_validator(mode="after")
    def _check(self) -> "LoaderTransport":
        if self.vehicle_room in self.stops:
            raise ValueError("la stanza del mezzo non puo' essere una fermata")
        self.keywords = self.keywords or KEYWORDS[self.kind]
        return self


class LoaderTransportsFile(BaseModel):
    """Un file `transport*.yaml`."""

    transports: list[LoaderTransport] = []
