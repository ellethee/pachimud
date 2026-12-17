"""Gli oggetti che crea il gioco (`tables/created_objects.yaml`): vnum fuori da quelli delle zone, salvataggi e testi per lingua."""

from collections.abc import Callable, Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from pachimud.common.helpers.local_text import localized, text_for
from pachimud.config import tables
from pachimud.config.paths import PACKAGED_DEFINITIONS
from pachimud.i18n.translator import Translator
from pachimud.object import created
from pachimud.object import object as objects
from pachimud.object.object import Object
from pachimud.object.schema.loader_object import GenericProto


def _no_zone(vnum: int) -> Object:
    """Un mondo senza oggetti: nessun vnum ha un prototipo."""
    raise ValueError(vnum)


def _jade(vnum: int) -> Callable[[int], Object]:
    """Un mondo in cui `vnum` e' una statua di giada."""
    proto = GenericProto(vnum=vnum, keywords="statua", short_description="una statua di giada", long_description=".", object_type="TRASH")
    return lambda _vnum: Object(proto)


def _all() -> list[Object]:
    """Uno per ogni oggetto creato dal gioco."""
    return [
        objects.make_money(30), objects.make_scrap_pile("una spada", 5), objects.make_corpse_object("un orco", "orco", 5),
        objects.make_mushroom(3), objects.make_goodberry(), objects.make_light_ball(10), objects.make_portal(1, "la piazza", 4),
        objects.make_recall_scroll(), objects.make_mail_letter("ciao"),
    ]


@pytest.mark.parametrize("vnum", sorted(created.LEGACY))
def test_a_zone_object_keeps_its_identity_whatever_its_vnum(vnum: int) -> None:
    world = _jade(vnum)
    assert Object.from_json(world(vnum).to_json(), world).short_description == "una statua di giada"


@pytest.mark.parametrize("obj", _all(), ids=lambda o: created.KEYS[o.vnum])
def test_created_objects_survive_save_and_reload_even_if_the_world_uses_every_vnum(obj: Object) -> None:
    back = Object.from_json(obj.to_json(), _jade(999))
    assert back.vnum == obj.vnum < 0 and back.state == obj.state
    assert back.short_description == obj.short_description and back.long_description == obj.long_description


@pytest.mark.parametrize(("data", "short"), [
    ({"vnum": 0, "overrides": {"short_description": "5 monete"}, "state": {"gold": 5}}, "5 monete"),
    ({"vnum": 10, "overrides": {"keywords": "cadavere corpse orco", "short_description": "il cadavere di un orco"}, "state": {}}, "il cadavere di un orco"),
    ({"vnum": 30, "overrides": {"short_description": "i pezzi di una spada"}, "state": {"decay": 3}}, "i pezzi di una spada"),
])
def test_old_saves_recognised_by_what_they_stored(data: dict[str, Any], short: str) -> None:
    back = Object.from_json(data, _jade(data["vnum"]))  # il mondo ha anche lui quel vnum
    assert back.vnum < 0 and back.short_description == short


@pytest.mark.parametrize(("vnum", "key"), [(11, "mushroom"), (12, "berry"), (20, "light_ball"), (32, "recall_scroll"), (33, "letter")])
def test_old_saves_without_texts_are_created_objects_unless_the_world_has_that_vnum(vnum: int, key: str) -> None:
    data = {"vnum": vnum, "overrides": {}, "state": {}}
    assert Object.from_json(data, _no_zone).vnum == created.VNUMS[key]
    assert Object.from_json(data, _jade(vnum)).short_description == "una statua di giada"


@pytest.mark.parametrize(("make", "short", "long"), [
    (lambda: objects.make_money(30), "30 gold coins", "30 gold coins"),
    (lambda: objects.make_money(1), "a gold coin", "a gold coin"),
    (lambda: objects.make_corpse_object("Bjorn", "", 5), "the corpse of Bjorn", "The corpse of Bjorn lies here."),
    (lambda: objects.make_mushroom(), "a magic mushroom", "A delicious magic mushroom is lying here."),
    (lambda: objects.make_scrap_pile(objects.make_mushroom().short_description, 5), "the pieces of a magic mushroom", "The pieces of a magic mushroom are lying on the ground here."),
])
def test_texts_in_the_language_of_the_reader(make: Callable[[], Object], short: str, long: str) -> None:
    obj = make()
    viewer = SimpleNamespace(player=SimpleNamespace(language="en"))
    assert (text_for(viewer, obj.short_description), text_for(viewer, obj.long_description)) == (short, long)


def test_a_message_translates_the_object_it_names() -> None:
    i18n = Translator({"it": {"get": "Prendi {object}."}, "en": {"get": "You get {object}."}}, "it")
    name = objects.make_mushroom().short_description
    assert i18n.t("get", "en", object=name) == "You get a magic mushroom."
    assert i18n.t("get", "it", object=name) == "Prendi un fungo magico."


def test_extra_descriptions_are_translated_too() -> None:
    (_, text), = objects.make_portal(1, "the square", 4).extra_descriptions
    assert localized(text, "en") == "Through the mist of the portal you can make out the square"


@pytest.fixture
def layer(tmp_path: Path) -> Iterator[Path]:
    """Uno strato di contenuti sopra quello di serie, tolto alla fine."""
    before = tables.current_roots()
    (tmp_path / "tables").mkdir()
    yield tmp_path
    tables.apply_tables(before)


def test_a_content_layer_can_change_an_object_and_give_it_a_special_procedure(layer: Path) -> None:
    (layer / "tables" / "created_objects.yaml").write_text(
        'objects:\n  mushroom:\n    proto: {spec: fungo_cantante, weight: 3}\n    short: {it: "un porcino"}\n', encoding="utf-8")
    tables.apply_tables([PACKAGED_DEFINITIONS, layer])
    obj = objects.make_mushroom()
    assert (obj.proto.spec, obj.weight, obj.short_description) == ("fungo_cantante", 3, "un porcino")
    assert localized(obj.short_description, "en") == "a magic mushroom"  # cio' che lo strato non scrive resta
