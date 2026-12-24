"""I numeri di bilanciamento del nucleo (`definitions/tables/balance.yaml`): valori di serie, un mondo li cambia, `validate` ne controlla i nomi."""

from pathlib import Path

from fakes import NS

from pachimud.character.ability_tables import load_ability_tables
from pachimud.character.banking import transfer_fee
from pachimud.character.carry import can_carry_weight
from pachimud.character.character import Character
from pachimud.character.enums import Position
from pachimud.command.stats import stat_lines
from pachimud.config import tables
from pachimud.config.balance import ItemSave, balance
from pachimud.config.paths import PACKAGED_DEFINITIONS
from pachimud.packs.classic import definitions_path as CLASSIC_DEFINITIONS
from pachimud.content import validate_content
from pachimud.fight.combat import tables as ability_tables
from pachimud.zone.room.enums import SectorType


def test_i_valori_di_serie() -> None:
    """Quello che era scritto in Python vale ancora: carico, commissioni, tiri salvezza degli oggetti, memorizzazione."""
    assert balance.carry(8) == 100 and balance.carry(99) == balance.carry(25) == 500
    assert can_carry_weight(8, 10) == 100 * 10 + 10 * 25
    assert transfer_fee(5_000, same_profile=False) == 0 and transfer_fee(100_000, same_profile=True) == 2_000 and transfer_fee(20_000_000, same_profile=False) == 1_000_000
    assert balance.item_save("ARMOR").against(5) == 13 and balance.item_save("LIGHT").against(1) == 15
    assert balance.item_save("BOAT").against(2) == balance.item_save_default  # un tipo che la tabella non elenca
    assert [balance.memorize_per_spell(n) for n in (1, 4, 50, 51, 60)] == [3, 4, 12, 17, 20]
    assert set(balance.movement_cost) == set(SectorType.__members__)


def test_un_mondo_cambia_solo_le_sezioni_che_scrive(tmp_path: Path) -> None:
    """Una mappa si fonde voce per voce, una lista si sostituisce intera; poi tornano i valori di serie."""
    (tmp_path / "tables").mkdir()
    (tmp_path / "tables" / "balance.yaml").write_text("movement_cost: {MOUNTAIN: 9}\nbank_fees:\n  - {up_to: null, same: 1, other: 1}\n")
    before = tables.current_roots()
    try:
        tables.apply_tables([PACKAGED_DEFINITIONS, tmp_path])
        assert balance.movement_cost["MOUNTAIN"] == 9 and balance.movement_cost["FOREST"] == 3
        assert transfer_fee(100_000, same_profile=True) == 1_000
        assert balance.carry(8) == 100  # le altre sezioni restano
    finally:
        tables.apply_tables(before)
    assert balance.movement_cost["MOUNTAIN"] == 6 and transfer_fee(100_000, same_profile=True) == 2_000


def test_un_mondo_cambia_un_numero_di_gioco_senza_toccare_gli_altri(tmp_path: Path) -> None:
    """I numeri di gioco sono a gruppi: se ne scrive uno solo e il resto del gruppo resta; vale subito, anche dove prima era un default."""
    from pachimud.character.rent import RentOffer

    (tmp_path / "tables").mkdir()
    (tmp_path / "tables" / "balance.yaml").write_text("rent: {min_cost: 7}\ncombat: {exp_cap: 99}\n")
    before = tables.current_roots()
    try:
        tables.apply_tables([PACKAGED_DEFINITIONS, tmp_path])
        assert balance.rent.min_cost == 7 and balance.rent.max_objects == 200 and RentOffer().cost == 7
        assert balance.combat.exp_cap == 99 and balance.combat.max_throw == 20
    finally:
        tables.apply_tables(before)
    assert RentOffer().cost == 100 and balance.combat.exp_cap == 150000


