from fakes import NS
from typing import Any, cast

from pachimud.config.balance import balance
from pachimud.packs.classic import definitions_path as CLASSIC_DEFINITIONS
from pachimud.character.character import Character
from pachimud.character.enums import Position
from pachimud.fight import combat
from pachimud.fight.combat import (
    change_alignment, damage, exp_for_kill, flee, hit_or_miss, perform_violence, update_pos, weapon_damage,
)
from pachimud.mob.mob import Mob
from pachimud.object.object import Object
from pachimud.object.schema.loader_object import WeaponProto


def world_of(world: Any, *creatures: Any) -> Any:
    """Il mondo finto con `creatures` (mob) a disposizione dei round."""
    world.mobs = {i: c for i, c in enumerate(creatures)}
    world.pcs, world.linkdead = {}, {}
    return world


def mob(world: Any, room: Any, **kw: Any) -> Mob:
    m = Mob(srv=world, name="orco", is_mob=True, hit_points_current=10, hit_points_max=10, **kw)
    m.room = room
    return m


def test_update_pos_segue_i_punti_ferita() -> None:
    c = Mob()
    for hp, pos in ((5, Position.STANDING), (0, Position.STUNNED), (-3, Position.INCAPACITATED),
                    (-6, Position.MORTALLY_WOUNDED), (-11, Position.DEAD)):
        c.hit_points_current = hp
        update_pos(c)
        assert c.position == pos
    c.hit_points_current, c.position = 3, Position.STUNNED
    update_pos(c)
    assert c.position == Position.STANDING


def test_chi_dorme_viene_sempre_colpito_e_prende_piu_danno(fake_world: Any) -> None:
    world, room, _ = fake_world
    a, b = mob(world, room, thac0=20, armor_class=100), mob(world, room, armor_class=100)
    b.position = Position.SLEEPING
    assert all(hit_or_miss(a, b) for _ in range(50))
    a.damage_dice_count, a.damage_die_size = 1, 1
    assert weapon_damage(a, b, None) == 2  # 1 * (1 + (7-4)//3)
    assert weapon_damage(a, mob(world, room), None) == 1


def test_la_destrezza_alta_rende_piu_difficile_da_colpire(fake_world: Any, monkeypatch: Any) -> None:
    """`dex_defensive` e' negativa per chi e' agile: abbassa la CA della vittima, quindi il colpo manca (e viceversa)."""
    world, room, _ = fake_world
    monkeypatch.setattr(combat, "randint", lambda *a: 10)
    monkeypatch.setattr(combat, "tables", lambda c: NS(defensive=lambda dex: {25: -60, 3: 60}[dex]))
    a = mob(world, room, thac0=20)
    agile, goffo = mob(world, room, armor_class=10, dexterity=25), mob(world, room, armor_class=10, dexterity=3)
    assert not hit_or_miss(a, agile)  # CA (100 - 60) / 10 = 4: 20 - 10 > 4
    assert hit_or_miss(a, goffo)  # CA (100 + 60) / 10 = 16


def test_arma_e_forza(fake_world: Any) -> None:
    world, room, _ = fake_world
    sword = Object(WeaponProto(vnum=1, keywords="spada", short_description="s", long_description="l", object_type="WEAPON",
                               dice_count=2, die_size=1))
    pg = Character(srv=world, strength=18)
    assert weapon_damage(pg, mob(world, room), sword) >= 2 + 0  # 2d1 + todam(18)=0 senza tabelle nel mondo finto


