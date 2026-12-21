"""I mob che vivono: vagano, tornano a casa, raccolgono, aiutano, cercano un'arma migliore;
flag `HUGE`, `ANNOYING`, `META_AGG`, `DEADLY`, `GUARDIAN`; interruttore `mobs:` della configurazione."""

from fakes import NS, races, words_i18n
from typing import Any, cast

import pytest

from pachimud.character.ability_tables import load_ability_tables
from pachimud.character.character import Character
from pachimud.character.enums import Position
from pachimud.command.fight_skills import too_big
from pachimud.command.registry import COMMANDS
from pachimud.command.misc import guard
from pachimud.config.paths import PACKAGED_DEFINITIONS
from pachimud.packs.classic import definitions_path as CLASSIC_DEFINITIONS
from pachimud.config.schema.pachimud import MobsConfig, PachimudConfig
from pachimud.fight import combat
from pachimud.mob import behavior
from pachimud.mob.mob import Mob
from pachimud.object.enums import ObjectWearPosition as P
from pachimud.object.object import Object
from pachimud.object.schema.loader_object import GenericProto, WeaponProto
from pachimud.zone.room.enums import Direction, DoorFlag, SectorType


def make_room(vnum: int, zone: int = 1, **kw: Any) -> Any:
    room = NS(vnum=vnum, is_void=False, zone_id=zone, ext={}, exits={}, characters_present=[], objects_present=[], sector_type=SectorType.FIELD,
              flags=kw.pop("flags", []), **kw)
    room.said = []
    room.echo = lambda key, *a, **k: room.said.append(key)

    def enter(critter: Any, direction: str | None = None) -> Any:
        if critter in room.characters_present:
            return None
        if critter.room is not None and not critter.room.is_void and critter in critter.room.characters_present:
            critter.room.characters_present.remove(critter)
        critter.room = room  # lo aggiunge a `characters_present`
        return room

    room.enter = enter
    return room


def link(a: Any, b: Any, d: Direction, **door: Any) -> None:
    def one(src: Any, dst: Any, direction: Direction) -> None:
        src.exits[direction] = NS(target_room=dst, target_vnum=dst.vnum, door_flag=door.get("door_flag", DoorFlag.NONE),
                                  is_open=door.get("is_open", True), climb=False, keywords=None, door_name=None, is_male=False)

    one(a, b, d)
    one(b, a, d.opposite)


@pytest.fixture
def world() -> Any:
    """Tre stanze in fila (1 - 2 - 3, verso nord), tutte nella zona 1, e un mondo senza server."""
    rooms = {n: make_room(n) for n in (1, 2, 3)}
    link(rooms[1], rooms[2], Direction.NORTH)
    link(rooms[2], rooms[3], Direction.NORTH)
    srv = NS(room=lambda vnum: rooms[vnum], mobs={}, pcs={}, linkdead={}, ability_tables=load_ability_tables([PACKAGED_DEFINITIONS, CLASSIC_DEFINITIONS]),
             race_manager=NS(races=races()), i18n=words_i18n())
    return NS(rooms=rooms, srv=srv)


def mob(world: Any, room: int = 1, **kw: Any) -> Mob:
    flags = kw.pop("flags", [])
    m = Mob(srv=world.srv, name=kw.pop("name", "Orco"), keywords="orco", is_mob=True, flags=flags, hit_points_current=50,
            hit_points_max=50, level=5, strength=14, dexterity=14, race_id=kw.pop("race_id", "orc"), **kw)
    m.room = world.rooms[room]
    m.home_vnum = room
    world.srv.mobs[len(world.srv.mobs) + 1] = m
    return m


def player(world: Any, room: int = 1, **kw: Any) -> Any:
    said: list[str] = []
    pl = type("Pl", (), {"language": "en", "t": lambda s, k, **kw: k, "send_message": said.append, "tell": lambda s, *x: said.extend(x)})()
    ch = Character(srv=world.srv, name=kw.pop("name", "Eroe"), hit_points_current=50, hit_points_max=50, player=pl, **kw)  # type: ignore[arg-type]
    ch.room = world.rooms[room]
    ch.said = said
    return ch


