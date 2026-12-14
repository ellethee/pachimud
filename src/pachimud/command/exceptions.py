class CommandError(Exception):
    """Eccezione base per gli errori dei comandi."""

    key: str = "errors.command_failed"
    params: dict[str, str] = {}

    def __init__(self, *args: str, **params) -> None:
        super().__init__(*args)
        self.message = args[0] if args else params.get("message", params.get("msg", ""))
        params.setdefault("message", self.message)
        params.setdefault("msg", self.message)
        self.key = self.__class__.key
        self.params = params


class CommandUnknown(CommandError):
    """Eccezione sollevata quando un comando non viene trovato."""

    key: str = "errors.command_unknown"


class CommandSyntaxError(CommandError):
    """Eccezione sollevata quando la sintassi di un comando è errata."""

    key: str = "errors.syntax"