def test_la_morte_lascia_il_cadavere_con_oro_e_oggetti(fake_world: Any) -> None:
    world, room, _ = fake_world
    killer, victim = mob(world, room, damage_dice_count=1, damage_die_size=1), mob(world, room, gold=7)
    victim.hit_points_current = 1
    item = Object(WeaponProto(vnum=2, keywords="x", short_description="x", long_description="x", object_type="WEAPON"))
    victim.inventory.append(item)
    world_of(world, killer, victim)
    damage(killer, victim, 20)  # sotto -11: morto (a -4 sarebbe solo incapace)
    assert victim.is_dead and victim not in room.characters_present
    corpse = room.objects_present[0]
    assert corpse.is_corpse and item in corpse.contents and any(o.state.get("gold") == 7 for o in corpse.contents)
    assert killer.fighting is None and killer.position == Position.STANDING


def test_round_e_fine_del_combattimento(fake_world: Any) -> None:
    world, room, other = fake_world
    a, b = mob(world, room, thac0=1, damage_dice_count=1, damage_die_size=1), mob(world, room, armor_class=100)
    world_of(world, a, b)
    damage(a, b, 0)  # inizia il combattimento anche se manca
    assert a.fighting is b and b.fighting is a and a.is_fighting
    perform_violence(world)
    b.room = other  # b va via: nessuno combatte piu'
    perform_violence(world)
    assert a.fighting is None and a.position == Position.STANDING


def test_fuga(fake_world: Any, monkeypatch: Any) -> None:
    world, room, other = fake_world
    from pachimud.zone.room.enums import Direction
    room.exits = {Direction.NORTH: NS(target_vnum=2, door_flag=0, is_open=True)}
    from pachimud.zone.room.enums import DoorFlag

    room.exits[Direction.NORTH].door_flag = DoorFlag.NONE
    a, b = mob(world, room), mob(world, room)
    moved: list[tuple[int, str | None]] = []
    monkeypatch.setattr(Mob, "move_to_room", lambda self, vnum, d=None: moved.append((vnum, d)))
    world_of(world, a, b)
    damage(a, b, 0)
    assert flee(b) and b.fighting is None and a.fighting is None and moved == [(2, "north")]


def test_esperienza_e_allineamento() -> None:
    killer = Mob(level=20, alignment=0, class_levels={"warrior": 20})
    weak = Mob(level=10, experience=1000, alignment=-1000)
    assert exp_for_kill(killer, weak) == 500  # livello medio 10/20
    assert exp_for_kill(Mob(level=5), Mob(experience=10**9)) == balance.combat.exp_cap
    change_alignment(killer, weak)
    assert killer.alignment == 4  # ((-1000/200)+1) = -4: uccidere un malvagio avvicina al bene


def test_attacchi_per_round_per_classe_e_livello() -> None:
    from pachimud.fight.combat import attack_round, attacks_per_round

    assert attacks_per_round(Mob(class_levels={"thief": 20})) == 1.0
    war = Character(class_levels={"warrior": 20})
    assert attacks_per_round(war) == 2.0 and attacks_per_round(Character(class_levels={"warrior": 60})) == 2.5
    assert attacks_per_round(Character(class_levels={"monk": 16})) == 2.0
    war.affects["HASTE"] = 5
    assert attacks_per_round(war) == 4.0
    seen: list[int] = []
    original = combat.hit
    combat.hit = lambda *a, **k: seen.append(1)
    try:
        pg, victim = Character(class_levels={"warrior": 10}), Mob()  # 1.5 attacchi: 1 intero + 1 extra garantito
        pg.fighting = victim
        attack_round(pg, victim)
    finally:
        combat.hit = original
    assert len(seen) == 2


def test_mob_con_attacchi_frazionari_tira_la_frazione_una_volta(monkeypatch) -> None:
    """Un mezzo attacco non riesce sempre e un valore minuscolo non blocca il server."""
    from pachimud.fight.combat import attack_round

    seen: list[int] = []
    monkeypatch.setattr(combat, "hit", lambda *a, **k: seen.append(1))
    for attacks, roll, expected in ((0.5, 90, 0), (0.5, 10, 1), (0.005, 50, 0), (1.5, 90, 1)):
        seen.clear()
        mob, victim = Mob(attacks=attacks, is_mob=True), Mob()
        mob.fighting = victim
        monkeypatch.setattr(combat, "randint", lambda a, b, r=roll: r)
        attack_round(mob, victim)
        assert len(seen) == expected, (attacks, roll)


