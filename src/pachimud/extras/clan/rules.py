"""Limiti e soglie del sistema di clan (manuale del giocatore 8.4.1, 8.4.4, 8.4.5)."""

MAX_MEMBERS = 30
"""Membri di un clan (mai piu' di trenta; il minimo di cinque vale alla fondazione, non a regime)."""
MAX_ASPIRANTS = 5
"""Aspiranti (livello sociale 10)."""
MAX_CIRCLE = 6
"""Componenti di livello 1 e 2, sia sociale (Cerchio di Comando) sia militare (Cerchio di Guerra)."""
MAX_COMMANDERS = 3
"""Comandanti (livello sociale 1)."""
ASPIRANT = 10
"""Livello sociale piu' basso: l'aspirante."""
MERCENARY_SOCIAL = 9
MERCENARY_MILITARY = 2
GLORY_FOR_CHANNEL = 30
"""Punti Gloria per usare il canale di clan."""
GLORY_FOR_DISCOUNT = 400
"""Punti Gloria per lo sconto del 20% sulla sede (ancora senza sedi)."""
SOCIAL, MILITARY = "social", "military"
"""I due tipi di livello."""


def in_circle(level: int) -> bool:
    """Livello 1 o 2: Cerchio di Comando (sociale) o di Guerra (militare)."""
    return level in (1, 2)
