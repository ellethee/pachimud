"""Un effetto di magia scritto in Python: `risonanza` toglie mana al bersaglio e lo converte in danno."""

from __future__ import annotations

from typing import TYPE_CHECKING

from pachimud.api import damage, saves_spell, spell_handler, tell

if TYPE_CHECKING:
    from pachimud.character.creature import Creature
    from pachimud.skill.schema.loader_skill import LoaderSkill


@spell_handler("risonanza")
def risonanza(skill: LoaderSkill, caster: Creature, target: Creature, level: int) -> None:
    """Il bersaglio perde fino a `level * 2` punti mana e subisce altrettanti danni (la meta' col tiro salvezza)."""
    drained = min(target.mana_current, level * 2)
    if drained <= 0:
        tell(skill, "none", caster, target=target.name)
        return
    target.mana_current -= drained
    tell(skill, "drain", target, target=target.name)
    damage(caster, target, drained >> 1 if saves_spell(target, "spell") else drained, skill)
