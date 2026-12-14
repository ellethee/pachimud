import random


def generate_stats() -> list[int]:
    """6 punteggi, ciascuno 4d6 senza il dado piu' basso, dal piu' alto al piu' basso; si
    ripete finche' la media non arriva a 9.0."""
    while True:
        stats = _roll_six()
        if sum(stats) / 6 >= 9.0:
            return stats


def _roll_six() -> list[int]:
    """Un tiro di 6 punteggi, ordinati dal piu' alto."""
    stats = []

    # Genera 6 statistiche
    for _ in range(6):
        # Tira 4 dadi da 6 (1-6)
        rolls = [random.randint(1, 6) for _ in range(4)]

        # Scarta il più basso e somma i restanti 3
        score = sum(rolls) - min(rolls)
        stats.append(score)

    # Ordina dal valore più alto al più basso
    stats.sort(reverse=True)
    return stats