def forced_step(monkeypatch: Any) -> None:
    """Il tiro di `wander` che fa sempre muovere, sulla prima direzione possibile."""
    monkeypatch.setattr(behavior, "randint", lambda lo, hi: hi)
    monkeypatch.setattr(behavior, "choice", lambda pool: pool[0])


# ---------------------------------------------------------------- vagare


def test_un_mob_senza_sentinel_vaga_e_uno_sentinel_no(world: Any, monkeypatch: Any) -> None:
    forced_step(monkeypatch)
    walker, sentinel = mob(world), mob(world, flags=["sentinel"])
    assert behavior.wander(walker) and walker.room is world.rooms[2]
    assert not behavior.wander(sentinel) and sentinel.room is world.rooms[1]


def test_gli_alias_dei_flag_valgono_come_il_nome_canonico(world: Any, monkeypatch: Any) -> None:
    forced_step(monkeypatch)
    world.rooms[2].zone_id = 2
    assert not behavior.wander(mob(world, flags=["stay_area"]))  # STAY_AREA e' STAY_ZONE
    assert behavior.has(mob(world, flags=["meta-aggressive"]), "META_AGG") and behavior.has(mob(world, flags=["Guarding"]), "GUARDIAN")
    assert behavior.has(world.rooms[1], "NO_MOB") is False
    world.rooms[1].flags = ["no-mob"]
    assert behavior.has(world.rooms[1], "NO_MOB")


def test_i_mob_fissi_non_vagano(world: Any, monkeypatch: Any) -> None:
    forced_step(monkeypatch)
    keeper, banker, trainer = mob(world, is_banker=True), mob(world, receptionist=True), mob(world, teaches_skill_ids=["bash"])
    assert not any(behavior.wander(m) for m in (keeper, banker, trainer))


def test_quando_resta_fermo_o_si_muove_dipende_dal_tiro(world: Any, monkeypatch: Any) -> None:
    """Con `k` uscite libere resta fermo se il tiro 1..3+k e' al massimo 3 (porta oltre la quinta: fermo)."""
    walker = mob(world)  # una sola uscita libera: tiro 1..4
    monkeypatch.setattr(behavior, "randint", lambda lo, hi: 3)
    assert not behavior.wander(walker) and walker.room is world.rooms[1]
    monkeypatch.setattr(behavior, "randint", lambda lo, hi: 4)
    monkeypatch.setattr(behavior, "choice", lambda pool: pool[0])
    assert behavior.wander(walker)


def test_non_va_dove_non_deve(world: Any, monkeypatch: Any) -> None:
    forced_step(monkeypatch)
    r1, r2 = world.rooms[1], world.rooms[2]
    for flag in ("NO_MOB", "DEATH", "no-mob"):
        r2.flags = [flag]
        assert not behavior.wander(mob(world)), flag
    r2.flags = []
    r1.exits[Direction.NORTH].door_flag, r1.exits[Direction.NORTH].is_open = DoorFlag.CLOSABLE, False
    assert not behavior.wander(mob(world))  # una porta chiusa non si attraversa
    r1.exits[Direction.NORTH].is_open = True  # aperta si'
    assert behavior._can_enter(mob(world), r1.exits[Direction.NORTH])
    r1.exits[Direction.NORTH].climb = True
    assert not behavior.wander(mob(world))  # un'uscita da scalare nemmeno
    r1.exits[Direction.NORTH].climb = False
    r2.zone_id = 2
    assert not behavior.wander(mob(world, flags=["STAY_ZONE"]))  # resta nella sua zona
    assert behavior.wander(mob(world))  # senza STAY_ZONE va


def test_un_pesce_vaga_solo_nell_acqua(world: Any, monkeypatch: Any) -> None:
    forced_step(monkeypatch)
    fish = mob(world, race_id="fish")
    assert not behavior.wander(fish)
    world.rooms[2].sector_type = SectorType.WATER_SWIM
    assert behavior.wander(fish)


