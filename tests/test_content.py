"""`pachimud validate` (tutti i problemi dei contenuti, con file e riga) e `pachimud new` (modelli di contenuti)."""

import json
from pathlib import Path
from typing import Any

import pytest
import yaml
from typer.testing import CliRunner

from pachimud import app
from pachimud.config.paths import PACKAGED_DEFINITIONS
from pachimud.packs.classic import definitions_path as CLASSIC_DEFINITIONS
from pachimud.content import validate_content
from pachimud.content.scaffold import ScaffoldError, apply_plan, plan_new
from pachimud.content.validate import yaml_line

runner = CliRunner()


def put(root: Path, name: str, text: str) -> Path:
    """Scrive un file di contenuti di prova."""
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _zone(root: Path, zone_id: str, vnum: int, bottom: int, top: int, extra: str = "") -> None:
    put(root, f"zones/{zone_id}/zone.yaml", f"zone_id: {zone_id}\nvnum: {vnum}\nname: {zone_id}\nbuilder: t\nbottom_vnum: {bottom}\ntop_vnum: {top}\n{extra}")


@pytest.fixture(scope="module")
def broken(tmp_path_factory: pytest.TempPathFactory):
    """Contenuti con almeno un problema per ogni codice, sopra quelli di serie: una sola validazione per tutti i test."""
    root, root2 = tmp_path_factory.mktemp("broken"), tmp_path_factory.mktemp("broken2")
    put(root, "races/bad_yaml.yaml", "race_id: [aperta\n")
    put(root, "races/no_id.yaml", "name: senza id\n")
    put(root, "races/ext.yaml", "race_id: ext\nextends: nessuna\n")
    put(root, "races/bad_schema.yaml", "race_id: bs\nname: x\ndescription: y\nstats: 5\n")
    put(root, "races/rr.yaml", "race_id: rr\nname: rr\ndescription: d\nskills: [niente]\nclass_max_level: {fantasma: 5}\n")
    put(root, "races/sub/deep.yaml", "race_id: deep\nname: d\ndescription: d\n")
    put(root, "classes/dup.yaml", "class_id: dup\nindex: 1\nname: Dup\n")
    put(root, "classes/dup2.yaml", "class_id: dup2\nindex: 20\nname: Dup2\nabbreviation: Wa\nabilities: [volare]\nmemorize_refusal: boh\n")  # la sigla del guerriero; capacita e rifiuto sconosciuti
    put(root, "classes/regole.yaml", "class_id: regole\nindex: 21\nname: Regole\nabbreviation: Rg\nposes: bardo\noutdoors_only: [volare]\n"
        "to_hit_bonus: always\nfaith: {keep: neutral, steps: [1], convert: {to: nessuna, beyond: 5}}\n")  # regole di classe in dati sbagliate
    put(root, "skills/bad.yaml", "skill_id: bad\nname: bad\nhandler: 'no.such:func'\nobject_handler: nope\neffects: [{type: zap}]\nlevels: {fantasma: 5}\nmessages: {k: {en: x}}\n")
    put(root, "skills/summ.yaml", "skill_id: summ\nname: summ\neffects:\n- {type: summon, mobs: [9999991], mob_range: [9999992, 9999993]}\n")
    put(root, "skills/ghost.fr.yaml", "messages: {x: y}\n")
    put(root, "tables/polymorph.yaml", "- {name: x, level: 5, vnum: 9999990}\n")
    put(root, "tables/liquids.yaml", "- non un dizionario\n")
    put(root, "locales/fr/messages.yaml", "solo: x\n")
    put(root, "texts/foo.en.txt", "x\n")
    _zone(root, "za", 7001, 700100, 700199)
    put(root, "zones/za/rooms.yaml", """rooms:
  - {vnum: 700100, name: a, description: d, exits: {north: {target_vnum: 700101, key_vnum: 777}}}
  - {vnum: 700150, name: b, description: d}
  - {vnum: 700150, name: c, description: d}
  - {vnum: 700999, name: fuori, description: d}
""")
    put(root, "zones/za/mobs.yaml", """mobs:
  - {vnum: 700110, keywords: m, short_description: m, long_description: m, detailed_description: m, level: 1, thac0: 20, armor_class: 1,
     hp_dice: 1d8+1, damage_dice: 1d4+0, race_id: nessuna, class_id: nessuna, teaches_skill_ids: [niente], breath: [niente],
     shop: {produces: [999999], room: 12345, handler: 'x:y'},
     triggers: [{type: speech, argument: ciao, actions: ['nonesiste $n', 'say $y', {if: {livello: 3, level: abc, race: nessuna, class: nessuna}, then: ['say x'], else: [{if: {chance: 5}, then: ['boh']}]}]}, {type: enter, actions: ['say x']},
       {type: random, actions: ['mptransfer $n 424242', 'mpload mob 424243', 'mpload obj 424244 inv', 'mpat 424245 say x', 'mpkill', 'mpforce $n say x', 'mpforce zzz nonesiste', 'mpgoto 700100', 'mppurge self',
                                {if: {time: 30, has_effect: BOGUS, vnum: abc}, then: ['say x']}]}]}
""")
    put(root, "zones/za/objects.yaml", "objects:\n  - {vnum: 700120, keywords: s, short_description: s, long_description: s, object_type: SCROLL, spells: [niente], scripts: [{type: get, actions: ['say x']}, {type: death, actions: [mpecho]}, {type: get, actions: ['mpgoto 700100', 'mppurge self', 'mpset k v', 'mpecho ${k}', 'mpat 700100 say x', {if: {var: {'a b': 1}}, then: ['mpecho x']}]}]}\n")
    put(root, "zones/za/resets.yaml", """resets:
  mobs:
    - {mob_vnum: 12345, max_existing: 1, room_vnum: 12345, room_limit: 1, inventory: [{obj_vnum: 99999, wear_slot: BOGUS}]}
  objects:
    - {obj_vnum: 99999, room_vnum: 700100, room_limit: 1}
  doors:
    - {room_vnum: 700100, direction: SOUTH}
""")
    put(root, "zones/za/notes.yaml", "x: 1\n")
    _zone(root, "zb", 7002, 700150, 700250)
    _zone(root, "zd", 7003, 700300, 700399, "")
    put(root, "zones/zd/rooms.yaml", "rooms:\n  - {vnum: 700300, name: d, description: d}\n")
    _zone(root2, "zd", 7003, 700300, 700399)
    put(root2, "zones/zd/rooms.yaml", "rooms:\n  - {vnum: 700300, name: d, description: d}\n")
    _zone(root, "ze", 7004, 700400, 700499, "prototypes_only: true\n")
    put(root, "zones/ze/rooms.yaml", "rooms:\n  - {vnum: 700400, name: e, description: d}\n")
    _zone(root, "zf", 7005, 700500, 700599, "extends_zone: 999\n")
    put(root, "zones/zg/zone.yaml", "zone_id: zg\nvnum: 7006\n")
    _zone(root, "zh", 7010, 701000, 701099)
    put(root, "zones/zh/rooms.yaml", "rooms:\n  - {vnum: 701000, name: h, description: d}\n")
    _zone(root, "zi", 7011, 701000, 701099)
    put(root, "zones/zi/rooms.yaml", "rooms:\n  - {vnum: 701000, name: i, description: d}\n")
    return validate_content([PACKAGED_DEFINITIONS, *CLASSIC_DEFINITIONS, root, root2], "en", extensions=["pachimud_modulo_inesistente"], start_room=123456789), root


