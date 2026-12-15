"""Impostazioni del personaggio (`imposto`): autouscite, autodivisione, noconvoca, noseguimi,
novelocita, noavvisizona e fuga. Stanno nella lista `preferences` del personaggio (gia' salvata nel DB): niente colonne nuove."""

from __future__ import annotations

from typing import Any

FLAGS: dict[str, tuple[str, bool]] = {
    "autouscite": ("noautoexits", True),
    "autodivisione": ("noautosplit", True),
    "noconvoca": ("nosummon", False),
    "noseguimi": ("nofollow", False),
    "novelocita": ("nohaste", False),
    "noavvisizona": ("nozonewarn", False),
    "senzagrafica": ("screenreader", False),
}
"""Impostazione -> (preferenza salvata, se l'impostazione e' acceso quando la preferenza manca). Quelle con default SI
(`autouscite`, `autodivisione`) salvano la preferenza al contrario, cosi' i personaggi gia' esistenti restano acceso."""
FLEE_PREFIX = "flee="
"""Prefisso della preferenza `fuga`: `flee=<percentuale>` (assente: nessuna fuga automatica)."""
YES = ("si", "s", "yes", "y", "on", "enable")
NO = ("no", "n", "off", "disable")


def pref_flags(ch: Any) -> list[str]:
    """La lista delle preferenze del personaggio (vuota per un mob)."""
    return getattr(ch, "preferences", [])


def is_on(ch: Any, name: str) -> bool:
    """Se l'impostazione `name` (una chiave di `FLAGS`) e' su SI per `ch`."""
    flag, default = FLAGS[name]
    return (flag not in pref_flags(ch)) if default else (flag in pref_flags(ch))


def set_on(ch: Any, name: str, on: bool) -> None:
    """Imposta `name` a SI o NO (la lista si riassegna: il tracciamento delle modifiche non vede le mutazioni)."""
    flag, default = FLAGS[name]
    present = on != default  # preferenza presente quando il valore e' diverso dal default
    prefs = [p for p in pref_flags(ch) if p != flag]
    ch.preferences = [*prefs, flag] if present else prefs


def flee_percent(ch: Any) -> int:
    """La soglia di fuga automatica in percentuale dei punti ferita (0: disattivata)."""
    for p in pref_flags(ch):
        if p.startswith(FLEE_PREFIX):
            return int(p.removeprefix(FLEE_PREFIX))
    return 0


def set_flee_percent(ch: Any, percent: int) -> None:
    """Imposta la soglia di fuga (0-100; 0 la disattiva)."""
    prefs = [p for p in pref_flags(ch) if not p.startswith(FLEE_PREFIX)]
    ch.preferences = [*prefs, f"{FLEE_PREFIX}{percent}"] if percent else prefs


def flees_now(ch: Any) -> bool:
    """Se i punti ferita di `ch` sono scesi sotto la sua soglia di fuga automatica."""
    percent = flee_percent(ch)
    return percent > 0 and 0 < ch.hit_points_current * 100 < percent * ch.hit_points_max