def test_chi_combatte_dorme_segue_o_e_comandato_non_vaga(world: Any, monkeypatch: Any) -> None:
    forced_step(monkeypatch)
    hero = player(world)
    for change in (lambda m: setattr(m, "fighting", hero), lambda m: setattr(m, "position", Position.SLEEPING),
                   lambda m: setattr(m, "position", Position.SITTING), lambda m: setattr(m, "following", cast(Any, hero)),
                   lambda m: setattr(m, "player", object()), lambda m: m.affects.update(CHARM=5),
                   lambda m: setattr(m, "mounted_on", hero)):
        m = mob(world)
        change(m)
        behavior._live(m, MobsConfig())
        assert m.room is world.rooms[1]


def test_il_movimento_dei_mob_si_rigenera_al_tick(world: Any) -> None:
    """Ogni passo costa un punto di movimento: senza rigenerazione un mob vagante si fermerebbe per sempre."""
    from pachimud.character.regen import tick_mob

    m = mob(world)
    m.move_max, m.move_current = 100, 1
    tick_mob(m)
    assert m.move_current > 1
    m.move_current = m.move_max
    tick_mob(m)
    assert m.move_current == m.move_max


def test_un_mob_stanco_non_vaga(world: Any, monkeypatch: Any) -> None:
    forced_step(monkeypatch)
    m = mob(world)
    m.move_max, m.move_current = 100, 0
    assert not behavior.wander(m) and m.room is world.rooms[1]


# ---------------------------------------------------------------- tornare a casa


def test_un_sentinel_spostato_torna_a_casa_passo_passo(world: Any) -> None:
    sentinel = mob(world, flags=["SENTINEL"])
    world.rooms[3].enter(sentinel)
    assert behavior.home_return(sentinel) and sentinel.room is world.rooms[2]
    assert behavior.home_return(sentinel) and sentinel.room is world.rooms[1]
    assert not behavior.home_return(sentinel)  # e' a casa
    assert not behavior.home_return(mob(world))  # chi non e' sentinel non torna


def test_senza_strada_si_teletrasporta_con_il_fumo(world: Any) -> None:
    sentinel = mob(world, flags=["SENTINEL"])
    world.rooms[3].enter(sentinel)
    world.rooms[3].exits[Direction.SOUTH].is_open = False  # la strada di casa e' sbarrata da una porta chiusa
    world.rooms[3].exits[Direction.SOUTH].door_flag = DoorFlag.CLOSABLE
    assert behavior.home_return(sentinel) and sentinel.room is world.rooms[1]
    assert "fight.alive.vanish" in world.rooms[3].said and "fight.alive.appear" in world.rooms[1].said


def test_un_mob_senza_casa_resta_dove_e(world: Any) -> None:
    sentinel = mob(world, flags=["SENTINEL"])
    sentinel.home_vnum = None
    world.rooms[3].enter(sentinel)
    assert not behavior.home_return(sentinel)


# ---------------------------------------------------------------- raccogliere


def item(vnum: int, cost: int, short: str = "una cosa", **kw: Any) -> Object:
    return Object(GenericProto(vnum=vnum, object_type="TRASH", keywords="cosa", short_description=short, long_description="l",
                               wear_flags=kw.pop("wear_flags", ["TAKE"]), cost=cost, weight=1, **kw))


def test_scavenger_prende_l_oggetto_piu_caro(world: Any, monkeypatch: Any) -> None:
    monkeypatch.setattr(behavior, "randint", lambda lo, hi: 1)  # 4 volte su 5: prende il migliore
    cheap, dear, fixed = item(1, 5), item(2, 90), item(3, 999, wear_flags=[])
    world.rooms[1].objects_present.extend([cheap, dear, fixed])
    m = mob(world, flags=["SCAVENGER"])
    assert behavior.scavenge(m) and m.inventory == [dear] and world.rooms[1].objects_present == [cheap, fixed]


