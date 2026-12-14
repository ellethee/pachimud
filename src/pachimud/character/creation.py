"""Un personaggio nuovo: punteggi, punti ferita, mana e movimento di partenza."""

import random
from collections.abc import Mapping
from fnmatch import fnmatchcase
from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints

from pachimud.character.classes.base_class import BaseClass
from pachimud.character.enums import Sex
from pachimud.character.race.base_race import BaseRace
from pachimud.character.race.schema.loader_race import class_limit
from pachimud.config import tables


class NamesFile(BaseModel):
    """`tables/names.yaml`: i nomi vietati ai personaggi nuovi."""

    forbidden: list[Annotated[str, StringConstraints(pattern=r"^\*?[A-Za-z]+\*?$")]] = Field(default_factory=list)
    """Un nome intero (`all`), un inizio (`dio*`), una fine (`*killer`) o un pezzo (`*merda*`), senza maiuscole."""


FORBIDDEN_NAMES: list[str] = []
"""Le voci di `tables/names.yaml` in minuscolo (aggiornate sul posto a ogni caricamento)."""


def _install_names(table: NamesFile) -> None:
    """Copia la lista letta in `FORBIDDEN_NAMES`."""
    FORBIDDEN_NAMES[:] = [p.lower() for p in table.forbidden]


tables.register("names", NamesFile, _install_names)


def forbidden_name(name: str) -> bool:
    """`name` e' vietato da una voce di `tables/names.yaml` (le voci hanno `*` solo ai bordi: `fnmatch` fa i
    quattro modi, intero, inizio, fine e pezzo)."""
    low = name.lower()
    return any(fnmatchcase(low, pattern) for pattern in FORBIDDEN_NAMES)


ATTRIBUTES = ("strength", "intelligence", "wisdom", "dexterity", "constitution", "charisma")
"""I sei punteggi; `attrs_priority` li elenca dal piu' alto al piu' basso."""


_ALIASES = {
    "strength": ("str", "for", "f"),
    "intelligence": ("int", "i"),
    "wisdom": ("wis", "sag"),
    "dexterity": ("dex", "agi", "a"),
    "constitution": ("con", "co", "cos"),
    "charisma": ("cha", "ca", "car"),
}
"""Come si scrive un attributo alla creazione: le sigle inglesi di tre lettere o quelle italiane (F I S A CO CA)."""
_ALIASES["wisdom"] += ("s",)


def class_allowed(race: BaseRace, class_id: str) -> bool:
    """La razza ammette la classe (livello massimo > 0); senza tabella tutte sono ammesse."""
    return class_limit(race.class_max_level, class_id) > 0


def race_sort_key(race: BaseRace) -> tuple[bool, int]:
    """Ordine delle razze alla creazione (`order`); quelle senza `order` in fondo."""
    return race.order is None, race.order or 0


def class_columns(classes: Mapping[str, BaseClass]) -> list[BaseClass]:
    """Le classi in ordine di `index`, le senza `index` in fondo."""
    return sorted(classes.values(), key=lambda c: (c.index is None, c.index or 0))


def race_limits_table(races: list[tuple[str, BaseRace]], classes: list[BaseClass]) -> list[str]:
    """Una riga per razza (`(nome, razza)`) col livello massimo in ogni classe; una razza
    senza tabella non ha limiti (51). Le colonne sono le classi, con la loro sigla."""
    header = f"{'#':<4} {'':<15} " + " ".join(f"{c.abbreviation.lower():<3}" for c in classes)
    rows = []
    for i, (name, race) in enumerate(races, start=1):
        limits = [class_limit(race.class_max_level, c.class_id) for c in classes]
        rows.append(f"{i:<3}) {name:<15} " + " ".join(f"{v:<3}" for v in limits))
    return [header, *rows]


def class_options(race: BaseRace, classes: Mapping[str, BaseClass]) -> list[list[BaseClass]]:
    """Le scelte di classe alla creazione, in ordine: le combinazioni di `class_choices` della razza (anche
    multiclasse); senza tabella, ogni classe ammessa da sola. Una combinazione con una classe sconosciuta si salta."""
    if not race.class_choices:
        singles = sorted((c for c in classes.values() if class_allowed(race, c.class_id)), key=lambda c: c.index or 0)
        return [[c] for c in singles]
    return [[classes[cid] for cid in combo] for combo in race.class_choices if all(cid in classes for cid in combo)]