def test_la_morte_toglie_un_livello_se_l_esperienza_e_troppo_poca() -> None:
    from test_leveling import make
    from pachimud.character.leveling import death_level_loss

    c, _ = make("human", "warrior")
    c.set_class_level("warrior", 5)
    c.hit_points_max = 100
    c.experience = 0
    death_level_loss(c)
    assert c.levels["warrior"] == 4 and c.hit_points_max == 80


def test_posizione_minima_e_attesa_dei_comandi() -> None:
    from pachimud.command.registry import _allowed

    msgs: list[str] = []
    ch = NS(position=Position.SITTING, wait_until=0.0, t=lambda k: k, message=msgs.append)
    cmd = NS(min_position=Position.STANDING, waits=True, min_level=0, level_cell=None)

    def check(who: Any) -> bool:
        return _allowed(cmd, who)

    assert not check(ch) and msgs == ["fight.denied.sitting"]
    ch.position = Position.STANDING
    assert check(ch)
    ch.wait_until = 10**12
    assert not check(ch) and msgs[-1] == "fight.wait"


def test_doppia_arma_colpisce_con_l_arma_dell_altra_mano_o_la_perde(fake_world: Any, monkeypatch: Any) -> None:
    from pachimud.fight.combat import dual_wield
    from pachimud.object.enums import ObjectWearPosition as W

    world, room, _ = fake_world
    def sword(n: int) -> Object:
        return Object(WeaponProto(vnum=n, keywords="s", short_description="s", long_description="l", object_type="WEAPON"))
    pg, victim = Character(srv=world, dexterity=1), mob(world, room)
    pg.room = room
    main, off = sword(1), sword(2)
    pg.equipped = {W.WIELD: main, W.HOLD: off}
    hits: list[Object | None] = []
    monkeypatch.setattr(combat, "hit", lambda ch, v, weapon=None, **k: hits.append(weapon))
    monkeypatch.setattr(combat, "randint", lambda a, b: b)  # `1d20 > Destrezza` sempre: le armi cadono
    pg.skill_percentages["dual_wield"] = 1000
    dual_wield(pg, victim)
    assert hits == [off]
    pg.skill_percentages["dual_wield"] = 0  # fallisce: con Destrezza 1 cadono tutte e due
    dual_wield(pg, victim)
    assert not pg.equipped and off in room.objects_present and main in room.objects_present


def test_esperienza_di_gruppo(fake_world: Any, monkeypatch: Any) -> None:
    from pachimud.fight.combat import group_gain
    from pachimud.character import leveling

    world, room, _ = fake_world
    got: dict[str, int] = {}
    monkeypatch.setattr(leveling, "gain_exp", lambda m, exp: got.__setitem__(m.name, exp))
    a = Character(srv=world, name="A", level=10, class_levels={"warrior": 10}, grouped=True)
    b = Character(srv=world, name="B", level=10, class_levels={"warrior": 10}, grouped=True)
    a.room = b.room = room
    b.following = a
    a.followers.append(b)
    victim = Mob(experience=1000, level=10)
    group_gain(a, victim)
    # 1000 / (10 + 10) = 50 a livello, x10 = 500, capo +3% (1 giocatore), seguace +1%: ridotto per il livello medio
    assert got == {"A": 515, "B": 505}