ERRORS = {
    "yaml-syntax", "schema", "id-missing", "extends-unknown", "table-invalid", "locale-missing", "locale-extra", "zone-extends-missing",
    "race-unknown", "class-unknown", "skill-unknown", "exit-target-missing", "room-missing", "mob-missing", "object-missing",
    "shop-object-missing", "shop-room-missing", "wear-slot-invalid", "handler-missing", "breath-unknown", "effect-unknown",
    "summon-vnum-missing", "trigger-command-unknown", "trigger-variable-unknown", "trigger-condition-unknown", "trigger-condition-invalid", "trigger-type-not-allowed", "trigger-room-missing", "trigger-mob-missing", "trigger-object-missing", "trigger-command-invalid", "start-room-missing", "extension-load", "class-index-duplicate", "memorize-refusal-unknown",
    "class-poses-unknown",
}
WARNINGS = {
    "zone-vnum-collision", "vnum-duplicate", "zone-range-overlap", "room-out-of-range", "zone-no-rooms", "prototypes-only-rooms",
    "file-not-loaded", "translation-missing", "translation-orphan", "text-missing-language", "key-missing", "door-exit-missing",
    "summon-range-missing", "polymorph-form-missing", "class-not-defined", "catalog-missing", "class-no-race", "class-abbreviation-duplicate", "ability-unknown", "trigger-effect-unknown",
    "class-outdoors-unknown", "class-to-hit-bands-missing",
}