def test_scavenger_non_raccoglie_in_stanza_pacifica_ne_senza_il_flag(world: Any, monkeypatch: Any) -> None:
    monkeypatch.setattr(behavior, "randint", lambda lo, hi: 1)
    world.rooms[1].objects_present.append(item(1, 5))
    assert not behavior.scavenge(mob(world))
    world.rooms[1].flags = ["PEACEFUL"]
    assert not behavior.scavenge(mob(world, flags=["SCAVENGER"])) and len(world.rooms[1].objects_present) == 1


def test_scavenger_rispetta_il_peso_che_puo_portare(world: Any, monkeypatch: Any) -> None:
    monkeypatch.setattr(behavior, "randint", lambda lo, hi: 1)
    heavy = Object(GenericProto(vnum=2, object_type="TRASH", keywords="x", short_description="un macigno", long_description="l",
                                wear_flags=["TAKE"], cost=100, weight=9999))
    world.rooms[1].objects_present.extend([heavy])
    m = mob(world, flags=["SCAVENGER"])
    assert not behavior.scavenge(m) and m.inventory == [] and world.rooms[1].objects_present == [heavy]


def test_scavenger_prende_le_monete(world: Any, monkeypatch: Any) -> None:
    from pachimud.object.object import make_money

    monkeypatch.setattr(behavior, "randint", lambda lo, hi: 1)
    world.rooms[1].objects_present.append(make_money(40, "40 monete"))
    m = mob(world, flags=["SCAVENGER"], gold=0)
    assert behavior.scavenge(m) and m.gold == 40


# ---------------------------------------------------------------- aiutare


def fight(a: Any, b: Any) -> None:
    a.fighting, b.fighting = b, a
    a.position = b.position = Position.FIGHTING


def test_un_mob_aiuta_chi_e_dei_suoi(world: Any, monkeypatch: Any) -> None:
    hits: list[tuple[Any, Any]] = []
    monkeypatch.setattr(combat, "hit", lambda a, b, *r, **k: hits.append((a, b)))
    hero = player(world)
    ally, friend = mob(world, name="Alleato"), mob(world, name="Amico")
    fight(ally, hero)
    assert behavior.assist(friend) and hits == [(friend, hero)]  # stessa razza e non buoni: un altro mob e' amico


def test_un_mob_buono_aiuta_solo_i_buoni_e_uno_cattivo_i_mob(world: Any, monkeypatch: Any) -> None:
    hits: list[Any] = []
    monkeypatch.setattr(combat, "hit", lambda a, b, *r, **k: hits.append((a, b)))
    hero = player(world)
    ally, friend = mob(world, name="Alleato", alignment=500), mob(world, name="Amico", alignment=500)
    fight(ally, hero)
    assert behavior.assist(friend) and hits == [(friend, hero)]  # buono con buono
    hits.clear()
    ally.alignment = 0  # un mob buono non aiuta uno che non lo e'
    assert not behavior.assist(friend) and not hits
    friend.alignment = -500  # uno cattivo aiuta ogni mob della sua razza
    assert behavior.assist(friend) and hits == [(friend, hero)]


def test_un_wimpy_o_chi_e_in_una_stanza_pacifica_non_aiuta(world: Any, monkeypatch: Any) -> None:
    monkeypatch.setattr(combat, "hit", lambda *a, **k: pytest.fail("non deve aiutare"))
    hero = player(world)
    ally, friend = mob(world, name="Alleato"), mob(world, name="Amico", flags=["WIMPY"])
    fight(ally, hero)
    assert not behavior.assist(friend)
    friend.flags = []
    world.rooms[1].flags = ["PEACEFUL"]
    assert not behavior.assist(friend)


def test_un_mob_di_un_altra_razza_non_aiuta(world: Any, monkeypatch: Any) -> None:
    monkeypatch.setattr(combat, "hit", lambda *a, **k: pytest.fail("non deve aiutare"))
    hero = player(world)
    ally, stranger = mob(world, name="Alleato"), mob(world, name="Elfo", race_id="elf")
    fight(ally, hero)
    assert not behavior.assist(stranger)