def test_validate_controlla_i_nomi_del_bilanciamento(tmp_path: Path) -> None:
    """Un terreno, un tipo di oggetto o un pezzo di golem che non esistono, e scaglioni che non crescono, sono errori."""
    (tmp_path / "tables").mkdir()
    (tmp_path / "tables" / "balance.yaml").write_text(
        "movement_cost: {LAVA: 3}\nitem_saves:\n  SPADA: {fire: 1, cold: 1, elec: 1, blow: 1, acid: 1}\ngolem_armor: {TESTA: 1}\n"
        "bank_fees:\n  - {up_to: 100, same: 1, other: 1}\n  - {up_to: 50, same: 1, other: 1}\n  - {up_to: null, same: 1, other: 1}\n")
    report = validate_content([PACKAGED_DEFINITIONS, tmp_path])
    messages = [i.message for i in report.issues if i.level == "error"]
    assert any("'LAVA'" in m for m in messages) and any("'SPADA'" in m for m in messages) and any("'TESTA'" in m for m in messages)
    assert any("bank_fees" in m for m in messages)


def test_la_stanza_astrale_viene_dal_mondo_e_validate_la_cerca(tmp_path: Path) -> None:
    """Il nucleo non ha un piano astrale (`astral_entrance` vuota); un mondo che ne scrive uno senza stanza ha un errore."""
    assert balance.zone.astral_entrance is None
    (tmp_path / "tables").mkdir()
    (tmp_path / "tables" / "balance.yaml").write_text("zone: {astral_entrance: 987654}\n")
    report = validate_content([PACKAGED_DEFINITIONS, tmp_path])
    assert any("astral_entrance" in i.message and "987654" in i.message for i in report.issues if i.level == "error")
    assert not any("astral_entrance" in i.message for i in validate_content([PACKAGED_DEFINITIONS]).issues)


def test_la_configurazione_vuole_la_stanza_iniziale() -> None:
    """`start_room` non ha un valore di serie: senza, la configurazione non si carica."""
    import pytest
    from pydantic import ValidationError

    from pachimud.config.schema.pachimud import PachimudConfig

    with pytest.raises(ValidationError, match="start_room"):
        PachimudConfig.model_validate({})
    assert PachimudConfig.model_validate({"start_room": 7}).start_room == 7


def test_score_mostra_lo_stesso_bonus_forza_che_applica_il_combattimento() -> None:
    """Con Forza 19 il combattimento da +3 al colpire e +7 al danno (`str_tohit`/`str_todam`): `stat` mostra quelli, non una tabella a parte."""
    player = NS(t=lambda key, **kw: f"{key} {kw}")
    ch = Character(name="Pachi", player=player, strength=19)
    ch.srv = NS(ability_tables=load_ability_tables([PACKAGED_DEFINITIONS, *CLASSIC_DEFINITIONS]))
    lines = stat_lines(ch, ch)
    assert (ability_tables(ch).tohit(19), ability_tables(ch).todam(19)) == (3, 7)
    assert any("'hit': 3" in line and "'damage': 7" in line for line in lines), lines


def test_il_tiro_salvezza_di_un_oggetto_ha_cinque_danni() -> None:
    """`against` legge fuoco, freddo, elettricita', colpo e acido nell'ordine dei tipi di danno 1-5."""
    save = ItemSave(fire=1, cold=2, elec=3, blow=4, acid=5)
    assert [save.against(n) for n in range(1, 6)] == [1, 2, 3, 4, 5]


def test_le_tabelle_di_gioco_vengono_dal_bilanciamento(tmp_path: Path) -> None:
    """Corpo per taglia, categorie, rigenerazione e lingue sono del mondo, non del codice; il nucleo da solo non ha lingue."""
    import random

    from pachimud.character.body import random_body
    from pachimud.character.category import category
    from pachimud.character.race.enums import SizeType

    (tmp_path / "tables").mkdir()
    (tmp_path / "tables" / "balance.yaml").write_text(
        "character:\n  body_by_size: {MEDIUM: {height: 100, weight: 10}}\n  body_spread: 0\n  categories: [{below: 5, name: piccolo}]\n"
        "  category_beyond: grande\n  languages: [common]\nadmin: {countdown_marks: [9, 3]}\n")
    ch = NS(levels={"warrior": 4}, level=4)
    before = tables.current_roots()
    try:
        tables.apply_tables([PACKAGED_DEFINITIONS, tmp_path])
        assert random_body(SizeType.MEDIUM, random.Random(1)) == (100, 10) and random_body(SizeType.TINY, random.Random(1)) == (30, 2)
        assert category(ch) == "piccolo" and category(NS(levels={"warrior": 5}, level=5)) == "grande"
        assert balance.character.languages == ["common"] and balance.admin.countdown_marks == [9, 3]
    finally:
        tables.apply_tables(before)
    assert category(ch) == "newbie" and balance.admin.countdown_marks[0] == 600
    assert tables.read("balance", [PACKAGED_DEFINITIONS])["character"]["languages"] == []  # il nucleo da solo non ha lingue: le porta il pacchetto classic
    assert "gnomish" in tables.read("balance", [PACKAGED_DEFINITIONS, *CLASSIC_DEFINITIONS])["character"]["languages"]


