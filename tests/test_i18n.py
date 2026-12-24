"""Cataloghi di traduzione: stesse chiavi in ogni lingua, nessuna chiave usata nel codice senza catalogo."""

import re
from pathlib import Path

import pytest

from pachimud.i18n import Translator
from pachimud.config.paths import PACKAGED_DEFINITIONS
from pachimud.packs.classic import definitions_path as CLASSIC_DEFINITIONS

ROOT = Path(__file__).parent.parent
LOCALES = PACKAGED_DEFINITIONS / "locales"


def test_all_languages_have_same_keys() -> None:
    tr = Translator.load(LOCALES, "en")
    assert tr.languages == ["en", "it"]
    assert set(tr.catalogs["en"]) == set(tr.catalogs["it"])


def test_keys_used_in_code_exist() -> None:
    keys = set(Translator.load(LOCALES, "en").catalogs["en"])
    used = set()
    for path in (p for p in (ROOT / "src" / "pachimud").rglob("*.py") if "extras" not in p.parts):  # le estensioni hanno i loro cataloghi
        used |= set(re.findall(r'\bt\(\s*"([a-z_]+\.[a-z_.]+)"', path.read_text(encoding="utf-8")))
        used |= set(re.findall(r'"(tick\.[a-z_]+|login\.[a-z_]+|character\.[a-z_]+)"', path.read_text(encoding="utf-8")))
        # chiavi passate a qrm/echo/message e non solo a t()
        used |= set(re.findall(r'"((?:commands|errors|common|groups)\.[a-z_.]+[a-z_])"', path.read_text(encoding="utf-8")))
    assert used and used <= keys, used - keys


def test_fallback_and_format() -> None:
    tr = Translator({"en": {"a": "hi {x}", "only_en": "e"}, "it": {"a": "ciao {x}"}}, "en")
    assert tr.t("a", "it", x="Bo") == "ciao Bo"
    assert tr.t("only_en", "it") == "e"
    assert tr.t("a", "fr", x="Bo") == "hi Bo"
    assert tr.t("missing") == "missing"
    assert tr.t("a") == "hi {x}"  # segnaposto mancante: testo non formattato, senza eccezione


def test_every_command_has_translated_help() -> None:
    from pachimud.command import discover_commands
    from pachimud.command.registry import COMMANDS, GROUPS

    discover_commands()
    tr = Translator.load(LOCALES, "en")
    for lang in tr.languages:
        for cmd in COMMANDS.values():
            for part in ("description", "usage"):
                key = f"commands.{cmd.group}.{cmd.name}.help.{part}"
                assert key in tr.catalogs[lang], (lang, key)
        for group in GROUPS:
            assert f"groups.{group}" in tr.catalogs[lang], (lang, group)


def test_folder_is_key_prefix_and_duplicates_fail(tmp_path: Path) -> None:
    (tmp_path / "en" / "commands").mkdir(parents=True)
    (tmp_path / "en" / "root.yaml").write_text("hello: Hi\n")
    (tmp_path / "en" / "commands" / "explore.yaml").write_text("look:\n  usage: look\n")
    (tmp_path / "en" / "commands" / "generic.yaml").write_text("help:\n  usage: help\n")
    tr = Translator.load(tmp_path, "en")
    assert tr.t("hello") == "Hi" and tr.t("commands.look.usage") == "look" and tr.t("commands.help.usage") == "help"
    (tmp_path / "en" / "commands" / "movement.yaml").write_text("look:\n  usage: other\n")
    try:
        Translator.load(tmp_path, "en")
    except ValueError as exc:
        assert "commands.look.usage" in str(exc)
    else:
        raise AssertionError("chiave ripetuta non rilevata")


def test_duplicate_key_in_the_same_file_fails(tmp_path: Path) -> None:
    """Una chiave ripetuta nello stesso mapping e' un errore: con `safe_load` l'ultima vinceva in silenzio (come `run.tired`)."""
    import pytest
    import yaml

    (tmp_path / "en").mkdir()
    (tmp_path / "en" / "root.yaml").write_text("run:\n  tired: Too tired\n  stop: Stop\n  tired: Exhausted\n")
    with pytest.raises(yaml.constructor.ConstructorError, match="tired"):
        Translator.load(tmp_path, "en")


