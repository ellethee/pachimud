"""Punti di aggancio generici del nucleo per le estensioni: regole sul PKILL, sulla morte di un giocatore e sull'uscita dal gioco.

Il nucleo vieta il PKILL (salvo stanze `ARENA`), tratta la morte in arena senza costi e lascia uscire dal gioco; un'estensione (le sfide) puo'
permettere un combattimento, gestire una morte o impedire un'uscita registrando una funzione con i decoratori qui sotto (esposti da
`pachimud.api`). I registri sono `Registry` (`common/registry.py`), per `modulo.nome` le regole: `registries.py` li fotografa, li ripristina e li svuota con l'estensione."""

from __future__ import annotations

import importlib
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel

from pachimud.common.registry import Registry

PVP_ALLOWED: Registry[str, Callable[[Any, Any], bool]] = Registry("pvp_allowed")
"""`fn(attaccante, bersaglio) -> bool`: vero se l'estensione ammette il combattimento tra due giocatori."""
DEATH_RULES: Registry[str, Callable[[Any, Any], bool]] = Registry("death_rule")
"""`fn(vittima, assassino) -> bool`: chiamata prima che un giocatore muoia; vero se la normale perdita (hole) non va applicata."""
DEATH_SAVERS: Registry[str, Callable[[Any, Any], bool]] = Registry("death_save")
"""`fn(vittima, assassino) -> bool`: chiamata quando un giocatore sarebbe morto; vero se l'estensione l'ha gia' gestito (lo ha riportato in vita
altrove): niente cadavere, niente perdite. `assassino` puo' mancare (veleno, fame...)."""
QUIT_BLOCKERS: Registry[str, Callable[[Any], str | None]] = Registry("quit_blocker")
"""`fn(personaggio) -> chiave del messaggio | None`: una chiave impedisce l'uscita dal gioco (`quit`, `rent`)."""
SPELL_BLOCKERS: Registry[str, Callable[[Any, Any, Any], str | None]] = Registry("spell_blocker")
"""`fn(magia, chi_lancia, bersaglio) -> chiave del messaggio | None`: una chiave impedisce la magia, da qualunque parte arrivi (`cast`, pergamene, pozioni, bacchette...)."""
PROMPT_TOKENS: Registry[str, Callable[[Any], Any]] = Registry("prompt_token")
"""`lettera -> fn(personaggio)`: le lettere in piu' del prompt (`%z`); una lettera non registrata resta com'e'."""
VITALS_FIELDS: Registry[str, Callable[[Any], dict[str, Any]]] = Registry("vitals_field")
"""`fn(personaggio) -> campi`: i campi in piu' di `Char.Vitals` per i client italiano (es. `an`/`an_max`)."""


class _CharacterStates(Registry[str, type]):
    """Il registro degli stati per personaggio: togliere uno stato toglie anche la sua tabella da `Base.metadata` (la ricarica del modulo la
    ridefinisce; la tabella nel DB resta). Se rientra la stessa classe (un modulo dei modelli non si ricarica), rientra anche la tabella."""

    def register(self, key: str, value: type) -> type:
        """Registra il modello e rimette la sua tabella nei modelli, se un `remove` l'aveva tolta."""
        _attach_table(value)
        return super().register(key, value)

    def restore(self, saved: Any) -> None:
        """Come `Registry.restore` (la fine di una ricarica fallita), con le tabelle dei modelli che tornano."""
        super().restore(saved)
        for model in self.values():
            _attach_table(model)

    def remove(self, key: str) -> None:
        """Toglie lo stato `key` e la sua tabella dai modelli."""
        if (model := self.pop(key, None)) is not None:
            from pachimud.database.base import Base  # in funzione: rompe un ciclo di import

            Base.metadata.remove(model.__table__)
            Base.registry._dispose_cls(model)


def _attach_table(model: Any) -> None:
    """Mette la tabella di `model` in `Base.metadata`, se non c'e' gia' lei."""
    from pachimud.database.base import Base  # in funzione: rompe un ciclo di import

    table = model.__table__
    if Base.metadata.tables.get(table.key) is not table:
        Base.metadata._add_table(table.name, table.schema, table)


