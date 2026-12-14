"""`polymorph self`: il mago prende la forma di un mob.

Il giocatore non passa nel corpo di un mob caricato apposta: il personaggio resta lo stesso e l'effetto
`POLY_SELF` ne cambia i numeri di combattimento: punti ferita massimi (la vita resta in proporzione), CA e tiro per colpire del
mob, e attacchi e danno del mob al posto di quelli del personaggio (`form_proto`, usato da `fight/combat.py`). Il modello e'
nei `affect_mods["POLY_SELF"]` (`poly_vnum` + gli scarti), quindi si salva e si ripristina come ogni altro effetto.

Gli oggetti: quel che si indossa passa nello zaino (e al ritorno ci resta); zaino e oro restano al personaggio.

shortcut: abilita' e snoop non passano al mob; la forma non ha mana proprio."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from pachimud.character.equipment import unequip
from pachimud.config.loader import load_yaml
from pachimud.skill.effects import apply_affect
from pachimud.skill.followers import stop_follower
from pachimud.skill.handlers import CAST_WORD, spell_handler
from pachimud.fight.combat import armor_class, set_wait, thac0, violence_pulses
from pachimud.mob.mob import Mob

if TYPE_CHECKING:
    from pachimud.character.creature import Creature
    from pachimud.mob.schema.loader_mob import LoaderMob
    from pachimud.skill.schema.loader_skill import LoaderSkill

AFFECT = "POLY_SELF"


def load_forms(roots: list[Path]) -> list[dict]:
    """Le forme di `tables/polymorph.yaml` di ogni cartella, nell'ordine; stesso nome e livello = sostituisce."""
    forms: list[dict] = []
    for root in roots:
        path = root / "tables" / "polymorph.yaml"
        if path.is_file():
            for form in load_yaml(path, list):
                forms = [f for f in forms if (f["name"], f["level"]) != (form["name"], form["level"])] + [form]
    return forms


def form_proto(ch: Creature) -> LoaderMob | None:
    """Il prototipo del mob di cui `ch` ha la forma, o `None` se non e' trasformato."""
    vnum = ch.affect_mods.get(AFFECT, {}).get("poly_vnum")
    manager = getattr(ch.srv, "mob_manager", None)
    return manager.mobs_protos.get(vnum) if vnum and manager else None


def form_name(ch: Creature) -> str:
    """Come appare in stanza: il nome e la forma ."""
    proto = form_proto(ch)
    return f"{ch.name} {proto.short_description}" if proto else ch.name


@spell_handler("polymorph_self")
def polymorph_self(skill: LoaderSkill, caster: Creature, target: Creature, level: int) -> None:
    """Sceglie la forma piu' alta con quel nome fino al proprio livello; dura `(livello - livello della
    forma) * 2 + 2` tick."""

    words = CAST_WORD.get().split()
    if caster.is_mob or caster.is_affected(AFFECT):
        caster.message(caster.t(f"skill:{skill.skill_id}.refuse"))
        return
    forms = load_forms(caster.srv.cfg.definition_roots) if caster.srv else []  # type: ignore[attr-defined]
    chosen = next((f for f in reversed(forms) if f["level"] <= level and words and f["name"] == words[0].lower()), None)
    if chosen is None:
        caster.message(caster.t(f"skill:{skill.skill_id}.which"))
        return
    proto = caster.srv.mob_manager.mobs_protos.get(chosen["vnum"])  # type: ignore[attr-defined]
    if proto is None:
        caster.message(caster.t(f"skill:{skill.skill_id}.fail"))
        return
    mob = Mob.from_proto(proto)  # solo per leggere i numeri: non entra nel mondo
    for pos in list(caster.equipped):  # tutto quel che si indossa passa nello zaino, e al ritorno ci resta
        if (worn := unequip(caster, pos)) is not None:
            caster.inventory.append(worn)
    ratio = caster.hit_points_current / max(1, caster.hit_points_max)
    mods = {
        "hit_points_max": mob.hit_points_max - caster.hit_points_max,
        "hitroll": thac0(caster) - proto.thac0,
        "ac": proto.armor_class * 10 - armor_class(caster),
        "poly_vnum": proto.vnum,
    }
    caster.qrm(to_me=f"skill:{skill.skill_id}.change", to_room=f"skill:{skill.skill_id}.change_room",
               params={"form": proto.short_description})
    stop_follower(caster)  # `if (ch->master) stop_follower(ch)`
    apply_affect(caster, AFFECT, (level - chosen["level"]) * 2 + 2, mods)
    caster.hit_points_current = min(caster.hit_points_max, int(ratio * caster.hit_points_max))
    set_wait(caster, violence_pulses(caster) * 2)
