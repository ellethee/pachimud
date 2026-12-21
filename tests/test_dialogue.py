"""Dialogo degli NPC con l'LLM (`npc/dialogue.py`) con un Ollama finto."""

import asyncio
from fakes import NS, words_i18n

import pytest

from pachimud.command.socials import npc_answer
from pachimud.config.schema.pachimud import LlmConfig
from pachimud.npc.dialogue import Busy, Dialogue, clean
from pachimud.config.balance import balance


class FakeOllama:
    """Registra le richieste e risponde con `answer`, o con un errore."""

    def __init__(self, answer: str = "Alla larga dal vicolo.", error: Exception | None = None, delay: float = 0) -> None:
        self.calls: list[dict] = []
        self.answer, self.error, self.delay = answer, error, delay

    def __call__(self, url: str, payload: dict, timeout: float) -> dict:
        import time

        time.sleep(self.delay)
        self.calls.append({"url": url, **payload})
        if self.error:
            raise self.error
        return {"message": {"role": "assistant", "content": self.answer}}


MOB = NS(name="una guardia", persona="Sei una guardia di poche parole.")


def _dialogue(fake: FakeOllama, **cfg) -> Dialogue:
    return Dialogue(LlmConfig(enabled=True, **cfg), words_i18n, post=fake)


def test_can_reply_needs_enabled_and_persona() -> None:
    assert _dialogue(FakeOllama()).can_reply(MOB)
    assert not _dialogue(FakeOllama()).can_reply(NS(name="x", persona=""))
    assert not Dialogue(LlmConfig(), words_i18n, post=FakeOllama()).can_reply(MOB)  # spento di default


async def test_reply_builds_prompt_and_remembers_the_conversation() -> None:
    fake = FakeOllama()
    d = _dialogue(fake)
    assert await d.reply(MOB, "Bo", "Ciao", "it") == "Alla larga dal vicolo."
    first = fake.calls[0]
    assert first["url"].endswith("/api/chat") and first["stream"] is False and first["model"] == "llama3.2"
    system = first["messages"][0]
    assert system["role"] == "system" and "una guardia" in system["content"] and "Italian" in system["content"]
    assert "Sei una guardia di poche parole." in system["content"]
    assert first["messages"][-1] == {"role": "user", "content": "Ciao"} and "called Bo" in system["content"]
    await d.reply(MOB, "Bo", "E il mercato?", "it")
    roles = [m["role"] for m in fake.calls[1]["messages"]]
    assert roles == ["system", "user", "assistant", "user"]  # ricorda lo scambio precedente
    await d.reply(MOB, "Cy", "Salve", "en")
    assert [m["role"] for m in fake.calls[2]["messages"]] == ["system", "user"]  # un altro giocatore parte da zero


async def test_history_is_limited() -> None:
    fake = FakeOllama()
    d = _dialogue(fake, history=1)
    for i in range(4):
        await d.reply(MOB, "Bo", f"m{i}", "it")
    assert len(fake.calls[-1]["messages"]) == 1 + 2 + 1  # sistema + un solo scambio + domanda


async def test_conversations_remembered_are_capped(monkeypatch: pytest.MonkeyPatch) -> None:
    """Le conversazioni sono per coppia giocatore-mob e ogni reset ricrea i mob: senza un tetto la memoria crescerebbe per sempre.
    Oltre il tetto si dimentica quella iniziata per prima."""
    monkeypatch.setattr(balance.limits, "npc_conversations_max", 3)
    d = _dialogue(FakeOllama())
    mobs = [NS(name=f"guardia {i}", persona="Una guardia.") for i in range(5)]
    for mob in mobs:
        await d.reply(mob, "Bo", "Ciao", "it")
    assert len(d._history) == 3 and ("Bo", id(mobs[0])) not in d._history and ("Bo", id(mobs[4])) in d._history