def test_un_segnaposto_chiamato_text_non_confligge_con_fill() -> None:
    """Il login passa `text=...`: `Translator.fill` non deve avere un parametro con quel nome."""
    assert Translator.fill("ciao {text}", "k", "it", text="mondo") == "ciao mondo"


def test_keys_in_code_riconosce_i_prefissi_delle_f_string(tmp_path) -> None:
    """`f"a.b.obj_evil{x}"` non cita una chiave intera ma un prefisso: le chiavi che iniziano cosi' sono usate."""
    from pachimud.i18n.helpers.catalog_tools import keys_in_code

    (tmp_path / "m.py").write_text('def f(x):\n    return t(f"room.mark.obj_evil{x}") + t("room.mark.afk")\n')
    keys, prefixes = keys_in_code(tmp_path, {"room"})
    assert "room.mark.afk" in keys and "room.mark.obj_evil" in prefixes


def test_ogni_comando_ha_l_help_in_tutte_le_lingue() -> None:
    """Niente ripiego sul docstring: ogni comando registrato (social compresi) ha usage e description in ogni lingua."""
    from pachimud.command import discover_commands
    from pachimud.command.registry import COMMANDS
    from pachimud.config.paths import PACKAGED_DEFINITIONS
    from pachimud.i18n.translator import Translator
    from pachimud.social.actions import register_socials
    from pachimud.social.loader import load_socials

    tr = Translator.load([PACKAGED_DEFINITIONS / "locales"], "en")
    discover_commands()
    register_socials(load_socials([PACKAGED_DEFINITIONS, *CLASSIC_DEFINITIONS]))
    missing = [
        f"{lang}:{c.group}.{c.name}.{part}"
        for c in set(COMMANDS.values()) for lang in tr.languages for part in ("usage", "description")
        if f"commands.{c.group}.{c.name}.help.{part}" not in tr.catalogs[lang] and f"commands.{c.group}.help.{part}" not in tr.catalogs[lang]
    ]
    assert not missing, missing[:10]


@pytest.mark.parametrize(
    "template, value, expected",
    [
        ("Niente in {x}.", "il cadavere", "Niente nel cadavere."),
        ("Le mani di {x}.", "l'orco", "Le mani dell'orco."),
        ("Punto da {x}.", "{R}lo spuntone{x}", "Punto dallo {R}spuntone{x}."),
        ("Su {x}.", "gli scogli", "Sugli scogli."),
        ("A {x} piace.", "la viverna", "Alla viverna piace."),
        ("Entri in {x}.", "un portale", "Entri in un portale."),
        ("Il gruppo di {x}.", "Gunnar", "Il gruppo di Gunnar."),
    ],
)
def test_preposizioni_articolate(template: str, value: str, expected: str) -> None:
    """In italiano preposizione + articolo del nome si fondono; in inglese il testo non si tocca."""
    assert Translator.fill(template, "k", "it", x=value) == expected
    assert Translator.fill(template, "k", "en", x=value) == template.replace("{x}", value)


def test_words_unisce_le_lingue_e_pick_sceglie_per_parola_o_per_inizio() -> None:
    """`words.<area>.<id>`: le parole di tutte le lingue valgono per tutti; `pick` vuole la parola intera, o l'inizio se unico."""
    tr = Translator({"it": {"words.a.list": "lista", "words.a.call": "chiamo", "words.a.cast": "lancio"},
                     "en": {"words.a.list": "list", "words.a.call": "call", "words.a.cast": "cast"}}, "it")
    assert tr.words("words.a.list") == {"lista", "list"} and tr.words("words.a.nessuna") == frozenset()
    ids = ("list", "call", "cast")
    assert tr.pick("a", ids, "LIST") == "list" and tr.pick("a", ids, "chiamo") == "call"
    assert tr.pick("a", ids, "li") is None and tr.pick("a", ids, "li", prefix=True) == "list"  # senza `prefix` serve la parola intera
    assert tr.pick("a", ids, "c", prefix=True) is None  # `call` e `cast`: ambiguo
    assert tr.pick("a", ids, "", prefix=True) is None
