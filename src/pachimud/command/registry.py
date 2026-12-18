import functools
import importlib
import inspect
import time
from logging import getLogger
from typing import TYPE_CHECKING, Any, Callable, ParamSpec, Protocol, TypeVar, cast

from .definitions import Meta, fold_meta, packaged_entries
from .injection import inject
from pachimud.common.registry import Registry, key_of
from pachimud.trigger import engine
from pachimud.character.enums import Position
from pachimud.character.saving import max_level

if TYPE_CHECKING:
    from pachimud.character.creature import Creature

log = getLogger(__name__)


# 1. Definiamo i tipi generici per preservare la firma della funzione originale
P = ParamSpec("P")  # Cattura i parametri di input della funzione (*args, **kwargs)
R = TypeVar("R", covariant=True)  # Cattura il tipo del valore di ritorno della funzione


# 2. Definiamo il Protocollo che unisce la funzione originale ai nuovi attributi
class CommandWithInfos(Protocol[R]):
    """Un comando registrato: la funzione avvolta da `inject`, quindi si chiama con le *parole* digitate (`take_cmd(ch, "spada", "sacco")`),
    non con gli argomenti tipizzati `Annotated[..., Arg]` della funzione originale, e per questo qui non ne conserva la firma."""

    def __call__(self, *args: Any, **kwargs: Any) -> R: ...  # noqa: D102 - firma di un Protocol

    name: str
    description: str
    aliases: tuple[str, ...]
    group: str
    internal: bool = False
    waits: bool = False
    min_level: int = 0
    min_position: "Position | None" = None
    category: int = 0
    defaults: Meta
    """I valori del decoratore (o di chi ha dichiarato il comando): i YAML di `definitions/commands/` ci si sovrappongono."""
    hard_aliases: tuple[str, ...]
    """Gli alias propri (decoratore o YAML `aliases`), distinti da quelli di lingua e dai nomi brevi che `layers` aggiunge dopo."""
    level_cell: list[int] | None
    """Il livello di `requires_level`, se c'e': e' la cella che quel decoratore legge a ogni uso, cosi' un YAML lo puo' cambiare."""


class _Commands(Registry[str, CommandWithInfos]):
    """Il registro dei comandi: una voce per il nome e una per ogni alias. Togliere un comando toglie anche i suoi alias e il suo posto nel
    gruppo; la fotografia comprende i gruppi (`GROUPS`, l'ordine di `help`)."""

    def remove(self, key: str) -> None:
        """Toglie il comando `key` con i suoi alias e dal suo gruppo."""
        unregister_command(key)

    def snapshot(self) -> Any:
        """I comandi e i gruppi."""
        return dict(self), {g: (d, list(fs)) for g, (d, fs) in GROUPS.items()}

    def restore(self, saved: Any) -> None:
        """Rimette comandi e gruppi della fotografia."""
        commands, groups = saved
        super().restore(commands)
        GROUPS.clear()
        GROUPS.update({g: (d, list(fs)) for g, (d, fs) in groups.items()})

    def revert(self, saved: Any) -> None:
        """La fine di `isolated` sui comandi (i gruppi li sistema `unregister_command`)."""
        super().revert(saved[0])


COMMANDS: Registry[str, CommandWithInfos] = _Commands("command")
GROUPS: dict[str, tuple[str, list[CommandWithInfos]]] = {}
INTERCEPTORS: Registry[str, Callable[["Creature", CommandWithInfos, list[str]], bool]] = Registry("command_interceptor")
"""Funzioni che vedono ogni comando prima che parta (le `special` dei mob, es. il negoziante): se una ritorna vero il comando e' consumato."""


def command_interceptor(fn: Callable[["Creature", CommandWithInfos, list[str]], bool]):  # noqa: ANN201
    """Decoratore: registra `fn(character, comando, argomenti) -> bool` fra gli intercettatori (stessa funzione, stesso posto)."""
    return INTERCEPTORS.add(fn)


def unregister_command_interceptor(fn: Callable[..., bool]) -> bool:
    """Toglie l'intercettatore `fn` (`True` se c'era)."""
    return INTERCEPTORS.unregister(key_of(fn))


def intercepted(character: "Creature", func: CommandWithInfos, args: list[str]) -> bool:
    """Vero se un intercettatore ha consumato il comando; un intercettatore che fallisce viene loggato e ignorato."""
    for fn in list(INTERCEPTORS.values()):
        try:
            if fn(character, func, args):
                return True
        except Exception:
            log.exception("Intercettatore %s fallito per %s", fn.__qualname__, character.loginfo())
    return False