def test_esperienza_di_un_seguace_affascinato_va_al_padrone(fake_world: Any, monkeypatch: Any) -> None:
    from pachimud.character import leveling
    from pachimud.fight.combat import group_gain

    world, room, _ = fake_world
    got: dict[str, int] = {}
    monkeypatch.setattr(leveling, "gain_exp", lambda m, exp: got.__setitem__(m.name, got.get(m.name, 0) + exp))
    a = Character(srv=world, name="A", level=10, class_levels={"warrior": 10}, grouped=True)
    pet = Mob(srv=world, name="cane", is_mob=True, level=10, grouped=True, affects={"CHARM": 5})
    a.room = pet.room = room
    cast(Any, pet).following = a  # Character e Mob sono creature diverse: `following` e' tipizzato per una sola
    cast(Any, a).followers.append(pet)
    group_gain(a, Mob(experience=1000, level=10))
    # 1000 / (10 + 10) = 50 a livello: 500 al padrone e 250 (meta') dal seguace
    assert got == {"A": 750}


def test_sneak_hide_e_steal(fake_world: Any, monkeypatch: Any) -> None:
    from pachimud.command.thief_skills import hide_cmd, sneak_cmd, steal_cmd

    world, room, _ = fake_world
    thief = Character(srv=world, name="Ladro", dexterity=10, class_levels={"thief": 8}, level=8,
                      skill_percentages={"sneak": 100, "hide": 100, "steal": 100})
    thief.room = room
    monkeypatch.setattr("random.randint", lambda a, b: 1)
    monkeypatch.setattr("pachimud.command.thief_skills.randint", lambda a, b: 1)
    sneak_cmd(thief)
    assert thief.affects["SNEAK"] == 8
    thief.wait_until = 0.0
    hide_cmd(thief)
    assert thief.hidden
    thief.wait_until = 0.0
    sneak_cmd(thief)  # ripetuto: si smette
    assert "SNEAK" not in thief.affects and not thief.hidden
    victim = mob(world, room, gold=500)
    victim.position = Position.SLEEPING
    victim.name, victim.keywords = "un orco", "orco"
    thief.wait_until = 0.0
    steal_cmd(thief, "coins", "orco")
    assert thief.gold == 1 and victim.gold == 499  # min(number(1000,2000), gold*number(1,10)/100) con tutti i tiri a 1


def test_is_affected_con_un_effetto_sconosciuto_non_solleva() -> None:
    assert not Mob().is_affected("NON_ESISTE")
    m = Mob(affects={"UNA_MAGIA_NUOVA": 3})
    assert m.is_affected("UNA_MAGIA_NUOVA")


def test_un_cadavere_raccolto_si_salva_e_si_ricarica_con_il_contenuto() -> None:
    from pachimud.object.object import make_corpse_object

    corpse = make_corpse_object("un orco", "orco", 5)
    corpse.contents.append(Object(WeaponProto(vnum=7, keywords="x", short_description="x", long_description="x", object_type="WEAPON")))
    data = corpse.to_json()
    back = Object.from_json(data, lambda vnum: Object(WeaponProto(vnum=vnum, keywords="x", short_description="x", long_description="x", object_type="WEAPON")))
    assert back.is_corpse and back.short_description == "il cadavere di un orco" and back.state["decay"] == 5
    assert [o.vnum for o in back.contents] == [7]


def test_weapon_check_mob_immune_alle_armi_non_magiche() -> None:
    from fakes import NS as SimpleNamespace

    from pachimud.fight.immunity import weapon_check

    said: list[str] = []
    ch = SimpleNamespace(levels={"warrior": 10}, level=10, is_mob=False, message=lambda m: said.append(m), t=lambda k, **kw: k)
    ghost = SimpleNamespace(weapon_immunity=0, name="spettro")
    plain = SimpleNamespace(affects={})
    magic = SimpleNamespace(affects={"HITROLL": 1})
    who, nobody, wp, mg = cast(Any, ch), cast(Any, SimpleNamespace(name="x")), cast(Any, plain), cast(Any, magic)
    spook = cast(Any, ghost)
    assert weapon_check(who, nobody, wp, 5) == 5  # senza immunita'
    assert weapon_check(who, spook, wp, 5) == 0 and said == ["fight.weapon_immune.ignored"]
    assert weapon_check(who, spook, mg, 5) == 5
    assert weapon_check(who, spook, None, 5) == 5  # mani nude: bonus +1 (liv. 1-14) > 0, immune solo alle armi non magiche


