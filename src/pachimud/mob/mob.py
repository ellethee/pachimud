from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel

from pachimud.character.creature import Creature
from pachimud.character.enums import Position, Sex
from pachimud.character.race.enums import ResistanceFlags
from pachimud.content.flags import canonical
from pachimud.common.helpers.enum_helpers import get_orred_flag
from pachimud.common.helpers.dice import parse_dice, roll
from pachimud.mount.schema import StableProto
from pachimud.mob.schema.extra_fields import MOB_FIELDS
from pachimud.mob.schema.loader_mob import LoaderMob, MobNoise
from pachimud.shop.schema import ShopProto
from pachimud.spec.catalog import BREATH_ALIASES
from pachimud.trigger.schema import Trigger


@dataclass
class Mob(Creature):
    """Un mob in gioco: una `Creature` creata da un `MobPrototype`, con in piu' i dati del prototipo."""

    vnum: int = 0
    instance_id: int = 0
    zone_id: int = 0
    home_vnum: int | None = None
    """La stanza dove il reset l'ha messo: un `SENTINEL` spostato ci torna."""
    area: str | None = None
    keywords: str = ""
    short_description: str = ""
    long_description: str = ""
    detailed_description: str = ""
    thac0: int = 0
    attacks: float = 1
    """Un golem di livello alto ne ha una meta' in piu'."""
    armor_class: int = 0
    hp_dice_count: int = 0
    hp_die_size: int = 0
    hp_bonus: int = 0
    damage_dice_count: int = 0
    damage_die_size: int = 0
    damage_bonus: int = 0
    flags: list[str] = field(default_factory=list)
    default_position: Position = Position.STANDING
    """La posizione del prototipo: il mob nasce cosi' e ci torna a fine combattimento."""
    clan_id: str | None = None
    noise: MobNoise | None = None
    debuff_skill_id: str | None = None
    persona: str = ""
    shop_id: str | None = None
    shop: ShopProto | None = None
    quest_ids: list[str] = field(default_factory=list)
    is_banker: bool = False
    postmaster: bool = False
    receptionist: bool = False
    weapon_immunity: int | None = None
    permanent_affects: frozenset[str] = frozenset()
    """Effetti sempre attivi del prototipo (`affects`): `is_affected` li vede, nessun tick o dispel li toglie."""
    immunity: ResistanceFlags = ResistanceFlags(0)
    resistance: ResistanceFlags = ResistanceFlags(0)
    vulnerability: ResistanceFlags = ResistanceFlags(0)
    """Resistenze del prototipo, in aggiunta a quelle della razza (`fight/immunity.py`)."""
    breath: list[str] = field(default_factory=list)
    breath_cost: int = 30
    teaches_class_ids: list[str] | None = None
    teaches_skill_ids: list[str] | None = None
    spec: str | None = None
    """La `spec_proc` del mob (`pachimud.spec`)."""
    stable: StableProto | None = None
    """Le cavalcature personali che vende (`mount/schema.py`)."""
    ext: dict[str, Any] = field(default_factory=dict)
    """Dati delle estensioni: i campi del prototipo registrati con `mob_field` (copiati) e lo stato che l'estensione vi aggiunge."""
    mount_owner: str | None = None
    rent_price: int = 0
    ride_bonus: int = 0
    carry_bonus: int = 0
    """Il nome del giocatore di cui e' la cavalcatura personale."""
    tied_by: str | None = None
    """Il nome di chi l'ha legato con `tie` (`lego`): fermo, non lo monta nessun altro."""
    triggers: list[Trigger] = field(default_factory=list)
    fired_triggers: set[int] = field(default_factory=set)
    trigger_vars: dict[str, str] = field(default_factory=dict)
    """Variabili di stato dei trigger (`mpset`), solo in memoria."""
    """Indici dei trigger `hitprcnt` gia' scattati in questo combattimento."""
    quarry: "Creature | None" = field(default=None, repr=False, compare=False)
    """Chi il mob sta inseguendo (`mob/behavior.py`); non si salva."""
    hunt_steps: int = 0
    """Passi che restano all'inseguimento."""
    hunt_rounds: int = 0
    """Giri dei mob che restano all'inseguimento."""
    going_home: bool = False
    """Ha smesso di inseguire e torna alla stanza del reset."""

    @classmethod
    def from_proto(cls, proto: LoaderMob) -> "Mob":
        """Crea un mob dal prototipo letto dal YAML, con i punti ferita tirati.

        Le liste sono copiate: modificarle sul mob non deve cambiare il prototipo condiviso."""
        hp_count, hp_size, hp_bonus = parse_dice(proto.hp_dice)
        dmg_count, dmg_size, dmg_bonus = parse_dice(proto.damage_dice)
        hit_points = roll(hp_count, hp_size, hp_bonus)
        return cls(
            is_mob=True,
            vnum=proto.vnum,
            area=proto.area,
            keywords=proto.keywords,
            persona=proto.persona,
            name=proto.name or proto.short_description,
            short_description=proto.short_description,
            long_description=proto.long_description,
            detailed_description=proto.detailed_description,
            level=proto.level,
            sex=Sex[proto.sex],
            race_id=proto.race_id,
            class_id=proto.class_id,
            strength=proto.strength,
            dexterity=proto.dexterity,
            constitution=proto.constitution,
            intelligence=proto.intelligence,
            wisdom=proto.wisdom,
            charisma=proto.charisma,
            gold=proto.gold,
            experience=proto.experience,
            alignment=proto.alignment,
            thac0=proto.thac0,
            attacks=proto.attacks,
            armor_class=proto.armor_class,
            hp_dice_count=hp_count,
            hp_die_size=hp_size,
            hp_bonus=hp_bonus,
            hit_points_max=hit_points,
            hit_points_current=hit_points,
            damage_dice_count=dmg_count,
            damage_die_size=dmg_size,
            damage_bonus=dmg_bonus,
            flags=[canonical("mob", f) for f in proto.flags],
            position=Position[proto.position],
            default_position=Position[proto.position],
            clan_id=proto.clan_id,
            noise=proto.noise,
            debuff_skill_id=proto.debuff_skill_id,
            shop_id=proto.shop_id,
            shop=proto.shop.model_copy(deep=True) if proto.shop else None,
            quest_ids=list(proto.quest_ids),
            is_banker=proto.is_banker,
            postmaster=proto.postmaster,
            receptionist=proto.receptionist,
            weapon_immunity=proto.weapon_immunity,
            permanent_affects=frozenset(proto.affects),
            immunity=get_orred_flag(ResistanceFlags, proto.immunity),
            resistance=get_orred_flag(ResistanceFlags, proto.resistance),
            vulnerability=get_orred_flag(ResistanceFlags, proto.vulnerability),
            breath=list(proto.breath) or ([BREATH_ALIASES[proto.spec]] if proto.spec in BREATH_ALIASES else []),
            spec=proto.spec,
            stable=proto.stable.model_copy(deep=True) if proto.stable else None,
            ext={k: v.model_copy(deep=True) if isinstance(v, BaseModel) else v for k, v in (proto.model_extra or {}).items() if k in MOB_FIELDS},
            breath_cost=proto.breath_cost,
            teaches_class_ids=list(proto.teaches_class_ids)
            if proto.teaches_class_ids is not None
            else None,
            teaches_skill_ids=list(proto.teaches_skill_ids)
            if proto.teaches_skill_ids is not None
            else None,
            triggers=list(proto.triggers),
        )

    def loginfo(self) -> str:
        """Return a string with basic info about the mob for logging purposes."""
        return f"Mob({self.keywords[0] if self.keywords else self.name} vnum={self.vnum}, level={self.level}, room_vnum={getattr(self, 'current_room_vnum', None)})"
