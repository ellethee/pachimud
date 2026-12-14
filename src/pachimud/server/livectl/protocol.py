"""Protocollo `livectl` v1: errori, parsing rigoroso delle righe e validazione dei parametri."""

import json
import re
from typing import Any

MAX_DEPTH = 5
MAX_KEYS = 32
MAX_STRING = 512
MAX_ARRAY = 32
MAX_ID_STR = 64
CMD_RE = re.compile(r"[a-z]+(\.[a-z]+)*")


class Err(Exception):
    """Errore di protocollo: `code` e' stabile (l'editor ci costruisce sopra la logica)."""

    def __init__(self, code: str, message: str = "", **params: Any) -> None:
        super().__init__(code)
        self.code = code
        self.message = message or code
        self.params = params


def _no_dups(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, value in pairs:
        if key in out:
            raise Err("bad_json", "chiave duplicata")
        out[key] = value
    return out


def _reject(_: str) -> Any:
    raise Err("bad_json", "solo numeri interi")


def _check_limits(value: Any, depth: int = 1) -> None:
    if depth > MAX_DEPTH:
        raise Err("bad_json", "troppo annidato")
    if isinstance(value, dict):
        if len(value) > MAX_KEYS:
            raise Err("bad_json", "troppe chiavi")
        for item in value.values():
            _check_limits(item, depth + 1)
    elif isinstance(value, list):
        if len(value) > MAX_ARRAY:
            raise Err("bad_json", "array troppo lungo")
        for item in value:
            _check_limits(item, depth + 1)
    elif isinstance(value, str) and len(value.encode()) > MAX_STRING:
        raise Err("bad_json", "stringa troppo lunga")


def parse_request(raw: bytes) -> tuple[Any, str, dict[str, Any]]:
    """Valida una riga di richiesta e ritorna `(id, cmd, params)`."""
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise Err("bad_json", "non UTF-8") from None
    if "\x00" in text:
        raise Err("bad_json", "byte NUL")
    try:
        obj = json.loads(
            text, object_pairs_hook=_no_dups, parse_float=_reject, parse_constant=_reject
        )
    except json.JSONDecodeError:
        raise Err("bad_json", "JSON non valido") from None
    except RecursionError:
        raise Err("bad_json", "troppo annidato") from None
    _check_limits(obj)
    if not isinstance(obj, dict):
        raise Err("bad_request", "serve un oggetto")
    rid, cmd, params = obj.get("id"), obj.get("cmd"), obj.get("params", {})
    valid_id = (isinstance(rid, int) and not isinstance(rid, bool) and 0 <= rid < 2**53) or (
        isinstance(rid, str) and rid.isascii() and 0 < len(rid) <= MAX_ID_STR
    )
    if not valid_id:
        raise Err("bad_request", "id mancante o non valido")
    if not isinstance(cmd, str) or len(cmd) > 32 or not CMD_RE.fullmatch(cmd):
        raise Err("bad_request", "cmd non valido")
    if not isinstance(params, dict) or set(obj) - {"id", "cmd", "params"}:
        raise Err("bad_request", "campi non ammessi")
    return rid, cmd, params


def check_keys(params: dict[str, Any], required: tuple[str, ...] = (), optional: tuple[str, ...] = ()) -> None:
    """Rifiuta chiavi sconosciute e obbligatorie mancanti."""
    for key in params:
        if key not in required + optional:
            raise Err("bad_params", "parametro sconosciuto", field=key)
    for key in required:
        if key not in params:
            raise Err("bad_params", "parametro mancante", field=key)


def get_int(params: dict[str, Any], key: str, lo: int, hi: int, default: int | None = None) -> int:
    """Intero `key` (non bool) nell'intervallo `lo..hi`."""
    if key not in params:
        if default is None:
            raise Err("bad_params", "parametro mancante", field=key)
        return default
    value = params[key]
    if not isinstance(value, int) or isinstance(value, bool):
        raise Err("bad_params", "serve un intero", field=key)
    if not lo <= value <= hi:
        raise Err("value_out_of_range", "fuori intervallo", field=key, min=lo, max=hi)
    return value


def get_bool(params: dict[str, Any], key: str, default: bool) -> bool:
    """Booleano facoltativo `key`."""
    value = params.get(key, default)
    if not isinstance(value, bool):
        raise Err("bad_params", "serve un booleano", field=key)
    return value


def get_str(params: dict[str, Any], key: str, maxlen: int = 64) -> str:
    """Stringa obbligatoria `key`, non vuota."""
    value = params.get(key)
    if not isinstance(value, str) or not value or len(value) > maxlen:
        raise Err("bad_params", "serve una stringa", field=key)
    return value