def short_names(priority: list[str]) -> str:
    """`['strength', 'wisdom', ...]` -> `'str wis ...'`: l'ordine come lo si scrive."""
    return " ".join(_ALIASES[a][0] for a in priority)


def parse_priority(text: str) -> list[str] | None:
    """Legge l'ordine scritto dal giocatore (`str int wis dex con cha`); `None` se manca un attributo, e' ripetuto o
    non si riconosce una parola."""
    by_alias = {alias: name for name, aliases in _ALIASES.items() for alias in aliases}
    names = [by_alias.get(word) for word in text.lower().replace(",", " ").split()]
    if None in names or sorted(n for n in names if n) != sorted(ATTRIBUTES):
        return None
    return [n for n in names if n]


def body_for(race: BaseRace, sex: Sex) -> tuple[int, int] | None:
    """Altezza (cm) e peso (kg) di un personaggio nuovo: un valore a caso fra minimo e massimo della
    razza e del sesso; `None` se la razza non ha la tabella."""
    if race.body is None:
        return None
    rng = race.body.female if sex == Sex.FEMALE else race.body.male
    return random.randint(*rng.height), random.randint(*rng.weight)


def starting_skills(race: BaseRace, classes: list[BaseClass]) -> dict[str, int]:
    """Competenze di partenza (il ladro): per ogni classe del personaggio, quelle che la razza le dà."""
    skills: dict[str, int] = {}
    for c in classes:
        skills.update(race.class_skills.get(c.class_id, {}))
    return skills


def class_title(classes: Mapping[str, BaseClass], levels: Mapping[str, int], sex: Sex) -> str:
    """Il titolo di ogni classe per il suo livello, separati da `/`."""
    parts = []
    for cid, level in levels.items():
        cls = classes.get(cid)
        if level and cls and level < len(cls.titles):
            title = cls.titles[level]
            parts.append(title.female if sex == Sex.FEMALE else title.male)
    return "/".join(parts)


def assign_stats(rolls: list[int], priority: list[str], race: BaseRace) -> dict[str, int]:
    """Assegna i punteggi tirati (dal piu' alto) agli attributi nell'ordine di `priority`, poi applica i ritocchi della
    razza (`stat_modifiers`). `priority` deve contenere ognuno dei sei attributi una volta."""
    if sorted(priority) != sorted(ATTRIBUTES):
        raise ValueError(f"priorita' non valida: {priority}")
    stats = dict(zip(priority, sorted(rolls, reverse=True)))
    for name, delta in race.stat_modifiers.items():
        stats[name] += delta
    return stats


def start_hit_points(classes: list[BaseClass], race: BaseRace) -> int:
    """`10` per classe + il bonus della razza + un dado per classe (uno solo per le classi di
    uno stesso gruppo) + i bonus fissi, il tutto diviso per il numero di classi."""
    total = 10 * len(classes) + race.start_hp_bonus
    rolled: set[str] = set()
    for c in classes:
        if not c.start_hp:
            continue
        total += c.start_hp.bonus
        if c.start_hp.group is None or c.start_hp.group not in rolled:
            total += random.randint(*c.start_hp.dice)
            if c.start_hp.group:
                rolled.add(c.start_hp.group)
    return max(1, total // len(classes))


def mana_limit(levels: Mapping[str, int], classes: Mapping[str, BaseClass], intelligence: int) -> int:
    """La somma dei contributi delle classi divisa per il loro numero, piu' `((INT / 3) + 2) * 3`;
    un barbaro puro ha 100."""
    owned = [(classes[cid], lvl) for cid, lvl in levels.items() if lvl > 0 and cid in classes]
    total = sum(c.mana.base + c.mana.per_level * (lvl // c.mana.level_divisor) for c, lvl in owned if c.mana)
    limit = total // max(1, len(owned)) + ((intelligence // 3) + 2) * 3
    if len(owned) == 1 and owned[0][0].mana and owned[0][0].mana.only_class_cap is not None:
        return owned[0][0].mana.only_class_cap
    return limit


def move_limit(constitution: int, race: BaseRace, classes: list[BaseClass]) -> int:
    """`100 + COS`, piu' il ritocco della razza; con una sola classe (e senza ritocco di razza) il
    suo `pure_move_bonus` (il barbaro +45)."""
    limit = 100 + constitution + race.move_modifier
    if not race.move_modifier and len(classes) == 1:
        limit += classes[0].pure_move_bonus
    return limit
