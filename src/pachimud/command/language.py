from .registry import async_command

GROUP = "settings"
GROUP_DESCRIPTION = "Impostazioni"


@async_command("language")
async def language(character, code: str | None = None, *_: str) -> None:
    """Mostra o cambia la lingua dei messaggi.
    usage: language [codice]
    """
    player = character.player
    i18n = player.server.i18n
    available = ", ".join(i18n.languages)
    if not code:
        player.send_message(player.t("commands.settings.language.player.current", current=player.language or i18n.default, available=available))
    elif (code := code.lower()) not in i18n.languages:
        player.send_message(player.t("commands.settings.language.errors.unknown", code=code, available=available))
    else:
        await player.set_language(code)
        player.send_message(player.t("commands.settings.language.player.changed", language=code))
