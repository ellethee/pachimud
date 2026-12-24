"""Magie di utilita': protezioni, scudi, potenziamenti, danno, fascino, utilita'."""

from fakes import NS, races
from typing import Any

import pytest

from pachimud.character.character import Character
from pachimud.character.race.enums import ResistanceFlags
from pachimud.config.loader import load_yaml
from pachimud.config.paths import PACKAGED_DEFINITIONS
from pachimud.packs.classic import definitions_path as CLASSIC_DEFINITIONS
from packfiles import pack_file
from pachimud.fight.combat import armor_class, damage
from pachimud.mob.mob import Mob
from pachimud.fight.immunity import pre_proc_dam
from pachimud.skill import effects
from pachimud.skill.effects import run_effects
from pachimud.skill.schema.loader_skill import LoaderSkill


def spell(name: str) -> LoaderSkill:
    """La skill di serie `name`."""
    path = pack_file("skills", name)
    for extension in ("necromancer", "psionic"):  # le magie del Necromante e i poteri mentali stanno nelle estensioni
        if not path.exists():
            path = PACKAGED_DEFINITIONS.parent / "extras" / extension / "definitions" / "skills" / f"{name}.yaml"
    return LoaderSkill.model_validate(load_yaml(path, dict))


def two(world: Any, room: Any, *names: str) -> tuple[Character, Character]:
    """Due maghi di livello 30 nella stanza; `names` sono le skill che il mondo conosce."""
    a = Character(srv=world, name="Alfa", class_levels={"mage": 30}, level=30, hit_points_current=200, hit_points_max=200)
    b = Character(srv=world, name="Beta", class_levels={"mage": 30}, level=30, hit_points_current=200, hit_points_max=200)
    a.room = b.room = room
    world.mobs, world.pcs, world.linkdead = {}, {}, {}
    world.skill_manager = NS(skills={n: spell(n) for n in names}, affect_skill=lambda n: None)
    world.nokill = False
    world.cfg = NS(pvp=True)
    return a, b


# --- protezioni e scudi ---------------------------------------------------------------------------------------------


def test_protezione_dall_acido_dimezza_il_danno_acido(fake_world: Any) -> None:
    world, room, _ = fake_world
    a, b = two(world, room, "acid_blast")
    run_effects(spell("prot_acid"), a, b, 30)
    assert b.affects["PROT_ACID"] == 3 and pre_proc_dam(b, "acid", 10) == 5 and pre_proc_dam(b, "fire", 10) == 10
    damage(a, b, 40, spell("acid_blast"))
    assert b.hit_points_current == 180


def test_protezione_dagli_elementi_copre_fuoco_freddo_elettricita_e_acido(fake_world: Any) -> None:
    world, room, _ = fake_world
    a, b = two(world, room)
    run_effects(spell("prot_elements"), a, b, 30)
    assert all(pre_proc_dam(b, e, 10) == 5 for e in ("fire", "cold", "elec", "acid")) and pre_proc_dam(b, "energy", 10) == 10


@pytest.mark.parametrize("sid", ["immune_poison", "immune_poison_greater", "immune_poison_red_wyvern"])
def test_immune_al_veleno_blocca_il_veleno(fake_world: Any, sid: str) -> None:
    world, room, _ = fake_world
    a, b = two(world, room)
    run_effects(spell(sid), a, b, 30)
    run_effects(spell("poison"), a, b, 30)
    assert not b.is_affected("POISON")
    run_effects(spell(sid), a, b, 30)  # gia' protetto: non lo rifa'
    assert b.affects[sid.upper()] == 3


def test_immune_al_risucchio_di_energia_dimezza_il_negativo(fake_world: Any) -> None:
    world, room, _ = fake_world
    a, b = two(world, room)
    run_effects(spell("immune_energy_drain"), a, b, 30)
    assert b.affect_mods["IMMUNE_ENERGY_DRAIN"]["immune"] == int(ResistanceFlags.NEGATIVE)