def test_every_error_code_is_reported_with_the_error_level(broken) -> None:
    report, _ = broken
    assert ERRORS <= {i.code for i in report.errors}


def test_every_warning_code_is_reported_with_the_warning_level(broken) -> None:
    report, _ = broken
    assert WARNINGS <= {i.code for i in report.warnings}


def test_without_the_packaged_layer_the_required_vnums_are_missing(tmp_path: Path) -> None:
    """Gli oggetti che le skill nominano (`creates`, le pietre di `conjures`) sono contenuto: senza la zona di serie mancano."""
    (tmp_path / "skills").mkdir()
    (tmp_path / "skills" / "find_food.yaml").write_text("skill_id: find_food\nkind: skill\nname: find food\ncreates: 21\n")
    codes = {i.code for i in validate_content([tmp_path]).errors}
    assert "required-vnum-missing" in codes


def test_all_problems_are_reported_not_only_the_first(broken) -> None:
    report, _ = broken
    assert len([i for i in report.errors if i.code == "yaml-syntax"]) == 1 and len(report.errors) > 30


def test_errors_carry_file_and_line(broken) -> None:
    report, root = broken
    exit_error = next(i for i in report.errors if i.code == "exit-target-missing")
    assert exit_error.file == str(root / "zones/za/rooms.yaml") and exit_error.line == 2
    handler = next(i for i in report.errors if i.code == "handler-missing" and i.file == str(root / "skills/bad.yaml"))
    assert handler.line == 3
    assert next(i for i in report.errors if i.code == "yaml-syntax").file == str(root / "races/bad_yaml.yaml")


def test_a_collision_between_zones_names_both_files(broken) -> None:
    report, _ = broken
    assert any("sostituisce quella gia' definita in" in i.message for i in report.warnings if i.code == "zone-vnum-collision")
    assert any("gia' definita nella zona" in i.message for i in report.warnings if i.code == "vnum-duplicate")


def test_a_race_in_a_subfolder_is_not_loaded(broken) -> None:
    report, root = broken
    assert any(i.code == "file-not-loaded" and i.file == str(root / "races/sub/deep.yaml") for i in report.warnings)


def test_the_index_has_what_the_layers_define(broken) -> None:
    report, _ = broken
    assert {"human", "rr"} <= report.index.races and "dup" in report.index.classes and "summ" in report.index.skills
    assert report.index.zones[7001] == "za" and 700100 in report.index.rooms and 700110 in report.index.mobs


def test_yaml_line_follows_keys_and_indexes(tmp_path: Path) -> None:
    path = put(tmp_path, "a.yaml", "rooms:\n  - vnum: 1\n    exits:\n      north:\n        target_vnum: 2\n")
    assert yaml_line(path, ("rooms", 0, "exits", "north", "target_vnum")) == 5
    assert yaml_line(path, ("rooms", 0, "nope")) == 2 and yaml_line(tmp_path / "manca.yaml", ("x",)) is None


def test_the_core_alone_is_valid_and_has_only_the_seed() -> None:
    """Il nucleo senza pacchetti: nessun errore, e di giocabile solo il seme (`warrior` + `human`), nessuna skill e nessun social."""
    report = validate_content([PACKAGED_DEFINITIONS], "en", [])
    assert not report.errors and not report.warnings
    assert report.index.classes == {"warrior"} and not report.index.skills
    assert "human" in report.index.races and not [c for c in report.index.commands if c in ("smile", "bash")]


def test_the_packaged_content_alone_has_no_errors() -> None:
    report = validate_content([PACKAGED_DEFINITIONS, *CLASSIC_DEFINITIONS], "en", [])
    assert not report.errors and not report.warnings


def _cfg(tmp_path: Path, definitions: Path) -> Path:
    """Una configurazione che aggiunge `definitions` al nucleo e al pacchetto classic."""
    return put(tmp_path, "cfg.yaml", f"extensions: [pachimud.packs.classic]\ndefinition_path: {definitions}\ndatabase_url: 'postgresql+asyncpg://u:${{PGPASSWORD_MANCANTE}}@localhost/x'\n")