CHARACTER_STATES: Registry[str, type] = _CharacterStates("character_state")
"""Nome -> modello (tabella `ext_<nome>`, `database/ext_state.py`) dello stato per personaggio di un'estensione: `Character.ext[nome]`."""


def character_state(name: str, model: type) -> None:
    """Registra lo stato persistente per personaggio di un'estensione: `model` e' un modello SQLAlchemy `(CharacterExt, Base)` con
    `__tablename__ = "ext_<name>"`. Il nucleo lo carica col personaggio (una query per tabella) e lo salva solo se cambia; si usa come
    `ch.ext[name]`. Spenta l'estensione, la voce non c'e' e il nucleo non tocca la tabella."""
    if getattr(model, "__tablename__", None) != f"ext_{name}":
        raise ValueError(f"lo stato '{name}' vuole la tabella ext_{name}, non {getattr(model, '__tablename__', None)}")
    CHARACTER_STATES.register(name, model)


MODEL_MODULES: Registry[str, Any] = Registry("model_module")
"""Nome -> modulo con i modelli SQLAlchemy (tabelle proprie, su `Base.metadata`) che un'estensione dichiara: `db init|upgrade|copy`, alembic e la cancellazione del personaggio li vedono."""
CHARACTER_DELETERS: Registry[str, Callable[[Any, str], Awaitable[None]]] = Registry("character_deleter")
"""`async fn(session, nome_minuscolo)`: cancella i dati di un'estensione legati a un personaggio che viene cancellato (nella stessa transazione, senza commit)."""


def model_module(name: str) -> Any:
    """Dichiara il modulo `name` con i modelli di un'estensione (tabelle non `ext_*`, es. i clan): lo importa e lo registra, cosi' `db init`/`upgrade`/`copy`
    e alembic creano e copiano le sue tabelle. Spenta l'estensione il modulo non e' caricato: `db copy` rifiuta una sorgente con dati in tabelle sconosciute."""
    return MODEL_MODULES.register(name, importlib.import_module(name))


def character_deleter(fn: Callable[[Any, str], Awaitable[None]]) -> Callable[[Any, str], Awaitable[None]]:
    """Decoratore: registra `async fn(session, nome_minuscolo)` chiamata quando un personaggio viene cancellato dal DB (i dati dell'estensione legati al nome)."""
    return CHARACTER_DELETERS.add(fn)


def pvp_allowed(fn: Callable[[Any, Any], bool]) -> Callable[[Any, Any], bool]:
    """Decoratore: registra una regola che ammette il PKILL tra due giocatori."""
    return PVP_ALLOWED.add(fn)


def death_rule(fn: Callable[[Any, Any], bool]) -> Callable[[Any, Any], bool]:
    """Decoratore: registra una regola chiamata alla morte di un giocatore."""
    return DEATH_RULES.add(fn)


def death_save(fn: Callable[[Any, Any], bool]) -> Callable[[Any, Any], bool]:
    """Decoratore: registra una regola che puo' evitare la morte di un giocatore (es. l'eliminazione in una giostra)."""
    return DEATH_SAVERS.add(fn)


def death_saved(victim: Any, killer: Any) -> bool:
    """Vero se una regola delle estensioni ha gestito la morte di `victim` (solo i giocatori con un client)."""
    return _real_players(victim) and any(rule(victim, killer) for rule in list(DEATH_SAVERS.values()))


def quit_blocker(fn: Callable[[Any], str | None]) -> Callable[[Any], str | None]:
    """Decoratore: registra un controllo che puo' impedire l'uscita dal gioco."""
    return QUIT_BLOCKERS.add(fn)


def spell_blocker(fn: Callable[[Any, Any, Any], str | None]) -> Callable[[Any, Any, Any], str | None]:
    """Decoratore: registra un controllo che puo' impedire una magia."""
    return SPELL_BLOCKERS.add(fn)