@pytest.mark.parametrize("sid", ["ice_shield", "bone_shield", "light_shield"])
def test_scudi_come_armatura(fake_world: Any, sid: str) -> None:
    world, room, _ = fake_world
    a, b = two(world, room)
    ca = armor_class(b)
    run_effects(spell(sid), a, b, 30)
    assert armor_class(b) == ca - 20 and b.affects[sid.upper()] == 24
    effects.revert_affect(b, sid.upper())
    assert armor_class(b) == ca


# --- potenziamenti e ripristini -------------------------------------------------------------------------------------


@pytest.mark.parametrize(("sid", "low", "high"), [("giants_strength", 3, 7), ("titans_strength", 5, 9)])
def test_forza_dei_giganti_e_dei_titani_alzano_la_forza(fake_world: Any, sid: str, low: int, high: int) -> None:
    world, room, _ = fake_world
    a, b = two(world, room)
    base = b.strength
    run_effects(spell(sid), a, b, 30)
    assert low <= b.strength - base <= high and b.affects[sid.upper()] == 60
    effects.revert_affect(b, sid.upper())
    assert b.strength == base


def test_rimuovi_silenzio_toglie_il_silenzio(fake_world: Any, monkeypatch: Any) -> None:
    world, room, _ = fake_world
    a, b = two(world, room)
    monkeypatch.setattr(effects, "saves_spell", lambda *args: False)
    run_effects(spell("silence"), a, b, 30)
    assert b.is_affected("SILENCE")
    run_effects(spell("remove_silence"), a, b, 30)
    assert not b.is_affected("SILENCE")


def test_mana_ridona_quattro_punti_per_livello_a_chi_lancia(fake_world: Any) -> None:
    world, room, _ = fake_world
    a, _ = two(world, room)
    a.mana_max, a.mana_current = 500, 300
    mana = spell("mana")
    run_effects(mana, a, a, 30)
    assert mana.mana == 200 and a.mana_current == 300 + 4 * 30  # il costo lo toglie `cast`


# --- danno ad area e a catena ---------------------------------------------------------------------------------------


def arena(world: Any, room: Any, level: int = 40) -> tuple[Character, list[Mob]]:
    """Un mago di livello `level` e due mob da 400 punti ferita nella stanza; il tiro salvezza non riesce mai."""
    pg = Character(srv=world, name="Mago", class_levels={"mage": level}, level=level, mana_current=500, mana_max=500)
    pg.room = room
    mobs = [Mob(srv=world, name=n, keywords=n, is_mob=True, hit_points_current=400, hit_points_max=400, level=10) for n in ("orco", "troll")]
    for m in mobs:
        m.room = room
    world.mobs, world.pcs, world.linkdead = {1: mobs[0], 2: mobs[1]}, {}, {}
    world.skill_manager = NS(skills={}, affect_skill=lambda n: None)
    return pg, mobs


@pytest.mark.parametrize("sid", ["incendiary_cloud", "foul_cloud", "poison_cloud", "ice_whirlwind"])
def test_le_nubi_ferisce_tutti_i_nemici_e_non_chi_lancia(fake_world: Any, monkeypatch: Any, sid: str) -> None:
    world, room, _ = fake_world
    pg, (orco, troll) = arena(world, room)
    monkeypatch.setattr(effects, "saves_spell", lambda *args: False)
    run_effects(spell(sid), pg, orco, 40)
    assert orco.hit_points_current < 400 and troll.hit_points_current < 400 and pg.hit_points_current == pg.hit_points_max


def test_nube_incendiaria_ha_i_suoi_livelli(fake_world: Any) -> None:
    cloud = spell("incendiary_cloud")
    assert cloud.levels == {"mage": 45, "sorcerer": 45} and cloud.mana == 60 and cloud.element == "fire"