@pytest.mark.parametrize("error", [OSError("rete"), TimeoutError(), ValueError("json")])
async def test_errors_and_bad_answers_give_none_and_free_the_player(error) -> None:
    d = _dialogue(FakeOllama(error=error))
    assert await d.reply(MOB, "Bo", "Ciao", "it") is None
    assert await d.reply(MOB, "Bo", "Ancora", "it") is None  # non resta "occupato"
    d = Dialogue(LlmConfig(enabled=True), words_i18n, post=lambda *_: {"niente": 1})
    assert await d.reply(MOB, "Bo", "Ciao", "it") is None


async def test_second_request_from_same_player_is_busy_but_other_players_are_not() -> None:
    d = _dialogue(FakeOllama(delay=0.2))
    first = asyncio.create_task(d.reply(MOB, "Bo", "uno", "it"))
    await asyncio.sleep(0.05)
    with pytest.raises(Busy):
        await d.reply(MOB, "Bo", "due", "it")
    assert await d.reply(MOB, "Cy", "tre", "it") is not None
    assert await first is not None


def test_clean_strips_color_codes_control_chars_and_long_text() -> None:
    assert clean('"Ciao {R}straniero{x}!"\n\nVai.\x07', 100) == 'Ciao straniero!" Vai.'
    assert "{" not in clean("a {R} b", 50) and "\n" not in clean("a\n\nb", 50)
    long = clean("parola " * 100, 40)
    assert len(long) <= 43 and long.endswith("...")


async def test_npc_answer_delivers_a_tell_and_handles_failures() -> None:
    sent: list[str] = []
    room = NS(is_void=False)
    player = NS(language="it", server=NS(cfg=NS(default_language="en"), dialogue=_dialogue(FakeOllama("Passa pure."))), send_gmcp=lambda *a, **k: None)
    speaker = NS(
        name="Bo", player=player, room=room, tell=sent.append, message=sent.append, t=lambda key, **kw: f"{key}:{kw}"
    )
    mob = NS(name="una guardia", persona="x", room=room)
    await npc_answer(speaker, mob, "Posso passare?")
    assert sent == ["commands.socials.tell.target.message:{'sender': 'una guardia', 'message': 'Passa pure.'}"]
    sent.clear()
    mob.room = NS(is_void=False)  # si sono separati: nessuna risposta
    await npc_answer(speaker, mob, "Ciao")
    assert sent == []
    mob.room = room
    player.server.dialogue = _dialogue(FakeOllama(error=OSError("giu'")))
    await npc_answer(speaker, mob, "Ciao")
    assert sent == ["commands.socials.tell.errors.npc_silent:{'target': 'una guardia'}"]


async def test_openai_compatible_api_for_llama_server() -> None:
    seen: list[tuple[str, dict]] = []

    def post(url: str, payload: dict, timeout: float) -> dict:
        seen.append((url, payload))
        return {"choices": [{"message": {"role": "assistant", "content": "Bo: Passa pure."}}]}

    d = Dialogue(LlmConfig(enabled=True, api="openai", url="http://127.0.0.1:8012/", model="x"), words_i18n, post=post)
    assert await d.reply(MOB, "Bo", "Ciao", "it") == "Passa pure."  # niente "Bo:" davanti
    url, payload = seen[0]
    assert url == "http://127.0.0.1:8012/v1/chat/completions" and payload["max_tokens"] == 120 and "options" not in payload


def test_clean_keeps_only_the_first_two_sentences() -> None:
    assert clean("Uno. Due! Tre? Quattro.", 400) == "Uno. Due!"
    assert clean("Una sola frase senza punto", 400) == "Una sola frase senza punto"
    assert clean("Bo: Ciao. Dopo.", 400, ("Bo",), sentences=1) == "Ciao."


async def test_il_prompt_e_il_nome_della_lingua_vengono_dai_cataloghi() -> None:
    """`dialogue.system_prompt` e `dialogue.language_name` stanno in `locales/<lingua>/dialogue.yaml`; un codice senza catalogo si usa com'e'."""
    fake = FakeOllama()
    d = _dialogue(fake)
    await d.reply(MOB, "Bo", "Hi", "en")
    await d.reply(MOB, "Cy", "Salut", "fr")
    assert "in English." in fake.calls[0]["messages"][0]["content"] and "in fr." in fake.calls[1]["messages"][0]["content"]
