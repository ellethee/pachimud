"""Numeri scritti dai giocatori: `str.isdigit()` accetta anche `²` o le cifre arabo-indiche e `int()` poi lancia `ValueError`."""

import re

_INT = re.compile(r"-?\d+", re.ASCII)
_UINT = re.compile(r"\d+", re.ASCII)


def is_int(text: str) -> bool:
    """`True` se `text` e' un intero (cifre ASCII, con `-` facoltativo): `int(text)` e' sicuro."""
    return _INT.fullmatch(text) is not None


def is_uint(text: str) -> bool:
    """`True` se `text` e' fatto di sole cifre ASCII (senza segno): `int(text)` e' sicuro."""
    return _UINT.fullmatch(text) is not None