def spell_blocked(skill: Any, caster: Any, target: Any) -> bool:
    """Vero se una regola delle estensioni impedisce `skill` da `caster` su `target`; in quel caso avvisa `caster`."""
    key = next((k for fn in list(SPELL_BLOCKERS.values()) if (k := fn(skill, caster, target)) is not None), None)
    if key is not None:
        caster.message(caster.t(key))
    return key is not None


def prompt_token(letter: str) -> Callable[[Callable[[Any], Any]], Callable[[Any], Any]]:
    """Decoratore: registra la funzione che da' il valore di `%<letter>` nel prompt."""
    def deco(fn: Callable[[Any], Any]) -> Callable[[Any], Any]:
        """Mette `fn` nel registro sotto la lettera."""
        return PROMPT_TOKENS.register(letter, fn)

    return deco


def vitals_field(fn: Callable[[Any], dict[str, Any]]) -> Callable[[Any], dict[str, Any]]:
    """Decoratore: registra una funzione che aggiunge campi a `Char.Vitals` (client italiano)."""
    return VITALS_FIELDS.add(fn)


def _real_players(*chars: Any) -> bool:
    """Tutti sono giocatori con un client (i mob e i personaggi senza connessione non contano)."""
    from pachimud.character.character import Character  # in funzione: rompe un ciclo di import

    return all(isinstance(c, Character) and c.player is not None for c in chars)


def pvp_error(ch: Any, target: Any) -> str | None:
    """Il motivo (chiave di messaggio) per cui `ch` non puo' attaccare il giocatore `target`; `None` se puo'. Fuori dall'arena, e dove
    nessuna estensione lo ammette, il PKILL e' vietato."""
    from pachimud.zone.room.flag_helpers import room_has_flag

    if not _real_players(ch, target):
        return None
    if room_has_flag(ch.room, "ARENA") and room_has_flag(target.room, "ARENA"):
        return None
    if any(rule(ch, target) for rule in list(PVP_ALLOWED.values())):
        return None
    return "fight.pvp.no_pkill"


def death_no_hole(victim: Any, killer: Any) -> bool:
    """Chiamata prima che un giocatore muoia: le regole delle estensioni (tutte, in ordine) e poi l'arena; vero se non si perde esperienza."""
    from pachimud.zone.room.flag_helpers import room_has_flag

    if not _real_players(victim):
        return False
    handled = [rule(victim, killer) for rule in list(DEATH_RULES.values())]
    return any(handled) or room_has_flag(victim.room, "ARENA")


def quit_block(ch: Any) -> str | None:
    """La chiave del messaggio di chi impedisce a `ch` di uscire dal gioco, se qualcuno lo impedisce."""
    return next((key for fn in list(QUIT_BLOCKERS.values()) if (key := fn(ch)) is not None), None)


@dataclass
class ZoneFile:
    """Un tipo di file YAML in piu' nella cartella di una zona (`invasion*.yaml`...): il prefisso del nome, il modello Pydantic e il controllo di `validate`."""

    prefix: str
    schema_name: str
    model: type[BaseModel]
    check: Callable[..., None] | None = None
    """`check(report, files, mobs, objects, rooms)` con `files = [(dati, percorso, zona)]`: chiamata da `pachimud validate`."""
    provides_rooms: bool = False
    """Il file crea stanze che non sono in `room*.yaml` (le celle della wild): `check(report, files, rooms)` va **prima** dei controlli sulle stanze e puo'
    registrare in `rooms.virtual` un predicato `fn(vnum) -> bool` per i vnum che esistono; una zona che ne ha non e' "senza stanze"."""

    def __post_init__(self) -> None:
        """Il modulo del registrante, perche' `registries.unregister_module` riconosca la voce."""
        self.__module__ = (self.check or self.model).__module__