def test_il_guardiano_difende_il_padrone(world: Any, monkeypatch: Any) -> None:
    hits: list[Any] = []
    monkeypatch.setattr(combat, "hit", lambda a, b, *r, **k: hits.append((a, b)))
    master = player(world, race_id="human")
    pet = mob(world, name="Cane", flags=["GUARDIAN"], race_id="wolf")
    cast(Any, pet).following = master
    pet.affects["CHARM"] = 10
    thug = mob(world, name="Bruto", race_id="orc")
    fight(master, thug)
    assert behavior.guardian(pet) and hits == [(pet, thug)]
    assert "fight.alive.guardian_shout" in world.rooms[1].said or "fight.alive.guardian_roar" in world.rooms[1].said
    pet.flags = []
    assert not behavior.guardian(pet)  # senza GUARDIAN non fa niente


def test_guard_accende_e_spegne_il_flag_solo_per_i_mob(world: Any) -> None:
    hero = player(world)
    guard(hero)
    assert "commands.misc.guard.player" in hero.said
    pet = mob(world, name="Cane")
    cast(Any, pet).following = hero
    guard(pet)
    assert combat.has_flag(pet, "GUARDIAN")
    guard(pet, "on")
    assert pet.flags.count("GUARDIAN") == 1
    guard(pet, "off")
    assert not combat.has_flag(pet, "GUARDIAN")
    guard(pet, "boh")
    assert not combat.has_flag(pet, "GUARDIAN")


# ---------------------------------------------------------------- arma migliore


def sword(vnum: int, count: int, size: int, short: str) -> Object:
    return Object(WeaponProto(vnum=vnum, object_type="WEAPON", keywords="spada", short_description=short, long_description="l",
                              wear_flags=["TAKE", "WIELD"], dice_count=count, die_size=size, weight=3))


def test_un_mob_che_combatte_impugna_l_arma_migliore(world: Any) -> None:
    hero = player(world)
    m = mob(world, damage_dice_count=1, damage_die_size=2)
    weak, strong = sword(1, 1, 4, "una spada corta"), sword(2, 2, 6, "una grande spada")
    m.inventory.append(weak)
    world.rooms[1].objects_present.append(strong)
    fight(m, hero)
    assert behavior.better_weapon(m) and m.equipped[P.WIELD] is strong and weak in m.inventory
    assert not behavior.better_weapon(m)  # ormai ha la migliore


def test_un_mob_cambia_arma_se_ne_ha_una_migliore_in_mano(world: Any) -> None:
    hero = player(world)
    m = mob(world, damage_dice_count=1, damage_die_size=2)
    weak, strong = sword(1, 1, 4, "una spada corta"), sword(2, 2, 6, "una grande spada")
    m.equip(weak, "WIELD")
    m.inventory.append(strong)
    fight(m, hero)
    assert behavior.better_weapon(m) and m.equipped[P.WIELD] is strong and weak in m.room.objects_present + m.inventory


def test_le_mani_nude_valgono_piu_di_un_arma_scarsa(world: Any) -> None:
    hero = player(world)
    m = mob(world, damage_dice_count=3, damage_die_size=8)
    m.equip(sword(1, 1, 2, "un bastoncino"), "WIELD")
    fight(m, hero)
    assert behavior.better_weapon(m) and P.WIELD not in m.equipped


def test_un_animale_non_impugna(world: Any, monkeypatch: Any) -> None:
    hero = player(world)
    monkeypatch.setattr(behavior, "is_humanoid", lambda ch: False)  # la razza del lupo non ha le mani
    wolf = mob(world, race_id="wolf", damage_dice_count=1, damage_die_size=4)
    world.rooms[1].objects_present.append(sword(2, 2, 6, "una spada"))
    fight(wolf, hero)
    assert not behavior.better_weapon(wolf)


# ---------------------------------------------------------------- aggressivita' e flag


