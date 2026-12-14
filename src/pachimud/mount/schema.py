"""Il campo `stable:` di un mob stalliere (manuale del giocatore 9.4.3-9.4.4): le cavalcature personali che vende."""

from typing import Literal

from pydantic import BaseModel, Field

MAX_OWNED = 8
"""Le cavalcature personali al massimo per personaggio (manuale 9.4.4)."""


class StableMount(BaseModel):
    """Una cavalcatura in vendita: il mob prototipo (con il flag `PERSONAL_MOUNT`) e il prezzo."""

    mob: int
    """Vnum del mob che diventa la cavalcatura."""
    price: int = Field(ge=0)
    """Monete d'oro (il manuale non dice i prezzi: li scrive chi costruisce); riacquistata da morta costa la meta'."""
    rent: int = Field(default=0, ge=0)
    """Monete per ora di gioco con `cavalcatura affitto`; 0 = non si affitta."""


class HarnessItem(BaseModel):
    """Un finimento in vendita (`cavalcatura equipaggiamento`): uno per tipo su ogni cavalcatura, il nuovo sostituisce il vecchio."""

    id: str = Field(pattern=r"^[a-z0-9_]+$")
    slot: Literal["saddle", "barding", "bags"]
    name: dict[str, str] = Field(min_length=1)
    """Nome per lingua, es. `{it: una sella di cuoio, en: a leather saddle}`."""
    price: int = Field(ge=0)
    hp: int = Field(default=0, ge=0)
    mv: int = Field(default=0, ge=0)
    armor: int = Field(default=0, ge=0)
    """Miglioramento della classe d'armatura della cavalcatura."""
    ride: int = Field(default=0, ge=0, le=100)
    """Punti aggiunti a «Combattere a cavallo» di chi la monta (solo se la conosce)."""
    carry: int = Field(default=0, ge=0)
    """Peso in piu' che il padrone porta mentre e' in sella."""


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
    gear: list[HarnessItem] = []
    """I finimenti in vendita."""
    insurance_percent: int = Field(default=20, ge=0, le=100)
    """Costo dell'assicurazione in banca, in percentuale del prezzo della cavalcatura."""
    rune_hp: int = Field(default=20, ge=0)
    rune_mv: int = Field(default=20, ge=0)
    """Punti ferita e movimento che ogni runa (estensione `runes`) aggiunge per sempre."""
    max_runes: int = Field(default=5, ge=0)
    """Rune al massimo su una cavalcatura."""
