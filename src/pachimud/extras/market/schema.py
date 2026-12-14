"""Il campo YAML `market:` degli oggetti (registrato con `object_field`)."""

from pydantic import BaseModel, ConfigDict, Field


class MarketProto(BaseModel):
    """Regole del mercato di un oggetto di mercato: come si produce e quanti punti mercato vale.

    Le ricette si scoprono giocando: stanno qui, nei dati dell'oggetto che si ottiene."""

    model_config = ConfigDict(extra="forbid")

    role: int = Field(default=1, ge=1, le=8)
    """Ruolo di mercato minimo per produrlo con `mercato produco` (1 Ricercatore ... 8 Mercante)."""
    ingredients: dict[int, int] = {}
    """Vnum del componente -> quantita', consumati dalla bancarella; vuoto: e' una materia prima (si raccoglie, non si produce)."""
    points: int = Field(default=1, ge=0)
    """Punti mercato che vale raccoglierlo o produrlo; anche comprarlo o venderlo, ma solo se e' nuovo."""