def test_nube_velenosa_e_dimezzata_dalla_protezione_dal_veleno(fake_world: Any) -> None:
    world, room, _ = fake_world
    a, b = two(world, room)
    assert spell("poison_cloud").element == "poison" and spell("ice_whirlwind").element == "cold"
    b.affect_mods["X"] = {"m_immune": int(ResistanceFlags.POISON)}
    assert pre_proc_dam(b, "poison", 10) == -1  # immune al veleno: nessun danno


def test_fulmine_a_catena_salta_con_un_dado_in_meno(fake_world: Any, monkeypatch: Any) -> None:
    from pachimud.skill import utility_spells

    world, room, _ = fake_world
    pg, (orco, troll) = arena(world, room, 25)
    rolls: list[int] = []
    monkeypatch.setattr(utility_spells, "roll", lambda n, d: rolls.append(n) or n * d)
    run_effects(spell("chain_lightning"), pg, orco, 25)
    assert rolls == [25, 24] and orco.hit_points_current == 400 - 150 and troll.hit_points_current == 400 - 144


def test_missile_freddo_e_un_missile_magico_di_freddo(fake_world: Any) -> None:
    world, room, _ = fake_world
    pg, (orco, _) = arena(world, room, 20)
    run_effects(spell("cold_missile"), pg, orco, 20)
    assert 400 - orco.hit_points_current >= 11 + 11 and spell("cold_missile").element == "cold"


# --- percezione e utilita' (handler di skill/utility_spells.py) ---------------------------------------------------------


def spy_messages(monkeypatch: Any) -> list[str]:
    """Le chiavi dei messaggi che ricevono i personaggi (`t` ritorna la chiave, `message` la registra)."""
    log: list[str] = []
    monkeypatch.setattr(Character, "t", lambda self, key, **params: key)
    monkeypatch.setattr(Character, "message", lambda self, text: log.append(text))
    return log


@pytest.mark.parametrize(("alignment", "step"), [(800, 0), (700, 1), (351, 1), (0, 4), (-26, 5), (-701, 8), (-1000, 8)])
def test_vedi_allineamento_sceglie_la_frase_dalle_soglie(fake_world: Any, monkeypatch: Any, alignment: int, step: int) -> None:
    world, room, _ = fake_world
    a, b = two(world, room)
    log = spy_messages(monkeypatch)
    b.alignment = alignment
    run_effects(spell("know_alignment"), a, b, 30)
    assert log == [f"skill:know_alignment.align.{step}"]


def test_individua_veleno_dice_se_il_bersaglio_e_avvelenato(fake_world: Any, monkeypatch: Any) -> None:
    world, room, _ = fake_world
    a, b = two(world, room)
    log = spy_messages(monkeypatch)
    run_effects(spell("detect_poison"), a, b, 30)
    b.affects["POISON"] = 5
    run_effects(spell("detect_poison"), a, b, 30)
    run_effects(spell("detect_poison"), a, a, 30)
    assert log == ["skill:detect_poison.other.healthy", "skill:detect_poison.other.poisoned", "skill:detect_poison.self.healthy"]


def test_scaccia_fa_fuggire_solo_i_non_morti_piu_deboli(fake_world: Any, monkeypatch: Any) -> None:
    from pachimud.skill import utility_spells

    world, room, _ = fake_world
    pg, (orco, troll) = arena(world, room, 30)
    spy_messages(monkeypatch)
    orco.race_id, troll.race_id = "zombie", "orc"
    fled: list[Any] = []
    monkeypatch.setattr(utility_spells, "flee", lambda who: fled.append(who) or True)
    monkeypatch.setattr(utility_spells, "saves_spell", lambda *args: False)
    run_effects(spell("turn_undead"), pg, orco, 30)
    run_effects(spell("turn_undead"), pg, troll, 30)  # non e' un non morto
    run_effects(spell("turn_undead"), pg, orco, 10)  # livello pari o minore: impotente
    assert fled == [orco]


