"""Lo schema YAML dei trasporti pubblici (file `transport*.yaml` nella cartella della zona)."""

from typing import Literal

from pydantic import BaseModel, Field, model_validator

KEYWORDS = {"coach": "carrozza coach", "ferry": "battello ferry"}
"""Le parole con cui si sale (`enter <parola>`) se la linea non ne ha di sue."""


class ServiceHours(BaseModel):
    """La fascia di servizio di una linea, in ore di gioco: aperta da `open` fino a `close` escluso (se `close` e' prima di `open`
    passa la mezzanotte)."""

    open: int = Field(ge=0, le=23)
    close: int = Field(ge=0, le=24)

    def covers(self, hour: int) -> bool:
        """L'ora `hour` (0-23) e' di servizio."""
        if self.open < self.close:
            return self.open <= hour < self.close
        return hour >= self.open or hour < self.close

    @model_validator(mode="after")
    def _check(self) -> "ServiceHours":
        if self.open == self.close:
            raise ValueError("`open` e `close` devono essere diversi (senza `hours` la linea gira sempre)")
        return self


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
    travel: int = Field(default=0, ge=0)
    """Secondi reali di viaggio fra una fermata e l'altra; 0: il mezzo arriva subito."""
    legs: list[int] = []
    """I secondi di viaggio tratta per tratta (uno in meno delle fermate, nell'ordine di `stops`, uguali nei due versi); se
    ci sono valgono al posto di `travel`."""
    hours: ServiceHours | None = None
    """L'orario di servizio; senza, la linea gira sempre."""

    @model_validator(mode="after")
    def _check(self) -> "LoaderTransport":
        if self.vehicle_room in self.stops:
            raise ValueError("la stanza del mezzo non puo' essere una fermata")
        if self.legs and (len(self.legs) != len(self.stops) - 1 or min(self.legs) < 0):
            raise ValueError("`legs` deve avere un tempo (non negativo) per ogni tratta: uno in meno delle fermate")
        self.keywords = self.keywords or KEYWORDS[self.kind]
        return self


class LoaderTransportsFile(BaseModel):
    """Un file `transport*.yaml`."""

    transports: list[LoaderTransport] = []