def test_aggression_targets_giocatori_annoying_e_meta_agg(world: Any) -> None:
    hero = player(world)
    annoying, plain = mob(world, name="Pazzo", flags=["ANNOYING"], race_id="elf"), mob(world, name="Elfo", race_id="elf")
    aggressive = mob(world, name="Guardia", flags=["AGGRESSIVE"])
    targets = behavior.aggression_targets(aggressive)
    assert hero in targets and annoying in targets and plain not in targets  # i mob solo se ANNOYING
    aggressive.flags = ["AGGRESSIVE", "WIMPY"]
    assert behavior.aggression_targets(aggressive) == []  # un WIMPY attacca solo chi non e' sveglio
    hero.position = Position.SLEEPING
    assert behavior.aggression_targets(aggressive) == [hero]
    meta = mob(world, name="Furia", flags=["META_AGG"], race_id="dragon")
    targets = behavior.aggression_targets(meta)  # chiunque non sia della sua razza, mob compresi
    assert hero in targets and annoying in targets and plain in targets and aggressive in targets and meta not in targets
    assert behavior.aggression_targets(mob(world, name="Mite")) == []  # senza flag non attacca nessuno


def test_un_aggressivo_in_una_stanza_pacifica_ruggisce_impotente(world: Any, monkeypatch: Any) -> None:
    """Mob aggressivo: trovata una vittima, in una stanza `PEACEFUL` il mob non attacca ma ruggisce
    impotente (`check_peaceful` manda al mob il suo testo); fuori attacca."""
    monkeypatch.setattr(behavior, "alive_steps", lambda srv: iter(()))  # solo il giro dell'aggressivita'
    hero = player(world)
    orc = mob(world, flags=["AGGRESSIVE"])
    world.rooms[1].flags = ["PEACEFUL"]
    combat.mobile_activity(world.srv)
    assert world.rooms[1].said == ["fight.aggressive.roar"] and orc.fighting is None and hero.fighting is None
    world.rooms[1].flags = []
    combat.mobile_activity(world.srv)
    assert orc.fighting is hero and world.rooms[1].said == ["fight.aggressive.roar"]


def test_attack_in_una_stanza_pacifica_rifiuta_prima_di_cercare_il_bersaglio(world: Any) -> None:
    """`hit`: `check_peaceful` prima di tutto, anche del bersaglio che manca o non c'e'."""
    hero, orc = player(world, class_levels={"warrior": 5}), mob(world)
    world.rooms[1].flags = ["PEACEFUL"]
    for words in (("orco",), ("drago",), ()):
        COMMANDS["attack"](hero, *words)
    assert hero.said == ["fight.skill.peaceful"] * 3 and hero.fighting is None and orc.fighting is None
    world.rooms[1].flags = []
    COMMANDS["attack"](hero, "drago")
    COMMANDS["attack"](hero)
    assert hero.said[3:] == ["common.no_critter_found", "commands.fight.attack.help.usage"]


def test_meta_agg_non_attacca_chi_e_della_sua_razza_ne_il_padrone(world: Any) -> None:
    meta = mob(world, name="Furia", flags=["META_AGG"], race_id="dragon")
    brother = mob(world, name="Drago", race_id="dragon")
    master = player(world)
    cast(Any, meta).following = master
    assert brother not in behavior.aggression_targets(meta) and master not in behavior.aggression_targets(meta)


def test_un_enorme_non_si_butta_a_terra_se_non_si_e_giganti(world: Any) -> None:
    hero = player(world, class_levels={"warrior": 5})
    huge = mob(world, flags=["HUGE"])
    assert too_big(hero, huge) and not too_big(hero, mob(world))
    giant = mob(world, race_id="giant", name="Gigante")
    assert not too_big(giant, huge)  # un gigante puo'
    fight(hero, huge)
    from pachimud.config.loader import load_yaml
    from pachimud.skill.schema.loader_skill import LoaderSkill

    bash = LoaderSkill.model_validate(load_yaml(CLASSIC_DEFINITIONS / "skills" / "bash.yaml", dict))
    from pachimud.command.definitions import PACKAGED
    from pachimud.command.layers import apply_command_definitions

    apply_command_definitions([PACKAGED, CLASSIC_DEFINITIONS])  # `bash` e' un comando YAML del pacchetto
    world.srv.skill_manager = NS(skills={"bash": bash})  # `bash` e' un comando `type: skill`: l'azione sta nel YAML della skill
    COMMANDS["bash"](hero, "orco")
    assert "skill:bash.errors.too_big" in hero.said