def test_calma_toglie_l_aggressivita_a_un_mob(fake_world: Any, monkeypatch: Any) -> None:
    from pachimud.skill import utility_spells

    world, room, _ = fake_world
    pg, (orco, troll) = arena(world, room, 30)
    spy_messages(monkeypatch)
    orco.flags = ["aggressive", "sentinel"]
    monkeypatch.setattr(utility_spells, "hit_or_miss", lambda *args: False)
    run_effects(spell("calm"), pg, orco, 30)
    assert "aggressive" in orco.flags
    monkeypatch.setattr(utility_spells, "hit_or_miss", lambda *args: True)
    run_effects(spell("calm"), pg, orco, 30)
    assert orco.flags == ["sentinel"]


def test_incanta_armatura(fake_world: Any) -> None:
    from pachimud.object.object import Object
    from pachimud.object.schema.loader_object import ArmorProto
    from pachimud.skill.effects import run_object_effects

    world, room, _ = fake_world
    a, _ = two(world, room)
    a.alignment = -500
    armor = Object(ArmorProto(vnum=5, keywords="elmo", short_description="un elmo", long_description="x", object_type="ARMOR"))
    run_object_effects(spell("enchant_armor"), a, armor, 45)
    assert armor.affects == {"ARMOR": -3, "SAVE_ALL": -1} and {"MAGIC", "ANTI_GOOD", "ANTI_NEUTRAL"} <= set(armor.extra_flags)
    run_object_effects(spell("enchant_armor"), a, armor, 55)  # gia' magica: nulla
    assert armor.affects == {"ARMOR": -3, "SAVE_ALL": -1}
    plain = Object(ArmorProto(vnum=6, keywords="scudo", short_description="uno scudo", long_description="x", object_type="ARMOR"))
    run_object_effects(spell("enchant_armor"), a, plain, 20)
    assert plain.affects == {"ARMOR": -1, "SAVE_ALL": 0}


# --- fascino (incanta mostro, incanta vegetale, amicizia animali) ---------------------------------------------------


def charmer(world: Any, room: Any, monkeypatch: Any, level: int = 30) -> Character:
    """Un mago con Carisma 14 e le tabelle di abilita'; i mob non hanno razza e il tiro salvezza non riesce mai."""
    from pachimud.character.ability_tables import load_ability_tables
    from pachimud.skill import followers

    world.ability_tables = load_ability_tables([PACKAGED_DEFINITIONS, *CLASSIC_DEFINITIONS])
    pg = Character(srv=world, name="Mago", class_levels={"mage": level}, level=level, charisma=14, mana_current=100, mana_max=100)
    pg.room = room
    room.echo = lambda *a, **k: None
    monkeypatch.setattr(Mob, "race_def", property(lambda self: None))
    monkeypatch.setattr(followers, "is_kind", lambda who, kind: kind in races()[who.race_id].kinds)  # la razza e' tolta, le categorie no
    monkeypatch.setattr(followers, "saves_spell", lambda who, kind: False)
    return pg


def critter(world: Any, room: Any, race: str, **kw: Any) -> Mob:
    """Un mob di razza `race` nella stanza."""
    mob = Mob(srv=world, name=race, keywords=race, is_mob=True, level=5, race_id=race, **kw)
    mob.room = room
    return mob


def test_incanta_mostro_vale_per_i_non_umanoidi_ma_non_per_le_piante(fake_world: Any, monkeypatch: Any) -> None:
    from pachimud.skill import followers

    world, room, _ = fake_world
    pg = charmer(world, room, monkeypatch)
    spy_messages(monkeypatch)
    wolf, tree = critter(world, room, "wolf"), critter(world, room, "tree")
    skill = spell("charm_monster")
    followers.charm(skill, pg, tree, 30, "monster")
    assert not tree.is_affected("CHARM")
    followers.charm(skill, pg, wolf, 30, "monster")
    assert wolf.following is pg and wolf.is_affected("CHARM")