def test_validate_controlla_le_tabelle_di_gioco(tmp_path: Path) -> None:
    """Una taglia o una posizione che non esistono, soglie disordinate e una lingua senza abilita' sono segnalate."""
    (tmp_path / "tables").mkdir()
    (tmp_path / "tables" / "balance.yaml").write_text(
        "character:\n  body_by_size: {MEDIUM: {height: 1, weight: 1}, ENORME: {height: 1, weight: 1}}\n  regen_percent: {FLYING: 100}\n"
        "  categories: [{below: 20, name: a}, {below: 10, name: b}]\n  languages: [klingon]\n"
        "alignment: {steps: [10, 20]}\n")
    report = validate_content([PACKAGED_DEFINITIONS, tmp_path])
    errors = [i.message for i in report.issues if i.level == "error"]
    assert any("'ENORME'" in m for m in errors) and any("'FLYING'" in m for m in errors)
    assert any("character.categories" in m for m in errors) and any("alignment.steps" in m for m in errors)
    assert any("lang_klingon" in i.message for i in report.issues)


def test_i_limiti_di_serie() -> None:
    """I limiti di lunghezza e di quantita' che erano costanti nei moduli valgono ancora; quelli del canale di controllo stanno in `pachimud.yaml`."""
    from pachimud.config.schema.pachimud import LivectlConfig

    limits = balance.limits
    assert (limits.login_tries, limits.password_min, limits.description_max) == (3, 6, 480)
    assert (limits.page_lines, limits.help_width, limits.help_columns, limits.title_max, limits.alias_max) == (22, 80, [16, 50], 150, 80)
    assert (limits.trigger_vars_max, limits.trigger_value_max, limits.trigger_if_depth_max, limits.trigger_objective_step_max) == (50, 200, 25, 1000)
    live = LivectlConfig()
    assert (live.hello_timeout, live.idle_timeout, live.rate_per_second, live.min_token) == (5.0, 300.0, 20, 32)


def test_validate_avvisa_se_la_razza_di_ripiego_non_esiste(tmp_path: Path) -> None:
    """Un mondo che toglie la razza `human` senza cambiare `character.fallback_race` riceve un avviso, non un errore."""
    (tmp_path / "races").mkdir()
    (tmp_path / "races" / "human.yaml").write_text("race_id: human\ndisabled: true\n")
    report = validate_content([PACKAGED_DEFINITIONS, tmp_path])
    assert any("fallback_race" in i.message and i.level == "warning" for i in report.issues)
    (tmp_path / "tables").mkdir()
    (tmp_path / "tables" / "balance.yaml").write_text("character: {fallback_race: elf}\n")
    report = validate_content([PACKAGED_DEFINITIONS, *CLASSIC_DEFINITIONS, tmp_path])
    assert not any("fallback_race" in i.message for i in report.issues)


def test_la_scala_dei_livelli() -> None:
    """I gradi stanno in `balance.levels` e crescono; un ordine sbagliato si rifiuta; i nomi di account e personaggio hanno i loro limiti."""
    from pydantic import ValidationError

    from pachimud.config.balance import LevelsSection

    levels = balance.levels
    assert (levels.max_mortal, levels.low_immortal, levels.implementor, levels.max_immortal) == (50, 51, 59, 60)
    for bad in ({"creator": 50}, {"implementor": 61}, {"saint": 52, "demigod": 51}, {"adept": 51}):
        try:
            LevelsSection.model_validate({**levels.model_dump(), **bad})
        except ValidationError:
            continue
        raise AssertionError(f"accettato {bad}")
    limits = balance.limits
    assert (limits.account_name_min, limits.account_name_max, limits.character_name_min, limits.character_name_max) == (3, 15, 3, 15)