def test_the_cli_exits_1_on_errors_and_prints_json(broken, tmp_path: Path) -> None:
    _, root = broken
    result = runner.invoke(app, ["validate", "--cfg-path", str(_cfg(tmp_path, root)), "--json"])
    data = json.loads(result.stdout)
    assert result.exit_code == 1 and data["ok"] is False and data["errors"] > 30 and data["issues"][0]["level"] == "error"


def test_the_cli_exits_0_without_errors_and_strict_fails_on_warnings(tmp_path: Path) -> None:
    cfg = _cfg(tmp_path, tmp_path / "vuoto")  # la password mancante nell'URL non conta: il database non serve
    assert runner.invoke(app, ["validate", "--cfg-path", str(cfg)]).exit_code == 0
    assert runner.invoke(app, ["validate", "--cfg-path", str(cfg), "--strict"]).exit_code == 0  # i contenuti di serie non hanno avvisi
    _zone(tmp_path / "vuoto", "z", 9001, 900100, 900199)  # una zona senza stanze: un avviso (zone-no-rooms)
    assert runner.invoke(app, ["validate", "--cfg-path", str(cfg), "--strict"]).exit_code == 1


@pytest.fixture(scope="module")
def created(tmp_path_factory: pytest.TempPathFactory):
    """Una cartella di contenuti con tutto cio' che `new` sa creare, e l'indice dei contenuti di serie."""
    root = tmp_path_factory.mktemp("new")
    index = validate_content([PACKAGED_DEFINITIONS, *CLASSIC_DEFINITIONS], "en", []).index

    def make(kind: str, ident: str, **kw) -> list[Path]:
        return apply_plan(plan_new(kind, ident, root, index, **kw))

    make("zone", "prova", vnum=500, name="Zona di prova")
    make("race", "gnoll", name="Gnoll")
    make("class", "bardo")
    make("skill", "fulmine")
    make("object", "50001", zone="prova", obj_type="WEAPON", name="spada")
    make("mob", "50002", zone="prova", name="goblin")
    make("room", "50003", zone="prova", name="cantina")
    return root, validate_content([PACKAGED_DEFINITIONS, *CLASSIC_DEFINITIONS, root], "en", [])


def test_what_new_creates_validates_without_problems(created) -> None:
    _, report = created
    placeholders = {"mob-never-loaded", "object-never-loaded", "room-unreachable", "style-room-description"}  # mob, oggetto e stanza nuovi: nessun reset, nessuna uscita, descrizione da scrivere
    assert not report.errors and {i.code for i in report.warnings} == {"class-no-race"} | placeholders  # nessuna razza ammette ancora il bardo
    assert {"gnoll"} <= report.index.races and "bardo" in report.index.classes and "fulmine" in report.index.skills
    assert {50001} == {v for v in report.index.objects if v >= 50000} and {50002} == {v for v in report.index.mobs if v >= 50000}
    assert {50000, 50003} <= set(report.index.rooms) and report.index.zones[500] == "prova"


def test_new_appends_entries_keeping_the_existing_ones(created) -> None:
    root, _ = created
    data = yaml.safe_load((root / "zones/prova/rooms.yaml").read_text(encoding="utf-8"))
    assert [r["vnum"] for r in data["rooms"]] == [50000, 50003] and data["rooms"][1]["name"] == "Cantina"
    assert "# Le stanze della zona" in (root / "zones/prova/rooms.yaml").read_text(encoding="utf-8")  # i commenti restano


def test_new_race_and_class_write_the_names_shown_to_players_in_every_language(created) -> None:
    root, report = created
    for lang in ("it", "en"):
        assert yaml.safe_load((root / f"locales/{lang}/race_gnoll.yaml").read_text(encoding="utf-8"))["race"]["gnoll"]["name"] == "Gnoll"
        assert yaml.safe_load((root / f"locales/{lang}/class_bardo.yaml").read_text(encoding="utf-8"))["class"]["bardo"]["name"] == "Bardo"
    assert not [i for i in report.issues if i.code == "catalog-missing"]
    abbreviation = yaml.safe_load((root / "classes/bardo.yaml").read_text(encoding="utf-8"))["abbreviation"]
    assert abbreviation.lower() not in {"ba", "wa", "mu", "cl", "th"} and len(abbreviation) == 2  # non quella di un'altra classe


def test_new_class_and_race_say_what_is_left_to_do(created) -> None:
    root, report = created
    plan = plan_new("class", "ladro2", root, report.index)
    assert any("class_max_level" in note for note in plan.notes)