def test_incanta_vegetale_vale_solo_per_le_piante_anche_piu_forti(fake_world: Any, monkeypatch: Any) -> None:
    from pachimud.skill import followers

    world, room, _ = fake_world
    pg = charmer(world, room, monkeypatch, 10)
    spy_messages(monkeypatch)
    wolf, tree = critter(world, room, "wolf"), critter(world, room, "tree")
    tree.level = 20  # fino a dieci livelli sopra chi lancia
    skill = spell("charm_veggie")
    followers.charm(skill, pg, wolf, 10, "veggie")
    assert not wolf.is_affected("CHARM")
    run_effects(skill, pg, tree, 10)
    assert tree.following is pg and tree.is_affected("CHARM")


@pytest.mark.parametrize(("kind", "race", "immunity"), [("person", "human", 0), ("monster", "wolf", 0), ("monster", "wolf", 4), ("veggie", "tree", 2)])
def test_il_fascino_fallisce_su_chi_e_immune_alle_armi(fake_world: Any, monkeypatch: Any, kind: str, race: str, immunity: int) -> None:
    """`charm person`, `charm monster` e `charm veggie`: chi e' immune alle armi (`IMM_NONMAG`,
    `IMM_PLUS1`..`4`) resiste come chi e' immune al fascino (fascino fallito: il mob attacca chi lancia)."""
    from pachimud.skill import followers

    world, room, _ = fake_world
    pg = charmer(world, room, monkeypatch)
    spy_messages(monkeypatch)
    monkeypatch.setattr(followers, "randint", lambda a, b: a)  # fascino fallito: il mago puro non la scampa (unico tiro del percorso)
    victim = critter(world, room, race, weapon_immunity=immunity)
    followers.charm(spell(f"charm_{kind}"), pg, victim, 30, kind)
    assert victim.following is None and not victim.is_affected("CHARM") and victim.fighting is pg
    victim.weapon_immunity = None  # senza immunita' il fascino riesce (e ferma il combattimento appena iniziato)
    followers.charm(spell(f"charm_{kind}"), pg, victim, 30, kind)
    assert victim.following is pg and victim.is_affected("CHARM")


def test_amicizia_animali_vuole_un_animale_neutrale_una_volta_al_giorno(fake_world: Any, monkeypatch: Any) -> None:
    world, room, _ = fake_world
    pg = charmer(world, room, monkeypatch, 10)
    log = spy_messages(monkeypatch)
    skill = spell("animal_friendship")
    wolf, elf = critter(world, room, "wolf", hit_points_max=30, flags=["aggressive"]), critter(world, room, "elf", hit_points_max=30)
    run_effects(skill, pg, elf, 10)
    run_effects(skill, pg, critter(world, room, "bear", alignment=-500, hit_points_max=30), 10)
    run_effects(skill, pg, critter(world, room, "bear", hit_points_max=41), 10)  # piu' di 4 punti ferita per livello
    assert log == ["skill:animal_friendship.only_animals", "skill:animal_friendship.only_neutral", "skill:animal_friendship.too_strong"]
    run_effects(skill, pg, wolf, 10)
    assert wolf.following is pg and wolf.affects["CHARM"] == 36 and pg.affects["ANIMAL_FRIENDSHIP"] == 24
    assert [f.lower() for f in wolf.flags] == ["sentinel"]
    run_effects(skill, pg, critter(world, room, "wolf", hit_points_max=30), 10)
    assert log[-1] == "skill:animal_friendship.once_a_day"


# --- nomi italiani e oggetti delle magie gia' presenti (soffi, poteri psionici) ---------------------------------------


@pytest.mark.parametrize(("sid", "it", "types"), [("fire_breath", "Soffio infuocato", ["potion", "scroll"]), ("geyser", "Geyser", ["scroll", "wand", "staff"]),
                                                  ("scry", "Scorgere", ["scroll", "wand", "staff"]), ("psychic_crush", "Schiaccia psiche", ["scroll", "wand", "staff"]),
                                                  ("psi_summon", "Evocazione psionica", [])])
def test_i_soffi_e_i_poteri_psionici_hanno_nome_italiano_e_oggetti(sid: str, it: str, types: list[str]) -> None:
    skill = spell(sid)
    assert skill.title("it") == it and skill.item_types == types