def test_validate_controlla_i_nomi_delle_mappe_di_combattimento(tmp_path: Path) -> None:
    """Un elemento che nomina una resistenza inesistente e tipi di oggetto sbagliati (soffi, ego) sono errori."""
    (tmp_path / "tables").mkdir()
    (tmp_path / "tables" / "balance.yaml").write_text(
        "combat:\n  elements: {fire: FUOCO}\n  breath_object_damage: {fire: {message: burns, stop: [PERGAMENA]}}\ncharacter:\n  no_ego_types: [CHIAVE]\n")
    errors = [i.message for i in validate_content([PACKAGED_DEFINITIONS, tmp_path]).issues if i.level == "error"]
    assert any("'FUOCO'" in m for m in errors) and any("'PERGAMENA'" in m for m in errors) and any("'CHIAVE'" in m for m in errors)


def test_le_regole_di_combattimento_vengono_dai_file() -> None:
    """Soglie di morte, tetto d'apprendimento, esperienza di gruppo e furia si leggono da `balance` e `progression.yaml`."""
    from pydantic import ValidationError

    from pachimud.character.progression import band_value, progression_of
    from pachimud.config.balance import HitPointThresholds
    from pachimud.fight.combat import _level_gap_share, learn_cap, learn_from_mistake, update_pos

    combat = balance.combat
    assert (combat.hit_points.dead, combat.learn_caps, combat.group_exp.max_players) == (-11, [95, 86, 81], 10)
    for bad in ({"incapacitated": -7}, {"dead": -2}, {"dead": 1}):
        try:
            HitPointThresholds.model_validate({**combat.hit_points.model_dump(), **bad})
        except ValidationError:
            continue
        raise AssertionError(f"accettato {bad}")
    ch = NS(hit_points_current=-6, position=Position.STANDING, is_affected=lambda _: False)
    update_pos(ch)
    assert ch.position == Position.MORTALLY_WOUNDED
    ch.hit_points_current = combat.hit_points.dead
    update_pos(ch)
    assert ch.position == Position.DEAD
    tables_ = progression_of(None)
    assert [band_value(tables_.berserk_thac0, level) for level in (10, 11, 26)] == [5, 3, 2]
    assert [band_value(tables_.berserk_damage, level) for level in (10, 11, 26)] == [133, 150, 170]
    assert [_level_gap_share(NS(), 1000, diff) for diff in (0, 9, 10, 20, 30, 40, 44, 45)] == [1000, 1000, 500, 333, 200, 100, 100, 1]
    caps = NS(levels={"a": 1, "b": 1, "c": 1}, is_mob=False, skill_percentages={"x": 81}, message=lambda _: None, t=lambda _: "")
    for _ in range(50):  # con tre classi il tetto e' 81: da 81 non si sale piu', qualunque sia il `cap` della skill
        learn_from_mistake(caps, "x", 99, silent=True)
    assert caps.skill_percentages["x"] == combat.learn_caps[2] == learn_cap(caps)
    assert learn_cap(NS(levels={"a": 1})) == combat.learn_caps[0]


def test_durata_del_fascino_e_dello_studio_vengono_dal_bilanciamento() -> None:
    """`follow_time` e i livelli di studio sono in `balance.skills`; senza carisma vale il ripiego."""
    from pachimud.skill.followers import charm_duration

    assert charm_duration(NS(charisma=11)) == 24 and charm_duration(NS(charisma=0)) == 24 * 18
    assert charm_duration(NS(charisma=12), 6) == 48 and charm_duration(NS(charisma=12), 0) == 24 * 18
    assert balance.skills.study_levels == [40, 45]
    assert [sum(level > step for step in balance.skills.study_levels) for level in (40, 41, 45, 46)] == [0, 1, 1, 2]


def test_i_valori_di_partenza_del_personaggio_vengono_dal_bilanciamento() -> None:
    """Monete, esperienza, massimali di ripiego, perdita di livello e fame/sete iniziali stanno in `balance.character`."""
    rules = balance.character
    assert (rules.start_gold, rules.start_experience, rules.level_loss_divisor) == (150, 1, 16)
    assert (rules.start_hit_points, rules.start_mana, rules.start_move) == (20, 100, 100)
    ch = Character(name="x", account_id=1)
    assert ch.hunger == ch.thirst == rules.max_condition


