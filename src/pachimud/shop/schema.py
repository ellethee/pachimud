"""Il campo `shop:` di un mob."""

import re
from typing import Literal, Optional

from pydantic import BaseModel, field_validator

from pachimud.common.helpers.enum_helpers import validate_enum_name
from pachimud.object.enums import ObjectType

_SPAN = re.compile(r"^(?:[01]\d|2[0-3]):[0-5]\d-(?:[01]\d|2[0-3]):[0-5]\d$")


def span_minutes(span: str) -> tuple[int, int]:
    """Una fascia `hh:mm-hh:mm` come minuti dalla mezzanotte (inizio, fine)."""
    a, b = span.split("-")
    return int(a[:2]) * 60 + int(a[3:]), int(b[:2]) * 60 + int(b[3:])


MESSAGE_KEYS = ("no_such_item1", "no_such_item2", "do_not_buy", "missing_cash1", "missing_cash2", "message_buy", "message_sell")
"""I sette messaggi del negoziante, che un negozio puo' sostituire (per lingua)."""


class ShopProto(BaseModel):
    """Un negozio: cosa vende, cosa compra, a che prezzo e quando e' aperto."""

    produces: list[int] = []
    """Vnum degli oggetti sempre in vendita: ogni acquisto ne crea uno nuovo (`producing[]`, al massimo 5)."""
    profit_buy: float = 1.0
    """Moltiplicatore del costo per chi compra dal negoziante."""
    profit_sell: float = 0.0
    """Moltiplicatore del costo per chi vende al negoziante."""
    trades: list[str] = []
    """Tipi di oggetto che il negoziante compra (`ObjectType`, es. `WEAPON`; al massimo 5)."""
    room: Optional[int] = None
    """Vnum della stanza del negozio: fuori da li' il negoziante non vende. `None`: ovunque si trovi."""
    open1: int = 0
    close1: int = 28
    open2: int = 0
    close2: int = 0
    """Orari di gioco (0-23): aperto da `open1` a `close1`, in pausa fino a `open2`, poi aperto fino a `close2` (`28`: sempre)."""
    hours: list[str] = []
    """Orari di apertura `hh:mm-hh:mm` in ora di gioco (al massimo due fasce: es. `["08:00-13:00", "15:00-20:00"]`); se ci
    sono, valgono al posto di `open1`..`close2`. Una fascia che finisce prima di cominciare passa la mezzanotte."""
    inventory_closed: bool = False
    """Chiuso per inventario: il negoziante non tratta con nessuno finche' non torna `false`."""
    no_money_reaction: Literal["puke", "grin", "none"] = "puke"
    """Come reagisce a chi non ha soldi (`temper1`: 0 vomita addosso, 1 sogghigna, altro niente)."""
    attacked_reaction: Literal["warn", "insult", "none"] = "warn"
    """Come reagisce a chi lo attacca (`temper2`: 0 avverte, 1 insulta, altro niente)."""
    messages: dict[str, dict[str, str]] = {}
    """Testi propri per chiave (`MESSAGE_KEYS`) e lingua, con `{player}` e `{coins}`; quelli che mancano sono i testi di serie."""
    handler: Optional[str] = None
    """Hook Python per negozi speciali (`pacchetto.modulo:funzione` o nome registrato con `@shop_handler`)."""

    @field_validator("hours")
    @classmethod
    def _check_hours(cls, value: list[str]) -> list[str]:
        if len(value) > 2:
            raise ValueError("al massimo due fasce orarie")
        for span in value:
            if not _SPAN.match(span):
                raise ValueError(f"fascia oraria {span!r} non valida, atteso 'hh:mm-hh:mm' (es. '08:00-13:00')")
        return value

    @field_validator("trades")
    @classmethod
    def _check_trades(cls, value: list[str]) -> list[str]:
        return [validate_enum_name(ObjectType, v) for v in value]

    @field_validator("messages")
    @classmethod
    def _check_messages(cls, value: dict[str, dict[str, str]]) -> dict[str, dict[str, str]]:
        unknown = set(value) - set(MESSAGE_KEYS)
        if unknown:
            raise ValueError(f"messaggi sconosciuti {sorted(unknown)}, attesi tra: {', '.join(MESSAGE_KEYS)}")
        return value