def test_mob_deadly_il_veleno_uccide(world: Any, monkeypatch: Any) -> None:
    from pachimud.config.loader import load_yaml
    from pachimud.skill import effects
    from pachimud.skill.effects import run_effects
    from pachimud.skill.schema.loader_skill import LoaderSkill

    hero = player(world)
    spell = LoaderSkill.model_validate(load_yaml(CLASSIC_DEFINITIONS / "skills" / "poison.yaml", dict))
    monkeypatch.setattr(effects, "saves_spell", lambda *a: False)
    seen: list[int] = []
    who: list[tuple[Any, Any]] = []
    monkeypatch.setattr(effects, "damage", lambda c, v, amount, *a, **k: (seen.append(amount), who.append((c, v))))
    deadly = mob(world, name="Vipera", flags=["DEADLY"])
    run_effects(spell, deadly, hero, 20)
    assert seen == [100] and hero.poison_ticks == 0  # max(10, PF * 2), niente veleno normale
    assert who == [(hero, hero)]  # `damage(victim, victim, ...)`: chi muore non da' esperienza a chi ha lanciato
    prey = mob(world, name="Preda")
    run_effects(spell, deadly, prey, 20)
    assert who[-1] == (prey, prey) and deadly in prey.hated  # `AddHated(victim, ch)` prima del danno
    seen.clear()
    seen.clear()
    run_effects(spell, mob(world, name="Ragno"), hero, 20)
    assert not seen and hero.poison_ticks > 0


# ---------------------------------------------------------------- interruttore


def test_l_interruttore_spegne_tutti_i_comportamenti(world: Any, monkeypatch: Any) -> None:
    forced_step(monkeypatch)
    walker = mob(world)
    world.srv.cfg = NS(mobs=MobsConfig(alive=False))
    behavior.alive_tick(world.srv)
    assert walker.room is world.rooms[1]
    world.srv.cfg = NS(mobs=MobsConfig(wander=False))
    behavior.alive_tick(world.srv)
    assert walker.room is world.rooms[1]  # solo il vagare e' spento
    world.srv.cfg = NS(mobs=MobsConfig())
    behavior.alive_tick(world.srv)
    assert walker.room is world.rooms[2]


def test_la_configurazione_ha_i_mob_vivi_accesi_di_default() -> None:
    cfg = MobsConfig()
    assert (cfg.alive, cfg.wander, cfg.home_return, cfg.scavenge, cfg.assist, cfg.better_weapon) == (True,) * 6
    assert PachimudConfig.model_validate({"start_room": 1, "database_url": "sqlite+aiosqlite://", "mobs": {"alive": False}}).mobs.alive is False


def test_un_mob_rotto_non_ferma_gli_altri(world: Any, monkeypatch: Any) -> None:
    forced_step(monkeypatch)
    broken, healthy = mob(world, name="Rotto"), mob(world, name="Sano")
    real = behavior._live
    monkeypatch.setattr(behavior, "_live", lambda m, cfg, *a: (_ for _ in ()).throw(RuntimeError) if m is broken else real(m, cfg, *a))
    behavior.alive_tick(world.srv)
    assert healthy.room is world.rooms[2]


def test_il_reset_ricorda_la_stanza_di_casa() -> None:
    import inspect

    from pachimud.zone import manager

    assert "mob.home_vnum = mob_reset.room_vnum" in inspect.getsource(manager.ZoneManager)


