import importlib
import sys
from logging import getLogger

from pachimud.character.creature import is_player
from pachimud.command.args import WithPlayer
from pachimud.weather import Event

from . import definitions, discover_commands, layers
from .registry import COMMANDS, command
from pachimud.fight.combat import everyone

log = getLogger(__name__)

GROUP = "admin"
GROUP_DESCRIPTION = "Amministrazione"

FIRST = ("pachimud.command.injection", "pachimud.command.args")
"""Moduli da ricaricare per primi: i comandi ne importano i nomi (`Item`, `Critter`...)."""
KEEP = ("pachimud.command", "pachimud.command.registry", "pachimud.command.definitions", "pachimud.command.layers", "pachimud.command.declared")
"""Moduli che non si ricaricano: `registry` perderebbe `COMMANDS` e i comandi gia' registrati, `layers` gli alias applicati e i comandi
dichiarati in YAML (i file di `definitions/commands` si rileggono comunque)."""


def reload_commands() -> int:
    """Ricarica i moduli dei comandi e ne rifa' la registrazione, cosi' modifiche, comandi nuovi e comandi tolti
    hanno effetto senza riavviare. Ritorna il numero di comandi (alias compresi).

    Se un modulo non si ricarica (errore di sintassi...) restano registrati i comandi di prima e l'errore sale.
    shortcut: solo i moduli di `pachimud.command`; classi come `Character`/`Creature` con istanze vive, i dataclass
    e gli helper non si ricaricano, per quelli serve il riavvio."""
    importlib.invalidate_caches()
    definitions.clear_cache()  # i file YAML si rileggono
    roots = layers.current_roots()  # gli strati di definitions/commands applicati dal server: discover_commands rimette solo quello di serie
    old = dict(COMMANDS)
    names = [m for m in sys.modules if m.startswith("pachimud.command.") and m not in KEEP]
    names.sort(key=lambda m: (m not in FIRST, FIRST.index(m) if m in FIRST else 0, m))
    COMMANDS.clear()  # un comando tolto dal codice sparisce; se qualcosa fallisce si rimette `old`
    try:
        for name in names:
            importlib.reload(sys.modules[name])
        discover_commands()  # moduli nuovi, mai importati prima
        layers.apply_command_definitions(roots)
    except BaseException:
        COMMANDS.clear()
        COMMANDS.update(old)
        raise
    return len(COMMANDS)


@command("reloadlocale")
def reload_locale(character, *_: str) -> None:
    """Ricarica i cataloghi di traduzione senza riavviare il server.
    """
    player = character.player
    try:
        keys = player.server.reload_locales()
    except Exception as exc:  # noqa: BLE001 - YAML rotto, chiavi doppie...: i cataloghi vecchi restano attivi
        log.warning("Ricarica dei cataloghi fallita: %s", exc)
        character.message(character.t("commands.admin.reloadlocale.errors.failed", error=str(exc)))
        return
    from . import help as help_module  # import locale: a livello di modulo cambierebbe l'ordine di registrazione dei comandi
    help_module._help_tables.clear()  # la tabella dell'help e' in cache per lingua
    log.info("%s ha ricaricato i cataloghi (%s chiavi).", character.name, keys)
    character.message(character.t("commands.admin.reloadlocale.player.done", keys=keys))


@command("reloadcode")
def reload_code(character, *_: str) -> None:
    """Ricarica il codice dei comandi senza riavviare il server (vedi `reload_commands`).
    """
    try:
        count = reload_commands()
    except Exception as exc:  # errore nel codice appena modificato: restano i comandi vecchi
        log.exception("Ricarica dei comandi fallita")
        character.message(
            character.t("commands.admin.reloadcode.errors.failed", error=f"{type(exc).__name__}: {exc}")
        )
        return
    log.info("%s ha ricaricato i comandi (%s).", character.name, count)
    character.message(character.t("commands.admin.reloadcode.player.done", count=count))


@command("reloadzone")
def reload_zone(character: WithPlayer, vnum: int = 0, *_: str) -> None:
    """Ricarica le zone senza riavviare il server.
    """
    if vnum == 0:
        if character.room.zone:
            vnum_int = character.room.zone.vnum
        else:
            character.message(character.t("commands.admin.resetzone.errors.invalid_vnum", vnum=vnum))
            return
    else:
        try:
            vnum_int = int(vnum)
        except ValueError:
            character.message(character.t("commands.admin.resetzone.errors.invalid_vnum", vnum=vnum))
            return
    try:
        zone = character.room.manager.zones.get(vnum_int)
        if not zone:
            character.message(character.t("commands.admin.reloadzone.errors.not_found", vnum=vnum))
            return
        count = character.room.manager.reload_zone(zone)
    except Exception as exc:
        log.exception("Ricarica delle zone fallita")
        character.message(
            character.t("commands.admin.reloadzone.errors.failed", error=f"{type(exc).__name__}: {exc}")
        )
        return
    log.info("%s ha ricaricato le zone (%s).", character.name, count)
    character.message(character.t("commands.admin.reloadzone.player.done", count=count))


@command("resetzone")
def reset_zone(character: WithPlayer, vnum: int = 0, *_: str) -> None:
    """Resetta le zone senza riavviare il server.
    """
    if vnum == 0:
        if character.room.zone:
            vnum_int = character.room.zone.vnum
        else:
            character.message(character.t("commands.admin.resetzone.errors.invalid_vnum", vnum=vnum))
            return
    else:
        try:
            vnum_int = int(vnum)
        except ValueError:
            character.message(character.t("commands.admin.resetzone.errors.invalid_vnum", vnum=vnum))
            return
    try:
        zone = character.room.manager.zones.get(vnum_int)
        if not zone:
            character.message(character.t("commands.admin.resetzone.errors.not_found", vnum=vnum))
            return
        character.room.manager.reset_zone(zone)
    except Exception as exc:
        log.exception("Reset delle zone fallito")
        character.message(
            character.t("commands.admin.resetzone.errors.failed", error=f"{type(exc).__name__}: {exc}")
        )
        return
    log.info("%s ha resettato le zone (%s).", character.name, vnum)
    character.message(character.t("commands.admin.resetzone.player.done", vnum=vnum))


@command("racewar")
def racewar(character, *args: str) -> None:
    """Attiva o toglie `RACE_WAR` a un giocatore: due giocatori con `racewar` possono combattersi."""

    target = next((c for c in everyone(character.srv) if is_player(c) and args and c.name.lower().startswith(args[0].lower())), None)
    if target is None:
        character.message(character.t("commands.admin.racewar.errors.nobody"))
        return
    prefs: list[str] = target.preferences
    on = "racewar" not in prefs
    (prefs.append if on else prefs.remove)("racewar")
    character.message(character.t(f"commands.admin.racewar.player.{'on' if on else 'off'}", target=target.name))


@command("eclipse")
def eclipse(character, *_: str) -> None:
    """Attiva o disattiva (`interven eclipse`) l'eclissi: il mondo resta al buio e il sole non sorge."""
    srv = character.srv
    on = not srv.weather.eclipse
    srv.weather.set_eclipse(on)
    srv.send_weather([Event(f"weather.eclipse_{'on' if on else 'off'}")])
    character.message(character.t(f"commands.admin.eclipse.player.{'on' if on else 'off'}"))