def test_bonus_al_colpire_di_barbaro_monaco_e_mani_nude(stock_classes: dict) -> None:
    """Barbaro 1-10 +1 ... 45-50 +5 (anche con arma), monaco 1-6 +1 ... 35-50 +5 e altre classi 1-14 +1 ...
    41-50 +4 solo a mani nude."""
    from pachimud.fight.immunity import to_hit_bonus

    def bonus(cls: str, level: int, bare: bool = True) -> int:
        return to_hit_bonus(cast(Any, NS(levels={cls: level}, level=level, class_defs={cls: stock_classes[cls]})), bare)

    assert [bonus("barbarian", lv, False) for lv in (1, 10, 11, 20, 21, 30, 31, 44, 45, 50)] == [1, 1, 2, 2, 3, 3, 4, 4, 5, 5]
    assert [bonus("monk", lv) for lv in (1, 6, 7, 14, 15, 24, 25, 34, 35, 50)] == [1, 1, 2, 2, 3, 3, 4, 4, 5, 5]
    assert [bonus("warrior", lv) for lv in (1, 14, 15, 24, 25, 40, 41, 50)] == [1, 1, 2, 2, 3, 3, 4, 4]
    assert bonus("warrior", 30, False) == 0 and bonus("monk", 30, False) == 0  # con un'arma conta solo il suo bonus


def test_paladino_buono_ha_detect_e_protect_evil() -> None:
    p = Character(name="Galahad", class_levels={"paladin": 10}, alignment=400)
    assert p.is_affected("PROTECT_EVIL") and p.is_affected("DETECT_EVIL")
    p.alignment = 0
    assert not p.is_affected("PROTECT_EVIL")


def test_una_creatura_rotta_non_ferma_i_round_degli_altri(monkeypatch, caplog, fake_world) -> None:
    """Un errore nel round di un mob viene loggato e quel mob smette di combattere; gli altri combattono."""
    from fakes import NS as SimpleNamespace

    from pachimud.fight.combat import perform_violence

    rotto, sano, vittima = Mob(is_mob=True), Mob(is_mob=True), Mob(is_mob=True)
    rotto.fighting = sano.fighting = vittima
    seen: list[Mob] = []

    def fake_attack(ch, victim) -> None:
        if ch is rotto:
            raise RuntimeError("dati rotti")
        seen.append(ch)

    monkeypatch.setattr(combat, "attack_round", fake_attack)
    monkeypatch.setattr(combat, "can_fight", lambda a, b: True)
    monkeypatch.setattr(combat, "awake", lambda c: True)
    world, room, _ = fake_world
    for m in (rotto, sano, vittima):
        m.srv = world
        room.enter(m)
    perform_violence(SimpleNamespace(mobs={1: rotto, 2: sano}, pcs={}, linkdead={}))
    assert seen == [sano] and rotto.fighting is None and "dati rotti" in caplog.text


def test_tetto_pe_di_gruppo_cresce_con_i_membri() -> None:
    """150.000 da soli, +100.000 per ogni altro membro, al massimo 800.000."""
    from pachimud.character.progression import load_progression
    from pachimud.config.paths import PACKAGED_DEFINITIONS

    cap = load_progression([PACKAGED_DEFINITIONS, CLASSIC_DEFINITIONS]).group_exp_cap
    assert [cap.cap(n) for n in (0, 1, 2, 5, 6, 7, 10)] == [150000, 250000, 350000, 650000, 750000, 800000, 800000]