def test_mob_affects_e_resistenze_del_prototipo() -> None:
    """`affects` permanenti e resistenze del prototipo arrivano al mob e contano nei danni."""
    import pytest
    from pydantic import ValidationError

    from pachimud.character.race.enums import ResistanceFlags
    from pachimud.fight.immunity import pre_proc_dam
    from pachimud.mob.mob import Mob
    from pachimud.mob.schema.loader_mob import LoaderMob

    base: dict[str, Any] = dict(vnum=1, keywords="x", short_description="x", long_description="x", detailed_description="x", level=1, thac0=20,
                armor_class=0, hp_dice="1d1+1", damage_dice="1d1+0")
    proto = LoaderMob(**base, affects=["flying"], resistance=["fire"], immunity=["cold"], vulnerability=["slash"])
    mob = Mob.from_proto(proto)
    assert mob.is_affected("FLYING") and not mob.is_affected("SANCTUARY")
    assert mob.resistance == ResistanceFlags.FIRE
    assert (pre_proc_dam(mob, "fire", 10), pre_proc_dam(mob, "cold", 10), pre_proc_dam(mob, "slash", 10), pre_proc_dam(mob, "pierce", 10)) == (5, -1, 20, 10)
    assert LoaderMob(**base).affects == []
    with pytest.raises(ValidationError):
        LoaderMob(**base, resistance=["FUOCO"])


def engage(m: Mob, ch: Any) -> None:
    m.fighting, ch.fighting = ch, m
    m.position = ch.position = Position.FIGHTING


def test_un_cacciatore_insegue_chi_fugge_e_poi_torna_a_casa(world: Any) -> None:
    m = mob(world, flags=["HUNTING", "SENTINEL"])
    ch = player(world)
    ch.player.show_room = lambda **k: None  # la fuga mostra la stanza nuova
    engage(m, ch)
    assert combat.flee(ch) and ch.room is world.rooms[2] and m.quarry is ch
    m.position = Position.STANDING
    assert behavior.chase(m) and m.room is ch.room
    assert behavior.chase(m) and m.fighting is ch  # raggiunto: lo attacca
    combat.stop_all_fighting_with(m)
    combat.stop_fighting(m)
    behavior.stop_hunt(m)
    assert behavior.home_return(m) and m.room is world.rooms[1]


def test_quali_mob_inseguono_e_quando_rinunciano(world: Any) -> None:
    plain, aggressive = mob(world), mob(world, flags=["AGGRESSIVE"])
    guard_, wimp = mob(world, flags=["AGGRESSIVE", "SENTINEL"]), mob(world, flags=["HUNTING", "WIMPY"])
    assert [behavior.hunts(m, "flag") for m in (plain, aggressive, guard_, wimp)] == [False] * 4
    assert [behavior.hunts(m, "aggressive") for m in (plain, aggressive, guard_, wimp)] == [False, True, False, False]
    assert [behavior.hunts(m, "all") for m in (plain, aggressive, guard_, wimp)] == [True, True, False, False]

    ch = player(world, room=3)
    hunter = mob(world, flags=["HUNTING"])
    behavior.start_hunt(hunter, ch)
    hunter.hunt_steps = 1
    assert behavior.chase(hunter) and hunter.room is world.rooms[2]
    assert not behavior.chase(hunter) and hunter.quarry is None and hunter.going_home  # passi finiti
    behavior.start_hunt(hunter, ch)
    world.rooms[3].zone_id = 2
    assert not behavior.chase(hunter) and hunter.quarry is None  # fuori zona


def test_un_pauroso_fugge_da_chi_e_molto_piu_forte(world: Any) -> None:
    m = mob(world, flags=["AFRAID", "AGGRESSIVE"])
    ch = player(world, class_levels={"warrior": 9})
    assert not behavior.afraid_of(m, ch)
    ch.class_levels = {"warrior": 10}
    assert behavior.afraid_of(m, ch) and ch not in behavior.aggression_targets(m)
    assert behavior._flee_in_fear(m) and m.room is world.rooms[2]


def test_l_arma_conta_i_bonus_e_le_mani_nude_il_bonus_del_mob(world: Any) -> None:
    stick: Any = NS(weapon_dice=(1, 3), affects={})
    magic: Any = NS(weapon_dice=(1, 3), affects={"APPLY_DAMROLL": 4, "HITROLL": 9})
    assert behavior.weapon_average(magic) == behavior.weapon_average(stick) + 4
