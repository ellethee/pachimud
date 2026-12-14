"""Il campo `stable:` di un mob stalliere (manuale del giocatore 9.4.3-9.4.4): le cavalcature personali che vende."""

from pydantic import BaseModel, Field

MAX_OWNED = 8
"""Le cavalcature personali al massimo per personaggio (manuale 9.4.4)."""


class StableMount(BaseModel):
    """Una cavalcatura in vendita: il mob prototipo (con il flag `PERSONAL_MOUNT`) e il prezzo."""

    mob: int
    """Vnum del mob che diventa la cavalcatura."""
    price: int = Field(ge=0)
    """Monete d'oro (il manuale non dice i prezzi: li scrive chi costruisce); riacquistata da morta costa la meta'."""


class StableProto(BaseModel):
    """Le regole di uno stalliere. I requisiti del manuale sono Cavalcare «almeno Perfetto» e la quest «I finimenti di una cavalcatura»."""

    mounts: list[StableMount] = Field(min_length=1)
    min_ride: int = Field(default=86, ge=0, le=100)
    """Percentuale minima di `ride` («Perfetto»: il manuale non dice a quale percentuale corrisponda; 86 e' il livello «superba»)."""
    quest: str | None = None
    """Id della quest di zona da aver completato («I finimenti di una cavalcatura»: il manuale non dice quale quest sia). `None`: nessuna."""
    name_cost: int = Field(default=0, ge=0)
    """Monete per dare un nome con `cavalcatura nome` (il manuale non dice la cifra)."""
    color_cost: int = Field(default=0, ge=0)
    """Monete per cambiare colore con `cavalcatura colore` (il manuale non dice la cifra)."""
