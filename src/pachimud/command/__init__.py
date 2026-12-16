import importlib
import pkgutil
from .general import move_to_tail
from .layers import apply_command_definitions

# Schema dell'help generale (riferimento, non usato dal codice):
# Help Generale:
# -------------------------------------------------------------------------
# Comunicazione:                  | Movimento:
#   say ('), shout, tell,         |   north, south, east, west, up, down,
#   emote (:), ask, whisper,      |   enter, exits, follow, mount, ride,
#   deafen, gossip, auction,      |   dismount, stand, rest, sit, sleep
#   nogossip, noauction, sign,    |   wake, unlock, lock, open, close
#   gtell, report, notell         |
# -------------------------------------------------------------------------
# Oggetti:                        | Combattimento:
#   get, put, drop, wear,         |   kill, hit, backstab, kick, bash,
#   wield, hold, grab, give,      |   flee, cast, wimp, assist, memorize, 
#   look, examine, eat, drink,    |   recall (sorcer cast),berserk,
#   sip, taste, remove, pour,     |   bellow, warcry, blast, shoot, stopfight,
#   quaff                         |   resque
# -------------------------------------------------------------------------
# Informazioni/Inventario:        | Varie:  
#   score, attribute, world,      |   save, quit, !, brief, compact,
#   news, info, inv, read, status |   typo, bug, idea, allspells, skill,
#   time, wizlist, display        |   prac, gain


def discover_commands():
    """Importa tutti i moduli di comando e applica in ordine le definizioni YAML e gli alias."""
    for _, module_name, _ in pkgutil.iter_modules(__path__, prefix=f"{__name__}."):
        importlib.import_module(module_name)

    move_to_tail()  # in coda: le abbreviazioni inglesi esistenti restano quelle di prima

    apply_command_definitions()  # strato di serie di definitions/commands: comandi dichiarati, alias di lingua (i verbi italiani)
    # dopo tutti i comandi, cosi' non oscurano le abbreviazioni inglesi; gli altri strati li applica chi conosce le cartelle (il server)
