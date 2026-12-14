import inspect
from logging import getLogger
from typing import Any, Callable, Dict, Tuple, Type

from pydantic import BaseModel, ValidationError

log = getLogger(__name__)


class GMCPRouter:
    """Gestisce la registrazione e il routing dei pacchetti GMCP in arrivo."""

    def __init__(self):
        self._routes: Dict[str, Tuple[Type[BaseModel], Callable[..., Any]]] = {}

    def route(self, command: str, model: Type[BaseModel]):
        """Decoratore per registrare un modello Pydantic e la sua funzione di callback."""

        def decorator(func: Callable[..., Any]):
            self._routes[command.lower()] = (model, func)
            return func

        return decorator

    async def dispatch(self, package: str, data: Any, player: Any) -> bool:
        """Valida con Pydantic il pacchetto GMCP gia' decodificato da telnetlib3 e chiama
        l'handler registrato. `data` puo' essere `None` (pacchetto senza payload, trattato come
        `{}`), un oggetto o una lista (es. `Core.Supports.Set`, un array di stringhe: serve un
        `RootModel`). Qualunque altro tipo viene scartato con un log."""
        cmd = package.lower()
        route = self._routes.get(cmd)
        if route is None:
            log.debug("Comando GMCP non registrato: %s", cmd)
            return False

        model_cls, handler = route
        if not isinstance(data, (dict, list)) and data is not None:
            log.warning("Payload GMCP non valido per %s (atteso un oggetto o una lista): %r", cmd, data)
            return False

        try:
            validated_data = model_cls.model_validate({} if data is None else data)
        except ValidationError as e:
            log.warning("Errore di validazione Pydantic per %s: %s", cmd, e)
            return False

        try:
            if inspect.iscoroutinefunction(handler):
                await handler(player, validated_data)
            else:
                handler(player, validated_data)
        except Exception:
            log.exception("Errore imprevisto nell'handler GMCP %s", cmd)
            return False

        return True
