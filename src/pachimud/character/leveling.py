"""Esperienza e livelli: guadagno, salita di livello in gilda e perdita."""

import random

from pachimud.character.character import Character
from pachimud.character.creation import class_title, mana_limit, move_limit
from pachimud.character.creature import Creature
from pachimud.character.saving import is_immortal, max_level
from pachimud import objectives
from pachimud.objectives import combos

PURE_CLASSES = frozenset({"warrior", "barbarian", "ranger", "paladin"})
"""Le classi di DURO E PURO (Gu/Ba/Ra/Pa)."""

MAX_PRACTICES = 100
"""Oltre questa soglia non si accumulano altre sessioni di pratica."""
UNLIMITED = 51
"""Livello massimo di una classe che la razza non limita (razza senza `class_max_level`)."""


def classes_owned(character: Character) -> list[str]:
    """Le classi con livello, in ordine di `index`."""
    owned = [cid for cid, level in character.levels.items() if level > 0]
    return sorted(owned, key=lambda cid: (c.index if (c := character.class_defs.get(cid)) and c.index is not None else 99))


def number_of_classes(character: Character) -> int:
    """Quante classi ha il personaggio."""
    return max(1, len(classes_owned(character)))


def race_max(character: Character, class_id: str) -> int:
    """Livello massimo per la razza del personaggio e la classe (0 = non ammessa)."""
    return character.race.class_limit(class_id) if character.race else UNLIMITED


def exp_for(character: Character, class_id: str, level: int) -> int | None:
    """Esperienza totale per raggiungere `level` nella classe (`titles[classe][livello].exp`); `None` oltre la tabella."""
    table = character.class_defs[class_id].exp_per_level
    return table[level] if 0 <= level < len(table) else None


def gain_exp(character: Character, gain: int) -> None:
    """L'esperienza si divide per il numero di classi (raddoppia al livello 1) e per ogni classe
    sotto il tetto della razza non supera il livello dopo quello da raggiungere in gilda."""
    if is_immortal(character):
        return
    if gain < 0:
        character.experience = max(0, character.experience + gain)
        return
    if gain == 0:
        return
    gain //= number_of_classes(character)
    if max_level(character) == 1:
        gain *= 2
    owned = [cid for cid in classes_owned(character) if character.levels[cid] < race_max(character, cid)]
    for cid in owned:
        level = character.levels[cid]
        next_level, after = exp_for(character, cid, level + 1), exp_for(character, cid, level + 2)
        if after is not None and character.experience >= after:
            character.message(character.t("leveling.guild_first"))
            character.experience = after - 1
            return
        if next_level is None or character.experience >= next_level:
            continue
        if character.experience + gain >= next_level:
            title = _title(character, cid, level + 1)
            character.tell(character.t("leveling.ready", title=title), character.t("leveling.go_to_guild"))
            if after is not None and character.experience + gain >= after:
                character.experience = after - 1
                return
    character.experience += gain

    objectives.add(character, "experience", gain)  # FANATICO
    for cid in owned:
        after = exp_for(character, cid, character.levels[cid] + 2)
        if after is not None and character.experience > after:
            character.experience = after - 1


def _title(character: Character, class_id: str, level: int) -> str:
    """Titolo della classe a `level`, secondo il sesso."""
    return class_title({class_id: character.class_defs[class_id]}, {class_id: level}, character.sex)


def set_title(character: Character) -> None:
    """`the <razza> <titoli delle classi>`."""
    race = character.race.name if character.race else ""
    character.title = f"the {race} {class_title(character.class_defs, character.levels, character.sex)}"