def test_new_class_extends_warrior_instead_of_copying_it(created) -> None:
    root, report = created
    text = (root / "classes/bardo.yaml").read_text(encoding="utf-8")
    data = yaml.safe_load(text)
    assert data["extends"] == "warrior" and set(data) == {"class_id", "extends", "index", "name", "abbreviation", "description"}
    assert len(text.splitlines()) < 25 and "bardo" in report.index.classes


def test_new_skill_has_italian_and_english_texts_and_the_class_levels(created) -> None:
    root, _ = created
    skill = yaml.safe_load((root / "skills/fulmine.yaml").read_text(encoding="utf-8"))
    assert skill["levels"] == {"mage": 10} and all({"it", "en"} == set(v) for v in skill["messages"].values())


def test_new_refuses_ids_and_vnums_already_used_in_any_layer(created) -> None:
    root, report = created
    index = report.index
    cases: list[tuple[str, str, dict[str, Any]]] = [
        ("race", "human", {}),  # nel pacchetto
        ("class", "bardo", {}),  # nella cartella nuova
        ("skill", "magic_missile", {}),
        ("zone", "altra", {"vnum": 500}),
        ("mob", "50002", {"zone": "prova"}),
        ("object", "13", {"zone": "prova"}),  # un oggetto del pacchetto (zona survival)
        ("room", "50000", {"zone": "prova"}),
    ]
    for kind, ident, kw in cases:
        with pytest.raises(ScaffoldError, match="esiste gia"):
            plan_new(kind, ident, root, index, **kw)


def test_new_refuses_bad_arguments(created) -> None:
    root, report = created
    index = report.index
    cases: list[tuple[str, str, dict[str, Any], str]] = [
        ("nave", "x", {}, "sconosciuto"),
        ("race", "Maiuscola", {}, "non valido"),
        ("zone", "nuova", {}, "--vnum"),
        ("zone", "nuova", {"vnum": 900, "bottom": 50050}, "sovrappongono"),
        ("mob", "abc", {"zone": "prova"}, "non e' un vnum"),
        ("mob", "60000", {}, "--zone"),
        ("mob", "60000", {"zone": "manca"}, "non e' in"),
        ("room", "60000", {"zone": "prova"}, "fuori dai vnum"),
    ]
    for kind, ident, kw, match in cases:
        with pytest.raises(ScaffoldError, match=match):
            plan_new(kind, ident, root, index, **kw)


def test_new_force_remakes_the_file_of_the_same_id_but_not_without_it(created, tmp_path: Path) -> None:
    root, report = created
    index = report.index
    plan = plan_new("class", "bardo", root, index, force=True)
    with pytest.raises(ScaffoldError, match="--force"):
        apply_plan(plan)  # il file esiste: senza force non si sostituisce
    with pytest.raises(ScaffoldError, match="esiste gia"):
        plan_new("race", "gnoll", tmp_path / "altra", index, force=True)  # l'id e' in un'altra cartella: nemmeno con force


def test_new_shop_prints_a_block_and_writes_nothing(created) -> None:
    root, report = created
    index = report.index
    plan = plan_new("shop", "50002", root, index)
    assert not plan.paths and "shop:" in plan.stdout and "produces" in plan.stdout
    assert "non esiste ancora" in plan_new("shop", "60001", root, index).stdout


def test_the_cli_new_dry_run_writes_nothing_and_a_duplicate_exits_1(tmp_path: Path) -> None:
    cfg = _cfg(tmp_path, tmp_path / "defs")
    ok = runner.invoke(app, ["new", "race", "orco", "--cfg-path", str(cfg), "--into", str(tmp_path / "defs"), "--dry-run"])
    assert ok.exit_code == 0 and "race_id: orco" in ok.stdout and not (tmp_path / "defs").exists()
    dup = runner.invoke(app, ["new", "race", "human", "--cfg-path", str(cfg), "--into", str(tmp_path / "defs")])
    assert dup.exit_code == 1 and "esiste gia" in dup.output


