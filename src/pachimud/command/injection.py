"""Dependency injection dei parametri dei comandi: `Annotated[T, Arg(...)]` viene risolto prima della chiamata."""

import inspect
import typing
from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Annotated, Any

if TYPE_CHECKING:
    from pachimud.character.creature import Creature as CreatureT


@dataclass(frozen=True)
class Arg:
    """Come ricavare un parametro dalla parola digitata.

    `resolve(character, parola, ...)` ritorna il valore, o `None` se non trova nulla: allora il comando non parte
    e il personaggio riceve il messaggio `not_found` (con `{name}` = le parole). Prende tante parole quanti
    sono i suoi parametri dopo `character` (quelli con default sono facoltativi). Se mancano le obbligatorie si
    invia l'uso del comando, a meno che `optional`: allora il parametro vale il suo default (di solito `None`)."""

    resolve: Callable[..., Any]  # (character, *parole): il numero di parole varia per resolver, non tipizzabile
    not_found: str
    optional: bool = False
    name_words: int | None = None
    """Quante delle parole digitate formano `{name}` nel messaggio `not_found` (default: tutte)."""


@dataclass(frozen=True)
class RequirePlayer:
    """Marcatore per `character`: il comando parte solo se il personaggio ha un giocatore (non i mob)."""


def inject(fn: Callable, name: str) -> Callable:
    """Ritorna `fn` avvolta in modo che i parametri `Annotated[..., Arg]` ricevano il valore risolto.

    Le parole in piu' vanno al `*args` di `fn`. Se un valore non si risolve il comando non parte e
    il personaggio riceve il messaggio d'errore. Senza parametri `Arg` ritorna `fn` invariata."""
    try:
        hints = typing.get_type_hints(fn, include_extras=True)
    except NameError as exc:  # un tipo importato solo sotto TYPE_CHECKING: senza questo l'errore non dice di chi e' la colpa
        raise NameError(
            f"comando '{name}' ({fn.__module__}.{fn.__qualname__}): {exc}. I tipi dei parametri di un comando si risolvono a runtime: "
            "importali fuori da `if TYPE_CHECKING:`."
        ) from exc
    all_params = list(inspect.signature(fn).parameters.values())
    params = all_params[1:]  # senza `character`
    first = hints.get(all_params[0].name) if all_params else None
    needs_player = (
        first is not None
        and typing.get_origin(first) is Annotated
        and any(isinstance(m, RequirePlayer) for m in first.__metadata__)
    )
    args = {
        p.name: next((m for m in hints[p.name].__metadata__ if isinstance(m, Arg)), None)
        for p in params
        if p.name in hints and typing.get_origin(hints[p.name]) is Annotated
    }
    if not any(args.values()) and not needs_player:
        return fn
    positional = [p for p in params if p.kind is p.POSITIONAL_OR_KEYWORD]
    arity: dict[str, tuple[int, int]] = {}  # per parametro: (parole obbligatorie, parole massime) di `resolve`
    for name_, a in args.items():
        if a is not None:
            res = list(inspect.signature(a.resolve).parameters.values())[1:]  # senza `character`
            arity[name_] = (sum(r.default is r.empty for r in res), len(res))

    def wrapper(character: "CreatureT", *words: str):
        if needs_player and not character.player:
            return None
        values: list[Any] = []
        rest = list(words)
        for p in positional:
            arg = args.get(p.name)
            if arg is None:
                word = rest.pop(0) if rest else None
                values.append(word if word is not None else p.default)
                continue
            required, total = arity[p.name]
            if len(rest) < required:  # parola (o parole) mancante: uso del comando, o default se facoltativo
                if not arg.optional:
                    character.message(character.t(f"{name}.help.usage"))
                    return None
                values.append(p.default if p.default is not p.empty else None)
                continue
            words_for_arg = [rest.pop(0).lower() for _ in range(min(total, len(rest)))]
            if (value := arg.resolve(character, *words_for_arg)) is None:
                character.message(character.t(arg.not_found, name=" ".join(words_for_arg[: arg.name_words])))
                return None
            values.append(value)
        return fn(character, *values, *rest)

    wrapper.__name__, wrapper.__doc__, wrapper.__module__ = fn.__name__, fn.__doc__, fn.__module__
    wrapper.__wrapped__ = fn  # type: ignore[attr-defined]
    return wrapper
