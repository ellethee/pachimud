"""La memorizzazione degli stregoni: `memorize` mette in coda un incantesimo, che alla
fine dei suoi tick si aggiunge a quelli memorizzati (`nummem`); `recall` lancia un incantesimo memorizzato senza mana."""

from __future__ import annotations

from typing import TYPE_CHECKING

from pachimud.character.classes.abilities import ability_level, defined_classes, levels_with
from pachimud.character.enums import Position

if TYPE_CHECKING:
    from pachimud.character.creature import Creature
    from pachimud.skill.schema.loader_skill import LoaderSkill

_BY_LEVEL = ((4, 3), (11, 4), (16, 5), (21, 6), (26, 7), (31, 8), (36, 9), (41, 10), (46, 11), (51, 12))
"""(livello da stregone minore di, volte per incantesimo)."""


def sorcerer_level(ch: Creature) -> int:
    """Il livello piu' alto di `ch` fra le classi col libro degli incantesimi (capacita' `spellbook`: lo stregone)."""
    return ability_level(ch, "spellbook")


def classes_count(ch: Creature) -> int:
    """Le classi in cui il personaggio ha almeno un livello (almeno una)."""
    return max(1, sum(1 for v in ch.levels.values() if v > 0))


def only_sorcerer(ch: Creature) -> bool:
    """L'unica classe di `ch` ha il libro degli incantesimi."""
    return sorcerer_level(ch) > 0 and classes_count(ch) == 1


def _tables(ch: Creature):  # noqa: ANN202
    return ch.srv.ability_tables  # type: ignore[union-attr, attr-defined]


def max_per_spell(ch: Creature) -> int:
    """Quante volte si puo' memorizzare lo stesso incantesimo (livello da stregone, Intelligenza)."""
    bonus = 2 if only_sorcerer(ch) else 0
    if ch.intelligence > 17:
        bonus += ch.intelligence - 17
    level = sorcerer_level(ch)
    return next((n + bonus for limit, n in _BY_LEVEL if level < limit), level // 3)


def total_max(ch: Creature) -> int:
    """Incantesimi memorizzati in tutto; chi ha piu' classi ne ha meta' del livello per classe."""
    level = sorcerer_level(ch)
    total = level if only_sorcerer(ch) else int(level / classes_count(ch) * 0.5)
    return total + _tables(ch).learn_bonus(ch.intelligence) // 2


def memorized(ch: Creature) -> dict[str, int]:
    """Gli incantesimi memorizzati: id -> volte (`nummem`)."""
    return ch.spellbook.setdefault("memorized", {})


def learning(ch: Creature) -> list[list]:
    """Le memorizzazioni in corso: coppie `[id, tick che mancano]` ."""
    return ch.spellbook.setdefault("learning", [])


def total_memorized(ch: Creature) -> int:
    """Quanti incantesimi sono memorizzati in tutto."""
    return sum(memorized(ch).values())


def is_memorized(ch: Creature, skill_id: str) -> bool:
    """`MEMORIZED`."""
    return memorized(ch).get(skill_id, 0) > 0


def forget(ch: Creature, skill_id: str) -> None:
    """`FORGET`: una copia in meno (a zero la voce sparisce)."""
    if (n := memorized(ch).get(skill_id, 0)) > 1:
        memorized(ch)[skill_id] = n - 1
    else:
        memorized(ch).pop(skill_id, None)


def contemporary_ok(ch: Creature) -> bool:
    """Quante ne puoi studiare insieme (Intelligenza, livello, numero di classi)."""
    limit = _tables(ch).memorize(ch.intelligence) + sorcerer_level(ch) // 8
    limit = int(limit / (1.0 + (classes_count(ch) - 1) / 2.0))
    return not (learning(ch) and len(learning(ch)) >= limit)


def duration(ch: Creature, skill: LoaderSkill) -> int:
    """Tick di studio: 0 fino al livello 40 del mago, 1 fino al 45, 2 oltre."""
    level = min(levels_with(skill.levels, defined_classes(ch), "spell_circle").values(), default=51)
    return 0 if level <= 40 else 1 if level <= 45 else 2


def tick_memorize(ch: Creature) -> list[str]:
    """Ogni studio perde un tick; a durata finita si aggiunge una copia, se c'e' posto.
    Ritorna le chiavi dei messaggi per il giocatore. Chi non e' seduto o a riposo, o combatte, perde lo studio (lo studio si interrompe
    di alzarsi, dormire, fuggire e combattere).

    Il cambio di posizione interrompe subito (`interrupt_study`); questo controllo al tick resta come rete di sicurezza per i
    cambi che non passano da quei comandi (un atterramento, una paralisi)."""
    if learning(ch) and (ch.fighting is not None or ch.position not in (Position.SITTING, Position.RESTING)):
        stop_learning(ch)
        return ["commands.memorize.stop"]
    messages: list[str] = []
    for entry in list(learning(ch)):
        if entry[1] > 0:
            entry[1] -= 1
            continue
        learning(ch).remove(entry)
        messages.append("commands.memorize.stop")
        if memorized(ch).get(entry[0], 0) >= max_per_spell(ch):
            messages.append("commands.memorize.errors.again")
        elif total_memorized(ch) >= total_max(ch):
            messages.append("commands.memorize.errors.mind_full")
        else:
            memorized(ch)[entry[0]] = memorized(ch).get(entry[0], 0) + 1
    return messages


def interrupt_study(ch: Creature) -> None:
    """Alzarsi, dormire, fuggire e combattere: lo studio e la meditazione
    finiscono subito, ciascuno col suo messaggio (se c'erano)."""
    if stop_learning(ch):
        ch.message(ch.t("commands.memorize.stop"))
    if "MEDITATE" in ch.affects:
        from pachimud.skill.effects import revert_affect  # in funzione: effects importa molto, memorize e' un modulo di base

        revert_affect(ch, "MEDITATE")
        ch.message(ch.t("skill:meditate.wear_off"))


def stop_learning(ch: Creature) -> bool:
    """Interrompe lo studio in corso; vero se ce n'era uno."""
    had = bool(learning(ch))
    learning(ch).clear()
    return had
