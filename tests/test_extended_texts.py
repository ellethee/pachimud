"""Testi e comandi allineati al client grafico (lancio, effetti, pager, alias)."""

from fakes import NS
from typing import Any

from pachimud.character.character import Character
from pachimud.character.regen import tick_character
from pachimud.config.loader import load_yaml
from pachimud.config.paths import PACKAGED_DEFINITIONS
from pachimud.packs.classic import definitions_path as CLASSIC_DEFINITIONS
from pachimud.i18n import Translator
from pachimud.skill.schema.loader_skill import LoaderSkill

TR = Translator.load(PACKAGED_DEFINITIONS / "locales", "it")


def _skill(name: str) -> LoaderSkill:
    """La skill di serie `name`."""
    return LoaderSkill.model_validate(load_yaml(CLASSIC_DEFINITIONS / "skills" / f"{name}.yaml", dict))


def test_lancio_senza_punto_finale() -> None:
    """Le regex del client sono ancorate: `X pronuncia le parole, 'benedizione'` non ha il punto."""
    assert TR.t("skills.say_spell", "it", player="Bo", words="benedizione") == "Bo pronuncia le parole, 'benedizione'"


def test_testi_degli_effetti() -> None:
    """Nuovo, scaduto e dispellato (apostrofi al posto degli accenti, desinenze di genere)."""
    assert _skill("bless").message("target", "it") == "Gli Dei sono ora con te."
    assert _skill("bless").message("room", "it") == "Gli Dei sono ora con {target}."
    assert _skill("sanctuary").message("wear_off", "it") == "L'aura bianca intorno al tuo corpo si dissolve."
    assert _skill("shield").message("target", "it") == "Vieni circondat{sexend} da uno scudo di forza."
    assert _skill("silence").message("dispelled", "it") == "Puoi nuovamente parlare adesso."
    assert _skill("sanctuary").message("dispelled.room", "it") == "L'aura bianca attorno a {target} svanisce."


def test_pre_avviso_di_scadenza() -> None:
    """Con un tick rimasto l'affetto manda il testo `expiring` (una volta sola), poi `wear_off`."""
    c = Character(hit_points_current=50, hit_points_max=100, mana_current=10, mana_max=100, affects={"SANCTUARY": 3})
    manager: Any = NS(affect_skill=lambda n: _skill("sanctuary") if n == "SANCTUARY" else None)
    c.srv = NS(skill_manager=manager)
    assert "skill:sanctuary.expiring" not in tick_character(c)  # restano 2 tick
    assert "skill:sanctuary.expiring" in tick_character(c)  # ne resta 1
    assert "skill:sanctuary.wear_off" in tick_character(c)


# --- pager, livelli e comandi ---------------------------------------------------------------------------------------


def test_pager_a_pagine_con_invio_e_c() -> None:
    """Dopo 22 righe chiede INVIO o C per continuare; qualunque altro testo (o la disconnessione) esce."""
    import asyncio

    from pachimud.command.pager import paginate
    from pachimud.config.balance import balance

    page = balance.limits.page_lines

    def run(replies: list[str | None]) -> list[str]:
        out: list[str] = []

        async def ask(*prompt: str) -> str | None:
            assert prompt[-1] == "PROMPT"
            return replies.pop(0)

        ch: Any = NS(player=NS(ask=ask), tell=lambda *lines: out.extend(lines), t=lambda key: "PROMPT")
        asyncio.run(paginate(ch, [str(i) for i in range(page * 2 + 1)]))
        return out

    assert len(run(["", "c"])) == page * 2 + 1  # tutte le pagine
    assert len(run(["x"])) == page  # esce alla prima domanda
    assert len(run([None])) == page  # disconnesso


def test_menu_dei_comandi_a_colonne() -> None:
    """Il menu ha le 13 categorie su due colonne e `comandi 0` va in tre colonne da 26."""
    from pachimud.command.catalog import columns

    menu = TR.t("commands.misc.commands.menu", "it").split("\n")
    assert menu[0] == "Di quale categoria di comandi vorresti consultare l'elenco?"
    assert menu[5] == " 2) COMANDI DI COMUNICAZIONE                 9) COMANDI D'USO DELLE ABILITA'"
    assert menu[-3] == " 7) COMANDI DEI MODULI SPECIALI              0) TUTTI"
    assert columns(["a", "b", "c", "d"]) == [f"{'a':<26}{'b':<26}{'c':<26}", f"{'d':<26}"]


def test_frasi_di_combattimento_del_client() -> None:
    """Disarma e accecare come i trigger del client (`X con un abile mossa disarma Y.`, `X ti disarma: Z vola dalla tua presa.`)."""
    disarm = _skill("disarm")
    assert disarm.message("room.done", "it") == "{player} con un abile mossa disarma {target}."
    assert disarm.message("target.done", "it") == "{player} ti disarma: {object} vola dalla tua presa."
    assert _skill("blindness").message("room", "it") == "{target} inizia a brancolare, sembra ciec{target_sexend}!"