def get_group_info(fn: Callable[P, R]) -> tuple[str, str]:
    """Restituisce il nome del gruppo e il nome del comando."""
    try:
        module = importlib.import_module(fn.__module__)
    except ImportError:
        log.warning("Could not import module %s", fn.__module__)
        return fn.__module__.rpartition(".")[-1], ""
    group = getattr(module, "GROUP", fn.__module__.rpartition(".")[-1]) or ""
    group_description = getattr(module, "GROUP_DESCRIPTION", "") or ""
    return group, group_description


def execute_command(character: "Creature", command: str, *args) -> None:
    """Esegue un comando come se fosse il giocatore."""
    global COMMANDS

    cmd: Callable | None = COMMANDS.get(command)
    if cmd is None:
        log.warning("%s tried to execute unknown command '%s'.", character.loginfo(), command)
        character.message(character.t("errors.command_unknown", command=command))
        return
    if character.is_mob and character.room is not None:  # un mob che scrive un comando: scattano i `command` di chi e' in stanza

        if engine.command(character.room, character, cmd.name, list(args), tuple(cmd.aliases)):
            return
    cmd(character, *args)


def command(
    name: str,
    *,
    aliases: tuple[str, ...] = (),
    description: str = "",
    group: str = "",
    group_description: str = "",
    internal: bool = False,
    min_position: "Position | None" = None,
    waits: bool = False,
) -> Callable[[Callable[P, R]], CommandWithInfos[R]]:
    """Registra la funzione decorata in COMMANDS con il nome `name` e i suoi `aliases`.

    `min_position`: posizione minima per usarlo (come la tabella dei comandi); `waits`: non si puo' usare finche'
    dura l'attesa dopo un'azione di combattimento. Sono valori di default: `definitions/commands/*.yaml` li
    sovrascrive (alias, `min_level`, `min_position`, `waits`, `internal`, `description`, `group`); qui si applica lo strato di serie,
    gli altri (estensioni, `extra_definition_paths`) li applica `layers.apply_command_definitions`."""

    def deco(fn: Callable[P, R]) -> CommandWithInfos[R]:
        """Aggiunge `fn` a COMMANDS e le assegna la descrizione (esplicita o dalla docstring)."""
        # nome diverso da `description`: assegnarlo qui lo renderebbe locale a deco
        desc = description or (fn.__doc__ or "").strip()
        level_cell = getattr(fn, "level_cell", None)  # impostato da `requires_level`
        group_name, gdescription = get_group_info(fn)
        key = name.lower()
        defaults = Meta(tuple(aliases), getattr(fn, "min_level", 0), min_position, waits, internal, desc, group or group_name,
                        group_description or gdescription)
        meta = fold_meta(defaults, packaged_entries().get(key, ()))
        # chiave del catalogo: commands.<gruppo>.<nome nel decorator>; l'usage mancante si legge in `<chiave>.help.usage`
        fn = inject(fn, f"commands.{group or group_name}.{key}")
        local_func: CommandWithInfos[R] = cast(CommandWithInfos[R], _guard(fn, lambda character: _allowed(local_func, character)))
        local_func.name = key
        local_func.defaults = defaults
        local_func.level_cell = level_cell
        set_meta(local_func, meta)
        local_func.aliases = local_func.hard_aliases = meta.aliases
        GROUPS.setdefault(local_func.group, (meta.group_description, []))[1].append(local_func)
        for n in (key, *(a.lower() for a in meta.aliases)):
            COMMANDS[n] = local_func
        log.debug(  # centinaia di righe a ogni avvio e in ogni comando della CLI: il server scrive il totale (INFO)
            "Registered command '%s' with aliases %s and description '%s'",
            key,
            list(meta.aliases),
            meta.description,
        )
        return local_func

    return deco


def set_meta(cmd: CommandWithInfos, meta: Meta) -> None:
    """Mette in `cmd` i valori di `meta` (tranne la riconciliazione degli alias col registro, che spetta a `layers`). Le guardie
    leggono questi attributi a ogni uso: cambiarli cambia subito il comando."""
    cmd.description, cmd.group, cmd.category = meta.description, meta.group, meta.category
    cmd.internal, cmd.waits, cmd.min_position, cmd.min_level = meta.internal, meta.waits, meta.min_position, meta.min_level
    if cmd.level_cell is not None:
        cmd.level_cell[0] = meta.min_level