def test_i_messaggi_di_colpo_non_si_compongono_per_chi_non_li_legge(fake_world: Any, monkeypatch: Any) -> None:
    """Prestazioni (F12.4): in una stanza piena di mob il testo del colpo si compone solo per chi lo riceve (giocatori e mob con
    trigger `act`); gli altri mob lo butterebbero."""
    from pachimud.fight import messages

    world, room, _ = fake_world
    a, b, idle, listener = (mob(world, room, level=i) for i in range(1, 5))  # diversi: i dataclass uguali sono "lo stesso" nella stanza
    listener.triggers = [object()]  # type: ignore[attr-defined]
    composed: list[Any] = []
    monkeypatch.setattr(Mob, "t", lambda self, key, **kw: (composed.append(self), key)[1])
    monkeypatch.setattr("pachimud.trigger.engine.act", lambda m, text: None)
    assert not idle.receives_messages and listener.receives_messages
    messages.send(a, b, 3)
    assert idle not in composed and listener in composed


def test_in_una_stanza_pacifica_damage_non_fa_nulla_salvo_il_veleno(fake_world: Any) -> None:
    """Se chi colpisce e' in una stanza `PEACEFUL` il danno e' annullato senza messaggi e nessuno inizia a
    combattere (colpi, abilita', magie, soffi, tiri a distanza); passano solo `SPELL_POISON` e `SPELL_HEAT_STUFF`."""
    from pachimud.config.loader import load_yaml
    from pachimud.skill.schema.loader_skill import LoaderSkill

    world, room, other = fake_world
    a, b = mob(world, room), mob(world, room)
    world_of(world, a, b)
    room.flags = ["peaceful"]
    fireball, poison = (LoaderSkill.model_validate(load_yaml(CLASSIC_DEFINITIONS / "skills" / f"{n}.yaml", dict)) for n in ("fireball", "poison"))
    damage(a, b, 5)
    damage(a, b, 5, fireball)
    assert b.hit_points_current == 10 and a.fighting is None and b.fighting is None
    b.room = other
    damage(a, b, 5, attack="strike", ranged=True)  # si spara da una stanza pacifica: conta la stanza di chi colpisce
    assert b.hit_points_current == 10
    b.room = room
    damage(a, b, 3, poison)
    assert b.hit_points_current == 7
    a.room = other  # chi tira da fuori colpisce chi sta nella stanza pacifica
    damage(a, b, 2, attack="strike", ranged=True)
    assert b.hit_points_current == 5


def test_in_una_stanza_pacifica_hit_e_il_round_fermano_il_combattimento(fake_world: Any) -> None:
    """Chi colpisce o ha il suo round in una stanza
    `PEACEFUL` smette di combattere, senza colpire."""
    world, room, _ = fake_world
    a, b = (mob(world, room, thac0=1, damage_dice_count=1, damage_die_size=1) for _ in range(2))
    world_of(world, a, b)
    damage(a, b, 0)
    assert a.fighting is b and b.fighting is a
    room.flags = ["peaceful"]
    combat.hit(a, b)
    assert a.fighting is None and b.fighting is a and b.hit_points_current == 10
    perform_violence(world)
    assert b.fighting is None and a.hit_points_current == 10


def test_chi_colpisce_libera_il_seguace_e_torna_visibile(fake_world: Any) -> None:
    """Il danno libera `v` se segue `ch` e, se `ch` e' invisibile,
    lo fa riapparire (`appear`: annuncio alla stanza, via l'invisibilita' e quella agli animali)."""
    world, room, _ = fake_world
    said: list[str] = []
    room.echo = lambda key, *a, **k: said.append(key)
    a, b = mob(world, room), mob(world, room)
    world_of(world, a, b)
    a.affects.update({"INVISIBLE": 24, "ANIMAL_INVIS": 24})
    b.affects["CHARM"] = 24
    b.following = a
    a.followers.append(b)
    damage(a, b, 1)
    assert b.following is None and b not in a.followers and not b.is_affected("CHARM")
    assert not a.is_affected("INVISIBLE") and not a.is_affected("ANIMAL_INVIS") and said == ["fight.appear"]
