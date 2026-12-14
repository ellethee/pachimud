"""Salva e ricarica di un `Character` con inventario, equipaggiamento e cassetta di sicurezza su un database vero (SQLite, o PostgreSQL con PACHIMUD_TEST_DATABASE_URL)."""

from pachimud.account.models import Account
from pachimud.character.character import Character
from pachimud.character.enums import Sex
from pachimud.character.models import PlayerCharacter
from pachimud.object.enums import ObjectWearPosition

from .harness import Game


def _ids(objects) -> list[tuple[int, dict]]:
    """Vnum e stato di ogni oggetto, contenuto compreso: quello che deve sopravvivere al giro sul DB."""
    return [(o.vnum, o.to_json()) for o in objects]


async def test_character_roundtrip_with_inventory_equipment_and_safe_box(game: Game) -> None:
    srv = game.server
    account = await Account.create("bob", "secret1")
    character = Character.create("Bobby", account, srv.race_manager.races["human"], [srv.class_manager.classes["warrior"]], Sex.MALE, None)  # type: ignore[arg-type]
    new = lambda vnum: srv.object_manager.get_new_instance(vnum)  # noqa: E731
    bag, coin, helm = new(770002), new(770000), new(770001)
    bag.contents.append(coin)  # una sacca con dentro una moneta
    character.inventory.append(bag)
    character.equipped[ObjectWearPosition.HEAD] = helm
    character.safe_box = [new(770000), new(770001)]
    character.gold, character.current_room_vnum = 321, 770001
    assert await character.save_to_db()

    loaded = await Character.load_from_db_and_create(PlayerCharacter.name == "Bobby")
    assert loaded is not None and loaded is not character
    assert (loaded.gold, loaded.current_room_vnum, loaded.account_id) == (321, 770001, account.id)
    assert _ids(loaded.inventory) == _ids(character.inventory)
    assert [(o.vnum, [c.vnum for c in o.contents]) for o in loaded.inventory] == [(770002, [770000])]
    assert {pos: o.vnum for pos, o in loaded.equipped.items()} == {ObjectWearPosition.HEAD: 770001}
    assert loaded.safe_box is not None and [o.vnum for o in loaded.safe_box] == [770000, 770001]

    # senza cassetta resta senza (None, non una lista vuota)
    character.safe_box = None
    await character.save_to_db()
    again = await Character.load_from_db_and_create(PlayerCharacter.name == "Bobby")
    assert again is not None and again.safe_box is None


async def test_account_name_ignores_case(game: Game) -> None:
    """Come i nomi dei personaggi (senza distinguere le maiuscole): `luca` entra nell'account `Luca` invece di sentirsi proporre un account nuovo
    (che sarebbe un doppione); se nel DB ci sono gia' due varianti vince quella scritta uguale."""
    luca = await Account.create("Luca", "secret1")
    found = await Account.get_by_username("luca")
    assert found is not None and found.id == luca.id
    upper = await Account.create("LUCA", "secret2")  # un doppione di prima della correzione
    assert (await Account.get_by_username("LUCA")).id == upper.id  # type: ignore[union-attr]
    assert (await Account.get_by_username("Luca")).id == luca.id  # type: ignore[union-attr]


async def test_money_and_experience_beyond_32_bits_save_at_the_maximum(game: Game) -> None:
    """Le colonne sono INTEGER: con PostgreSQL un valore oltre 2.147.483.647 faceva fallire ogni salvataggio del personaggio. Il tetto
    lo riporta al massimo, che si salva e si rilegge (anche su SQLite, che di suo terrebbe 64 bit)."""
    from pachimud.character.character import MAX_COUNTER

    srv = game.server
    account = await Account.create("rich", "secret1")
    character = Character.create("Creso", account, srv.race_manager.races["human"], [srv.class_manager.classes["warrior"]], Sex.MALE, None)  # type: ignore[arg-type]
    character.gold = character.bank_gold = character.experience = character.quest_points = MAX_COUNTER
    character.gold += 1_000_000
    character.experience *= 2
    assert await character.save_to_db()
    loaded = await Character.load_from_db_and_create(PlayerCharacter.name == "Creso")
    assert loaded is not None and (loaded.gold, loaded.bank_gold, loaded.experience, loaded.quest_points) == (MAX_COUNTER,) * 4
