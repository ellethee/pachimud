"""Limiti e soglie del sistema di clan (manuale del giocatore 8.4.1, 8.4.4, 8.4.5)."""

ASPIRANT = 10
"""Livello sociale piu' basso: l'aspirante."""
MERCENARY_SOCIAL = 9
MERCENARY_MILITARY = 2
SOCIAL, MILITARY = "social", "military"
"""I due tipi di livello."""


def in_circle(level: int) -> bool:
    """Livello 1 o 2: Cerchio di Comando (sociale) o di Guerra (militare)."""
    return level in (1, 2)