def advance_level(character: Character, class_id: str) -> bool:
    """Sale di un livello nella classe. Punti ferita (dado o costante della classe, piu' il bonus
    di Costituzione, divisi per le classi), sessioni di pratica, mana e movimento massimi. `False` se non basta
    l'esperienza."""
    cls = character.class_defs[class_id]
    level = character.levels.get(class_id, 0)
    needed = exp_for(character, class_id, level + 1)
    if level > 0 and needed is not None and character.experience < needed:
        return False
    character.set_class_level(class_id, level + 1)
    n = number_of_classes(character)
    tables = character.srv.ability_tables  # type: ignore[union-attr, attr-defined]
    add = tables.hp_bonus(character.constitution)
    if cls.hp_gain:
        if cls.hp_gain.con_bonus_cap is not None:
            add = min(add, cls.hp_gain.con_bonus_cap)
        add += random.randint(*cls.hp_gain.dice) if level + 1 < cls.hp_gain.until_level else cls.hp_gain.flat_after
    character.hit_points_max += max(1, int(add / n))  # divisione intera del C: verso lo zero
    if character.practices < MAX_PRACTICES:
        character.practices += max(1, (max(2, tables.practice_bonus(character.wisdom)) + n - 1) // n)
    character.mana_max = mana_limit(character.levels, character.class_defs, character.intelligence)
    if character.race:
        character.move_max = move_limit(character.constitution, character.race, list(character.class_defs.values()))
    return True


def gain_level(character: Character, class_id: str) -> bool:
    """In gilda sale di livello se c'e' l'esperienza e la razza lo consente."""
    needed = exp_for(character, class_id, character.levels[class_id] + 1)
    if needed is None or character.experience < needed:
        character.message(character.t("leveling.not_enough_exp"))
        return False
    if character.levels[class_id] >= race_max(character, class_id):
        character.message(character.t("leveling.cannot_advance"))
        return False
    character.message(character.t("leveling.raise_level"))
    advance_level(character, class_id)
    set_title(character)
    if max_level(character) >= 41:  # GENERALE D'ARMATA: un personaggio del profilo arriva alla categoria Adepto (41-50)

        objectives.once(character, "adept_characters")
        if not character.trigger_vars.get("deaths"):  # SOPRAVVISSUTO: mai morto prima di arrivarci
            objectives.once(character, "adept_survivors")
        combo = frozenset(character.levels)
        if combo in combos.PARTICULAR:  # SPERIMENTATORE: combo particolare portata all'adepto
            objectives.once(character, "combos_completed", f"{character.name}:{'+'.join(sorted(combo))}")
        if max_level(character) >= 50 and combo <= PURE_CLASSES and not character.trigger_vars.get("hasted"):  # DURO E PURO
            objectives.once(character, "pure_fifties")
    return True


def guildmaster_in_room(character: Creature) -> list:
    """I mob della stanza che insegnano delle classi (`teaches_class_ids`)."""
    return [m for m in character.room.characters_present if getattr(m, "teaches_class_ids", None)]


def lore_skills_in_room(character: Creature) -> set[str]:
    """Le abilita' che i maestri di lore della stanza insegnano a chiunque (`teaches_skill_ids`: il loremaster, che
    da' le lore di `consider <tipo>` e `read magic`)."""
    return {s for m in character.room.characters_present if getattr(m, "is_mob", False) for s in (getattr(m, "teaches_skill_ids", None) or ())}


def lose_level(character: Character, class_id: str) -> None:
    """Perde un livello nella classe: meno punti ferita massimi (la quota di un
    livello), meno sessioni di pratica. shortcut: `drop_level` toglie punti fissi per classe, qui la quota media."""
    level = character.levels.get(class_id, 0)
    if level <= 1 or max_level(character) >= UNLIMITED:  # `LOW_IMMORTAL`: gli immortali non perdono livelli
        return
    character.hit_points_max -= max(0, character.hit_points_max // max_level(character))
    character.hit_points_current = min(character.hit_points_current, character.hit_points_max)
    character.set_class_level(class_id, level - 1)
    n = number_of_classes(character)
    bonus = character.srv.ability_tables.practice_bonus(character.wisdom) if character.srv else 0  # type: ignore[attr-defined]
    character.practices = max(0, character.practices - max(1, max(2, bonus) // n))
    character.mana_max = mana_limit(character.levels, character.class_defs, character.intelligence)
    character.hit_points_current = min(character.hit_points_current, character.hit_points_max)


def death_level_loss(character: Character) -> None:
    """Chi ha meno di un sedicesimo dell'esperienza del livello che ha perde un livello in
    quella classe; chi ci va vicino con la prossima morte e' avvisato (da chiamare prima e dopo la perdita di esperienza)."""
    for cid in classes_owned(character):
        level = character.levels[cid]
        floor = (exp_for(character, cid, level) or 0) // 16
        if level > 1 and character.experience < floor:
            lose_level(character, cid)
            character.message(character.t("leveling.level_lost"))


def death_warning(character: Character) -> None:
    """Avvisa se la prossima morte costera' un livello, e quanta esperienza serve per evitarlo."""
    for cid in classes_owned(character):
        level = character.levels[cid]
        floor = (exp_for(character, cid, level) or 0) // 16
        if level > 1 and character.experience < floor:
            character.message(character.t("leveling.death_warning", exp=floor - character.experience))


def drop_level(character: Character, class_id: str) -> None:
    """`drop_level` (castigo di allineamento): un livello in meno nella classe. Punti ferita persi come da
    `level_loss` della classe (con il bonus di Costituzione, divisi per le classi, almeno 3 se erano <= 2); sessioni di pratica
    in meno; l'esperienza non supera quella del nuovo livello."""
    level = character.levels.get(class_id, 0)
    cls = character.class_defs.get(class_id)
    if level < 1 or max_level(character) == 1 or max_level(character) >= UNLIMITED:
        return
    tables = character.srv.ability_tables if character.srv else None  # type: ignore[attr-defined]
    loss = cls.level_loss if cls else None
    add = (tables.hp_bonus(character.constitution) if tables else 0) + (
        (loss.low if level < loss.below else loss.high) if loss else 0
    )
    if loss:
        add = max(add, loss.minimum)
    n = number_of_classes(character)
    add //= n
    if add <= 2:
        add = 3
    character.set_class_level(class_id, level - 1)
    character.hit_points_max = max(1, character.hit_points_max - max(1, add))
    character.hit_points_current = min(character.hit_points_current, character.hit_points_max)
    bonus = tables.practice_bonus(character.wisdom) if tables else 0
    character.practices = max(0, character.practices - max(1, (max(2, bonus) + n - 1) // n))
    if (cap := exp_for(character, class_id, level - 1)) is not None:
        character.experience = max(0, min(character.experience, cap))


def change_class(character: Character, old: str, new: str) -> None:
    """Scomunica (druido, paladino, ranger): i livelli di `old` passano a `new` (se non ce l'ha gia')."""
    level = character.levels.get(old, 0)
    if not level:
        return
    if new not in character.levels:
        character.set_class_level(new, level)
    character.set_class_level(old, 0)
    classes = getattr(character.srv, "class_manager", None)
    if classes and new in classes.classes:
        character.class_defs[new] = classes.classes[new]
    character.class_defs.pop(old, None)