ZONE_FILES: Registry[str, ZoneFile] = Registry("zone_file")
"""Prefisso del file -> tipo di file di zona registrato da un'estensione (l'estensione stessa lo legge: il nucleo lo valida e ne scrive lo schema JSON)."""
GMCP_PACKAGES: Registry[str, Callable[[Any], dict[str, Any]]] = Registry("gmcp_package")
"""Nome del pacchetto GMCP (`Invasion.Info`) -> `fn(player) -> dati`: inviato ai client italiano solo quando cambia."""
AGGRESSION_SPARES: Registry[str, Callable[[Any, Any], bool]] = Registry("aggression_spare")
"""`fn(mob, bersaglio) -> bool`: vero se il mob aggressivo non attacca di sua iniziativa quel bersaglio (es. gli invasori con i novizi)."""


ZONE_LOADERS: Registry[str, Callable[[Any, Any], None]] = Registry("zone_loader")
"""`fn(zona, ZoneManager)`: chiamata dopo la lettura delle stanze di una zona, perche' l'estensione legga i suoi file (`wild*.yaml`)."""
ROOM_VIEWS: Registry[str, Callable[[Any, Any], list[str]]] = Registry("room_view")
"""`fn(stanza, chi_guarda) -> righe`: righe che l'estensione aggiunge dopo il nome della stanza (la mappa della wild)."""


def zone_file(prefix: str, model: type[BaseModel], check: Callable[..., None] | None = None, schema_name: str | None = None, provides_rooms: bool = False) -> None:
    """Registra i file `<prefix>*.yaml` delle zone: `validate` li legge con `model` e chiama `check`; lo schema JSON si chiama `schema_name` (default il prefisso)."""
    ZONE_FILES.register(prefix, ZoneFile(prefix, schema_name or prefix, model, check, provides_rooms))


def zone_loader(fn: Callable[[Any, Any], None]) -> Callable[[Any, Any], None]:
    """Decoratore: registra una funzione che legge i file di zona di un'estensione quando il `ZoneManager` carica una zona."""
    return ZONE_LOADERS.add(fn)


def room_view(fn: Callable[[Any, Any], list[str]]) -> Callable[[Any, Any], list[str]]:
    """Decoratore: registra una funzione che aggiunge righe alla descrizione di una stanza."""
    return ROOM_VIEWS.add(fn)


def gmcp_package(name: str) -> Callable[[Callable[[Any], dict[str, Any]]], Callable[[Any], dict[str, Any]]]:
    """Decoratore: la funzione da' i dati del pacchetto GMCP `name` per un giocatore (inviato con `Player.send_changed`, solo ai client italiano)."""
    def deco(fn: Callable[[Any], dict[str, Any]]) -> Callable[[Any], dict[str, Any]]:
        """Mette `fn` nel registro."""
        return GMCP_PACKAGES.register(name, fn)

    return deco


def aggression_spare(fn: Callable[[Any, Any], bool]) -> Callable[[Any, Any], bool]:
    """Decoratore: registra una regola per cui un mob aggressivo risparmia un bersaglio."""
    return AGGRESSION_SPARES.add(fn)


TAKE_REFUSALS: Registry[str, Callable[[Any, Any, Any], str | None]] = Registry("take_refusal")
"""`fn(personaggio, oggetto, contenitore) -> chiave | None`: un'estensione rifiuta `take` (es. la materia prima del mercato); la chiave e' sotto `commands.actions.take.player`."""


def take_refusal(fn: Callable[[Any, Any, Any], str | None]) -> Callable[[Any, Any, Any], str | None]:
    """Decoratore: registra una ragione per cui un oggetto non si prende."""
    return TAKE_REFUSALS.add(fn)


AREA_INFOS: Registry[str, Callable[[Any], list[str] | None]] = Registry("area_info")
"""`fn(personaggio) -> righe | None`: un'estensione risponde a `area info` al posto della zona (la wild: "sei nella wilderness"); la prima risposta non nulla vince."""


def area_info(fn: Callable[[Any], list[str] | None]) -> Callable[[Any], list[str] | None]:
    """Decoratore: registra una risposta diversa di `area info` per certe stanze."""
    return AREA_INFOS.add(fn)