def test_le_soglie_di_sazieta_corsa_e_preghiera_vengono_dal_bilanciamento() -> None:
    """Sazieta', ubriachezza, fiale, corsa, `junk` e `pray` sono in `balance` e non nei comandi."""
    assert (balance.character.satiated, balance.character.tipsy, balance.character.sloshed) == (20, 10, 15)
    assert balance.character.tipsy < balance.character.sloshed < balance.character.satiated <= balance.character.max_condition
    assert (balance.objects.vial_capacity, balance.movement.run_min_move, balance.movement.run_tired_move) == (20, 20, 25)
    assert (balance.skills.junk_newbie_level, balance.skills.junk_max_exp, balance.skills.prayer_bonus) == (3, 100, 10)


def test_i_bonus_di_consider_il_titolo_e_la_cassetta_vengono_dal_bilanciamento() -> None:
    """Il peso dei mob in `consider`, il titolo piu' lungo accettato e il livello dell'obiettivo `safeboxes` sono in `balance`."""
    from fakes import NS

    from pachimud.command.consider import mob_level_bonus

    mobs = balance.mobs
    assert (mobs.bonus_magic_user, mobs.bonus_warrior, mobs.bonus_per_attack, mobs.bonus_hit_points[0]) == (5, 3, 3, (8, 1))
    assert (balance.limits.title_input_max, balance.bank.box_objective_level) == (200, 21)
    mob = NS(flags=[], level=10, levels={}, attacks=2.0, hit_points_current=170, is_mob=True)
    assert mob_level_bonus(mob) == sum(extra for factor, extra in mobs.bonus_hit_points if 170 > 10 * factor) + mobs.bonus_per_attack


def test_soffio_rarita_e_bacheche_leggono_i_numeri_dal_bilanciamento() -> None:
    """Costo del soffio, soglie di rarita' e livello per cancellare un messaggio di serie non sono scritti nei modelli."""
    from pachimud.fight.breath import breath_list
    from pachimud.mob.mob import Mob
    from pachimud.mob.schema.loader_mob import LoaderMob
    from pachimud.object.schema.loader_object import BoardProto, GenericProto

    base = {"vnum": 7, "keywords": "drago", "short_description": "un drago", "long_description": "x", "detailed_description": "x", "level": 3,
            "thac0": 18, "armor_class": 5, "hp_dice": "2d4+10", "damage_dice": "1d6+2", "breath": ["fire"]}
    assert breath_list(Mob.from_proto(LoaderMob(**base)))[1] == balance.combat.breath_cost
    assert breath_list(Mob.from_proto(LoaderMob(**base, breath_cost=0)))[1] == 0
    assert breath_list(Mob.from_proto(LoaderMob(**base, breath_cost=12)))[1] == 12
    assert (balance.objects.rare_rent, balance.objects.legendary_rent) == (5000, 20000)
    item = {"vnum": 1, "keywords": "x", "short_description": "x", "long_description": "x"}
    assert GenericProto(object_type="TRASH", rent=balance.objects.rare_rent, **item).rarity == "rare"
    assert GenericProto(object_type="TRASH", rent=balance.objects.legendary_rent, **item).rarity == "legendary"
    assert BoardProto(object_type="BOARD", **item).min_remove_level == balance.levels.low_immortal


def test_maestri_nomi_di_cavalcatura_e_parole_del_receptionist_vengono_dai_file() -> None:
    """Il margine dei maestri, la lunghezza del nome di una cavalcatura e la scala dei rari sono in `balance` e `presentation`."""
    from operator import le

    from fakes import stock_skills

    from pachimud.config.presentation import presentation

    assert (balance.skills.teacher_margin, balance.limits.mount_name_max) == (10, 20)
    rare = presentation.reception.rare
    assert [rare.pick(n, le) for n in (1, 5, 6, 12, 13, 17, 18)] == ["rare_few", "rare_few", "rare_some", "rare_some", "rare_many", "rare_many", "rare_wow"]
    skills = stock_skills()
    assert (skills["steal"].param("gold_max"), skills["ration"].param("mana"), skills["disguise"].param("duration")) == (2000, 10, 24)
    assert (skills["first_aid"].param("duration"), skills["first_aid"].param("fail_duration")) == (24, 6)