def unregister_command(name: str) -> bool:
    """Toglie il comando `name` con i suoi alias e dal suo gruppo (`True` se c'era). Utile ai test e alla ricarica delle estensioni."""
    func = COMMANDS.get(name.lower())
    if func is None:
        return False
    for n in [n for n, f in COMMANDS.items() if f is func]:
        del COMMANDS[n]
    for group in [g for g, (_, funcs) in GROUPS.items() if func in funcs]:
        GROUPS[group][1].remove(func)
        if not GROUPS[group][1]:
            del GROUPS[group]
    return True


def async_command(name: str, **kwargs) -> Callable[[Callable[P, R]], CommandWithInfos[R]]:
    """Come `command`, ma per i comandi che fanno I/O (DB, rete): la funzione deve essere `async def`.

    Se non lo e' solleva `TypeError` all'import, cosi' un comando senza `await` dentro non passa inosservato.
    Accetta gli stessi argomenti di `command`."""
    register = command(name, **kwargs)

    def deco(fn: Callable[P, R]) -> CommandWithInfos[R]:
        if not inspect.iscoroutinefunction(fn):
            raise TypeError(f"{fn.__qualname__}: async_command richiede una funzione async")
        return register(cast(Callable[P, R], fn))

    return deco


def _guard(fn, allowed):
    """Avvolge `fn` (sync o async) eseguendola solo se `allowed(character)` e' vero.

    Il wrapper e' async solo se `fn` lo e': i comandi sync restano sync."""
    if inspect.iscoroutinefunction(fn):

        @functools.wraps(fn)
        async def async_wrapper(character, *args):
            """Esegue `fn` solo se `allowed(character)` e' vero, altrimenti non fa nulla."""
            if allowed(character):
                return await fn(character, *args)

        return async_wrapper

    @functools.wraps(fn)
    def sync_wrapper(character, *args):
        if allowed(character):
            return fn(character, *args)

    return sync_wrapper


_DENIED = {
    Position.DEAD: "dead", Position.MORTALLY_WOUNDED: "wounded", Position.INCAPACITATED: "wounded",
    Position.STUNNED: "stunned", Position.SLEEPING: "sleeping", Position.RESTING: "resting",
    Position.SITTING: "sitting", Position.FIGHTING: "fighting",
}
"""Posizione -> parte della chiave `fight.denied.*` che spiega perche' un comando non si puo' usare."""


def _allowed(cmd: CommandWithInfos, character: "Creature") -> bool:
    """La guardia di ogni comando: posizione minima, attesa dopo un'azione e livello (se non lo guarda gia' `requires_level`), letti
    dagli attributi del comando; avvisa il giocatore con il motivo del rifiuto."""
    if getattr(character, "affects", None) and character.is_affected("PARALYSIS"):  # come l'interprete: un paralizzato non fa nessun comando
        character.message(character.t("fight.denied.paralyzed"))
        return False
    if cmd.min_position is not None and character.position < cmd.min_position:
        character.message(character.t(f"fight.denied.{_DENIED.get(character.position, 'standing')}"))
        return False
    if cmd.waits and time.monotonic() < character.wait_until:
        character.message(character.t("fight.wait"))
        return False
    if cmd.min_level and cmd.level_cell is None and max_level(character) < cmd.min_level:
        character.message(character.t("errors.level_required"))
        return False
    return True


def requires_level(min_level: int):
    """Il comando richiede almeno il livello `min_level` in una qualsiasi classe.

    Il livello sta in una cella (`level_cell`): `definitions/commands/*.yaml` puo' sovrascriverlo con `min_level:`. I comandi del
    nucleo lo scrivono direttamente nel YAML."""

    cell = [min_level]

    def allowed(character) -> bool:
        if max_level(character) < cell[0]:
            character.message(character.t("errors.level_required"))
            return False
        return True

    def deco(fn):
        guarded = _guard(fn, allowed)
        guarded.min_level = min_level  # type: ignore[attr-defined]
        guarded.level_cell = cell  # type: ignore[attr-defined]
        return guarded

    return deco


def not_while_fighting(fn):
    """Il comando non si può usare durante un combattimento."""

    def allowed(character) -> bool:
        if character.is_fighting:
            character.message(character.t("errors.not_while_fighting"))
            return False
        return True

    return _guard(fn, allowed)


def cooldown(seconds: float):
    """Il comando si può ripetere solo dopo `seconds` (per giocatore)."""

    def deco(fn):
        def allowed(character) -> bool:
            now = time.monotonic()
            if now - character.cooldowns.get(fn.__name__, float("-inf")) < seconds:
                character.message(character.t("errors.cooldown"))
                return False
            character.cooldowns[fn.__name__] = now
            return True

        return _guard(fn, allowed)

    return deco