def test_the_cli_new_world_from_an_empty_folder_gives_a_config_and_a_valid_start(tmp_path: Path) -> None:
    cfg = tmp_path / "pachimud.yaml"
    done = runner.invoke(app, ["new", "world", "--cfg-path", str(cfg)])
    assert done.exit_code == 0, done.output
    raw = yaml.safe_load(cfg.read_text(encoding="utf-8"))
    assert raw["start_room"] == 3001 and raw["definition_path"] == "definitions"
    assert raw["extensions"] == ["pachimud.packs.base"]
    report = validate_content([PACKAGED_DEFINITIONS, *CLASSIC_DEFINITIONS, tmp_path / "definitions"], "it", [], start_room=3001, inert=True)
    assert not report.issues, [i.format() for i in report.issues]
    assert {3001, 3002, 3003} <= set(report.index.rooms)
    again = runner.invoke(app, ["new", "world", "--cfg-path", str(cfg)])
    assert again.exit_code == 1 and "esiste gia" in again.output


def test_the_cli_new_world_uses_the_start_room_of_an_existing_config_and_leaves_it_alone(tmp_path: Path) -> None:
    cfg = put(tmp_path, "pachimud.yaml", "definition_path: ./mondo\nstart_room: 7798\n")
    done = runner.invoke(app, ["new", "world", "borgo", "--cfg-path", str(cfg), "--force"])
    assert done.exit_code == 0, done.output
    assert cfg.read_text(encoding="utf-8") == "definition_path: ./mondo\nstart_room: 7798\n"
    index = validate_content([PACKAGED_DEFINITIONS, *CLASSIC_DEFINITIONS, tmp_path / "mondo"], "en", []).index
    assert {7798, 7799, 7800} <= set(index.rooms) and index.zones[77] == "borgo"


def test_mp_command_errors_have_line_and_exact_messages(broken) -> None:
    report, root = broken
    mine = [i for i in report.errors if i.code.startswith("trigger-") and "mob 700110, trigger 2" in i.message]
    got = {(i.code, i.message.split(": ", 1)[1]) for i in mine}
    assert ("trigger-room-missing", "mptransfer: la stanza 424242 non esiste") in got
    assert ("trigger-mob-missing", "mpload: il mob 424243 non esiste") in got
    assert ("trigger-object-missing", "mpload: l'oggetto 424244 non esiste") in got
    assert ("trigger-room-missing", "mpat: la stanza 424245 non esiste") in got
    assert any(c == "trigger-command-invalid" and "mpkill" in m for c, m in got) and any(c == "trigger-command-invalid" and "mpforce" in m for c, m in got)
    assert any(c == "trigger-command-unknown" and "nonesiste" in m for c, m in got)
    assert not any("mpgoto" in m or "mppurge" in m for _, m in got)  # 700110 esiste ed e' valido
    assert all(i.file == str(root / "zones/za/mobs.yaml") and i.line for i in mine)
    assert any(i.code == "trigger-condition-invalid" and "time: 30" in i.message for i in report.errors)
    assert any(i.code == "trigger-condition-invalid" and "vnum: abc" in i.message for i in report.errors)


def test_object_triggers_accept_mpset_and_reject_mob_only_commands(broken) -> None:
    report, _root = broken
    got = [i.message for i in report.errors if i.code.startswith("trigger-") and "object 700120, trigger 2" in i.message]
    assert any("'mpgoto'" in m for m in got) and any("mppurge self" in m for m in got) and any("mpat" in m and "mpecho" in m for m in got)
    assert any("'var: a b'" in m for m in got)
    assert not any("'mpset'" in m or "la variabile" in m or "'mpecho'" in m for m in got)


def test_configurazione_con_problemi_errori_leggibili_e_refusi_segnalati(tmp_path: Path) -> None:
    """File mancante, YAML rotto e valori sbagliati sono `ConfigError` (una riga per il CLI); `validate` avvisa dei refusi."""
    from pachimud.config import ConfigError, load_pachimud_config

    with pytest.raises(ConfigError, match="non trovata"):
        load_pachimud_config(tmp_path / "manca.yaml")
    rotto = tmp_path / "rotto.yaml"
    rotto.write_text("database_url: [\n", encoding="utf-8")
    with pytest.raises(ConfigError, match=r"rotto\.yaml:\d+:\d+: YAML non valido"):
        load_pachimud_config(rotto)
    sbagliato = tmp_path / "valori.yaml"
    sbagliato.write_text("port: pippo\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="port: "):
        load_pachimud_config(sbagliato)
    refuso = tmp_path / "refuso.yaml"
    refuso.write_text("databse_url: sqlite:///x.db\n", encoding="utf-8")
    result = runner.invoke(app, ["validate", "--cfg-path", str(refuso)])
    assert result.exit_code == 0 and "unknown-key" in result.output and "forse volevi 'database_url'" in result.output
