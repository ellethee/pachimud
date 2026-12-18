"""`pachimud new`: crea i file YAML modello di un contenuto (mondo di partenza, zona, razza, classe, skill, oggetto, mob, stanza) nel posto giusto di una
cartella di contenuti, con i campi di default e quelli facoltativi commentati. Rifiuta id e vnum gia' usati in qualunque strato."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel
from pydantic_core import PydanticUndefined

from pachimud.config.paths import PACKAGED_DEFINITIONS
from pachimud.config.schema.pachimud import PachimudConfig

from .report import Index
from pachimud.character.race.schema.loader_race import LoaderRace
from pachimud.command.definitions import KINDS as COMMAND_KINDS

KINDS = ("world", "zone", "race", "class", "skill", "object", "mob", "room", "shop", "command")
_ID = re.compile(r"^[a-z][a-z0-9_]*$")
_ZONE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*$")


class ScaffoldError(Exception):
    """Una richiesta di `new` che non si puo' soddisfare (id o vnum gia' usato, file esistente, argomento mancante...)."""


@dataclass
class Plan:
    """Cosa fara' `new`: file nuovi, file esistenti a cui aggiunge una voce, testo da stampare."""

    files: dict[Path, str] = field(default_factory=dict)
    """File nuovi (esistono gia': solo con `--force`)."""
    edits: dict[Path, str] = field(default_factory=dict)
    """File esistenti con la nuova voce in coda: il testo intero."""
    stdout: str = ""
    notes: list[str] = field(default_factory=list)
    """Cosa resta da fare a mano dopo la creazione (stampato dopo i file scritti)."""

    @property
    def paths(self) -> list[Path]:
        """I file toccati."""
        return [*self.files, *self.edits]


def _q(value: Any) -> str:
    """Un valore scalare come lo scrive YAML (con le virgolette dove servono), su una riga."""
    return yaml.safe_dump(value, default_flow_style=True, width=10**6, allow_unicode=True).splitlines()[0]


def commented_fields(model: type[BaseModel], present: set[str]) -> str:
    """I campi di `model` che il modello non scrive, come righe commentate `# campo: default`."""
    lines = []
    for name, info in model.model_fields.items():
        if name in present:
            continue
        default = info.get_default(call_default_factory=True)
        shown = "<obbligatorio>" if default is PydanticUndefined else _q(default) if _plain(default) else "..."
        lines.append(f"# {name}: {shown}")
    return "\n".join(lines)


def _plain(value: Any) -> bool:
    """`value` si scrive in YAML con i tipi di base."""
    try:
        yaml.safe_dump(value)
        return True
    except yaml.YAMLError:
        return False


LANGUAGES = ("it", "en")
"""Le lingue dei cataloghi del progetto: `new` crea in ognuna il nome e la descrizione di una razza o di una classe."""


def _catalog(kind: str, ident: str, title: str, into: Path) -> dict[Path, str]:
    """I file `locales/<lingua>/<kind>_<id>.yaml` con le chiavi `<kind>.<id>.name` e `.description` che mostrano la razza o la classe."""
    text = f"{kind}:\n  {ident}:\n    name: {{name}}\n    description: {{description}}\n"
    return {
        into / "locales" / lang / f"{kind}_{ident}.yaml": text.format(name=_q(title), description=_q(f"TODO descrizione ({lang})"))
        for lang in LANGUAGES
    }


def _check_id(kind: str, ident: str, used: set[str], replace: bool = False) -> None:
    """L'id ha un formato valido e non e' gia' usato in nessuno strato (`replace`: si sta rifacendo il file di quell'id)."""
    if not (_ZONE_ID if kind == "zone" else _ID).match(ident):
        raise ScaffoldError(f"id '{ident}' non valido: {'lettere, cifre, - e _' if kind == 'zone' else 'minuscole, cifre e _, iniziando da una lettera'}")
    if ident in used and not replace:
        raise ScaffoldError(f"{kind} '{ident}' esiste gia' in uno strato di contenuti (con --force si rifa' il file di quell'id in --into)")


def _free(vnum: int, used: dict[int, str], what: str) -> None:
    """Il vnum non e' gia' usato."""
    if vnum in used:
        raise ScaffoldError(f"{what} {vnum} esiste gia' ({used[vnum]})")


def _vnum(ident: str) -> int:
    """L'argomento e' un vnum (un intero)."""
    try:
        return int(ident)
    except ValueError:
        raise ScaffoldError(f"'{ident}' non e' un vnum (serve un numero intero)") from None


def plan_new(
    kind: str,
    ident: str,
    into: Path,
    index: Index,
    *,
    zone: str | None = None,
    vnum: int | None = None,
    bottom: int | None = None,
    top: int | None = None,
    name: str | None = None,
    obj_type: str = "TRASH",
    force: bool = False,
    config: Path | None = None,
    start_room: int | None = None,
) -> Plan:
    """Prepara i file di `new <kind> <ident>` in `into`, controllando id e vnum su tutti gli strati (`index`); con `force` un id
    il cui file e' gia' in `into` si rifa'."""
    if kind not in KINDS:
        raise ScaffoldError(f"tipo '{kind}' sconosciuto: scegli tra {', '.join(KINDS)}")
    if kind == "world":
        return _world(ident, into, index, name, force, config, start_room)
    if kind == "zone":
        return _zone(ident, into, index, vnum, bottom, top, name, force)
    if kind in ("race", "class", "skill"):
        replace = force and (into / f"{kind}{'es' if kind == 'class' else 's'}" / f"{ident}.yaml").is_file()
        return {"race": _race, "class": _class, "skill": _skill}[kind](ident, into, index, name, replace)
    if kind == "shop":
        return Plan(stdout=_shop_snippet(_vnum(ident), index))
    if kind == "command":
        return _command(ident, into, index, obj_type)
    return _in_zone(kind, _vnum(ident), into, index, zone, name, obj_type)


# --- comando dichiarato in YAML ---------------------------------------------------------------------------------------


def _command(name: str, into: Path, index: Index, kind: str) -> Plan:
    """`commands/<nome>.yaml` con un comando dichiarato del tipo `kind` (`toggle`, `move`, `position`, `text`) e i suoi testi da tradurre
    in `locales/<lingua>/command_<nome>.yaml` (e `texts/<nome>.<lingua>.txt` per un `text`). Il gruppo e' il nome stesso."""

    kind = "toggle" if kind == "TRASH" else kind.lower()  # `--type` vale anche per gli oggetti: il suo default (TRASH) qui e' `toggle`
    if kind not in COMMAND_KINDS:
        raise ScaffoldError(f"tipo di comando '{kind}' sconosciuto: scegli tra {', '.join(COMMAND_KINDS)}")
    if kind == "skill":  # shortcut: nessun modello per `type: skill`; se ne servira' uno, scrivere anche la skill con `action:`
        raise ScaffoldError("un comando `type: skill` si scrive a mano insieme alla sua skill con `action:` (docs/estendere.md)")
    _check_id("command", name, index.commands)
    key = f"commands.{name}.{name}"
    body = {
        "toggle": f"    flag: {name}    # la preferenza del personaggio (`scope: server` per un attributo del server)\n"
                  f'    messages: {{"on": {key}.on, "off": {key}.off}}\n',
        "move": "    direction: north    # north, south, east, west, up, down\n",
        "position": "    position: SITTING    # la posizione che il comando fa assumere\n"
                    f"    messages: {{already: {key}.already, to_me: {key}.to_me, to_room: {key}.to_room}}\n",
        "text": f"    text: {name}    # il file texts/{name}.<lingua>.txt\n",
    }[kind]
    text = (f"commands:\n  {name}:\n    type: {kind}\n    group: {name}\n    group_description: TODO gruppo\n"
            f"    description: TODO descrizione\n{body}    min_position: DEAD    # facoltativi: aliases, lang_aliases, min_level, waits...\n")
    messages = {"toggle": ("on", "off"), "position": ("already", "to_me", "to_room")}.get(kind, ())
    files: dict[Path, str] = {into / "commands" / f"{name}.yaml": text}
    for lang in LANGUAGES:
        lines = [f"commands:\n  {name}:\n    {name}:\n      help:\n        usage: {name}\n        description: {_q(f'TODO descrizione ({lang})')}\n"]
        lines += [f"      {_q(m)}: {_q(f'TODO {m} ({lang})')}\n" for m in messages]
        files[into / "locales" / lang / f"command_{name}.yaml"] = "".join(lines)
        if kind == "text":
            files[into / "texts" / f"{name}.{lang}.txt"] = f"TODO testo ({lang})\n"
    return Plan(files=files, notes=[f"testi da scrivere in locales/<lingua>/command_{name}.yaml; gruppo, alias e posizione minima in commands/{name}.yaml (docs/estendere.md)"])


# --- zona -------------------------------------------------------------------------------------------------------------


def _zone(zone_id: str, into: Path, index: Index, vnum: int | None, bottom: int | None, top: int | None, name: str | None, force: bool) -> Plan:
    """Una cartella `zones/<id>/` con `zone.yaml` e i file minimi: una stanza di esempio e gli altri vuoti (con un esempio commentato)."""
    replace = force and (into / "zones" / zone_id / "zone.yaml").is_file()
    _check_id("zone", zone_id, set(index.zones.values()), replace)
    if vnum is None:
        raise ScaffoldError("la zona vuole --vnum (il vnum della zona, unico fra tutte le zone)")
    _free(vnum, {v: f"zona '{z}'" for v, z in index.zones.items() if not (replace and z == zone_id)}, "la zona")
    bottom = vnum * 100 if bottom is None else bottom
    top = bottom + 99 if top is None else top
    if top < bottom:
        raise ScaffoldError("--top deve essere maggiore o uguale a --bottom")
    for low, high, other in index.zone_ranges:
        if bottom <= high and low <= top and not (replace and other == zone_id):
            raise ScaffoldError(f"i vnum {bottom}-{top} si sovrappongono a quelli della zona '{other}' ({low}-{high})")
    folder = into / "zones" / zone_id
    title = name or zone_id.replace("_", " ").replace("-", " ").title()
    zone_yaml = f"""---
zone_id: {zone_id}
vnum: {vnum}
name: {_q(title)}
builder: TODO
description: ""
bottom_vnum: {bottom}
top_vnum: {top}
max_level: 10
lifespan_minutes: 30
reset_mode: ALWAYS  # ALWAYS, EMPTY o NEVER
climate: temperate  # temperate, desert o arctic
enabled: true
# prototypes_only: false   # true: solo mob e oggetti (niente stanze ne' reset)
# extends_zone: <vnum>     # estende una zona definita in un altro strato
"""
    rooms_yaml = f"""# Le stanze della zona: vnum tra {bottom} e {top}. Altre stanze nello stesso file, o in rooms_<area>.yaml.
rooms:
  - vnum: {bottom}
    name: Una stanza vuota
    description: |
      Descrivi qui la stanza.
    sector_type: INSIDE
    # climate: temperate  # temperate, desert o arctic; vuoto: eredita quello della zona
    # flags: []
    # exits:
    #   north:
    #     target_vnum: {bottom + 1}
    #     keywords: porta
    #     door_flag: NONE  # NONE, CLOSABLE, PICKPROOF...
"""
    mobs_yaml = f"""# I mob della zona (`pachimud new mob <vnum> --zone {zone_id}` ne aggiunge uno).
mobs: []
"""
    objects_yaml = f"""# Gli oggetti della zona (`pachimud new object <vnum> --zone {zone_id}` ne aggiunge uno).
objects: []
"""
    resets_yaml = f"""# I reset: dove compaiono mob e oggetti ogni volta che la zona si rinnova.
resets:
  mobs: []
  # - mob_vnum: <vnum>
  #   max_existing: 1
  #   room_vnum: {bottom}
  #   room_limit: 1
  objects: []
  doors: []
"""
    return Plan(
        files={
            folder / "zone.yaml": zone_yaml,
            folder / "rooms.yaml": rooms_yaml,
            folder / "mobs.yaml": mobs_yaml,
            folder / "objects.yaml": objects_yaml,
            folder / "resets.yaml": resets_yaml,
        }
    )


# --- mondo di partenza ------------------------------------------------------------------------------------------------

_WORLD_START = 3001
"""La `start_room` della configurazione che `new world` scrive quando non ce n'e' una."""


def _world(zone_id: str, into: Path, index: Index, name: str | None, force: bool, config: Path | None, start_room: int | None) -> Plan:
    """Una zona con tre stanze collegate, la prima alla `start_room` della configurazione; se `config` non esiste scrive anche quella,
    minima e con SQLite. Una configurazione che c'e' gia' non si tocca mai."""
    new_config = config is not None and not config.exists()
    start = _WORLD_START if new_config else start_room or PachimudConfig.model_fields["start_room"].default
    if start in index.rooms and not force:
        raise ScaffoldError(f"la stanza di partenza {start} esiste gia' ({index.rooms[start]}): il mondo c'e' gia', per un'altra zona usa `pachimud new zone`")
    bottom = start // 100 * 100
    vnum = start // 100
    while index.zones.get(vnum, zone_id) != zone_id:  # il primo vnum di zona libero da li' in su
        vnum += 1
    plan = _zone(zone_id, into, index, vnum, bottom, max(bottom + 99, start + 2), name, force)
    plan.files[into / "zones" / zone_id / "rooms.yaml"] = f"""# Le tre stanze di partenza: cambiale come vuoi. {start} e' la `start_room` di pachimud.yaml.
rooms:
  - vnum: {start}
    name: La piazza
    description: |
      Una piazza lastricata, con un vecchio pozzo di pietra nel mezzo e qualche
      panca consumata tutto intorno: e' da qui che questo mondo comincia.
      A nord si vede l'insegna di una locanda, che cigola piano nel vento.
      A est le case finiscono e parte un sentiero verso la campagna.
    sector_type: CITY
    exits:
      north:
        target_vnum: {start + 1}
      east:
        target_vnum: {start + 2}
  - vnum: {start + 1}
    name: La locanda
    description: |
      Una sala bassa e calda, con il soffitto annerito dal fumo e pochi tavoli
      di legno grezzo sistemati attorno a un grande camino acceso.
      Dalla cucina arriva un odore di pane e di zuppa di cipolle.
      La porta che da' sulla piazza e' alle tue spalle, verso sud.
    sector_type: INSIDE
    exits:
      south:
        target_vnum: {start}
  - vnum: {start + 2}
    name: Un sentiero
    description: |
      Un sentiero di terra battuta si allontana dal paese fra l'erba alta, con
      due solchi profondi lasciati negli anni dalle ruote dei carri.
      Si sentono i grilli e, piu' lontano, il rumore di un torrente.
      Verso ovest si vedono ancora i tetti e si torna alla piazza.
    sector_type: FIELD
    exits:
      west:
        target_vnum: {start}
"""
    cfg_flag = "" if config is None or config.name == "pachimud.yaml" else f" --cfg-path {config}"
    if new_config:
        assert config is not None
        definitions = os.path.relpath(into, config.parent)
        plan.files[config] = f"""# Configurazione minima, creata da `pachimud new world`. Le altre chiavi: docs/gestione-server.md.
server_name: PachiMud
definition_path: {_q(definitions)}
default_language: it
database_url: "sqlite+aiosqlite:///pachimud.db"  # per un server vero: PostgreSQL
start_room: {start}
extensions: [pachimud.packs.classic]  # classi, razze, skill e social di serie: tolto, il nucleo parte vuoto
host: 127.0.0.1  # solo questa macchina; 0.0.0.0 per accettare connessioni da fuori
port: 6000
"""
        plan.notes += [f"pachimud db init{cfg_flag}", f"pachimud serve{cfg_flag}", "telnet localhost 6000"]
    else:
        plan.notes.append(f"{config or 'la configurazione'} c'e' gia' e non l'ho toccata: controlla che `definition_path` o `extra_definition_paths` comprendano {into}")
    return plan


# --- razza, classe, skill -------------------------------------------------------------------------------------------------


def _race(race_id: str, into: Path, index: Index, name: str | None, replace: bool) -> Plan:
    """`races/<id>.yaml`: i punteggi di una razza media e le classi gia' definite (livello massimo 51)."""

    _check_id("race", race_id, index.races, replace)
    title = name or race_id.replace("_", " ").title()
    classes = "".join(f"  {cid}: 51\n" for cid in sorted(index.classes))
    text = f"""race_id: {race_id}
name: {_q(title)}
description: TODO
mob_only: false  # true: solo per i mob, non si sceglie alla creazione
who_name: {_q(title[:12])}
form:
  - HUMANOID
parts:
  - HUMANOID
stats:
  strength: 13
  dexterity: 13
  constitution: 13
  intelligence: 13
  wisdom: 13
  charisma: 0
max_stats:
  strength: 18
  dexterity: 18
  constitution: 18
  intelligence: 18
  wisdom: 18
  charisma: 18
extra_training_cap: 1
class_max_level:  # livello massimo per classe, 0 = non ammessa
{classes}default_language: common
# Campi facoltativi:
{commented_fields(LoaderRace, {'race_id', 'name', 'description', 'mob_only', 'who_name', 'form', 'parts', 'stats', 'max_stats', 'extra_training_cap', 'class_max_level', 'default_language'})}
"""
    files = {into / "races" / f"{race_id}.yaml": text, **_catalog("race", race_id, title, into)}
    return Plan(files=files, notes=[f"descrizioni da scrivere in locales/<lingua>/race_{race_id}.yaml; le classi create dopo vanno aggiunte a class_max_level"])


def _class(class_id: str, into: Path, index: Index, name: str | None, replace: bool) -> Plan:
    """`classes/<id>.yaml`: `extends: warrior` (tabelle di esperienza, thac0, tiri salvezza, punti ferita e titoli ereditati) e solo i
    campi propri: indice, nomi, capacita' (`abilities`) e ordine di lancio."""
    _check_id("class", class_id, index.classes, replace)
    used = {int(m) for p in (PACKAGED_DEFINITIONS / "classes").glob("*.yaml") for m in re.findall(r"^index:\s*(\d+)", p.read_text(encoding="utf-8"), re.M)}
    next_index = max(used, default=-1) + 1
    title = name or class_id.replace("_", " ").title()
    abbreviation = _free_abbreviation(title, index.abbreviations)
    text = f"""# Una classe nuova in poche righe: `extends: warrior` eredita esperienza, thac0, tiri salvezza, punti ferita e titoli dal guerriero;
# qui si scrive solo cio' che cambia (un campo scritto sostituisce quello ereditato; `+abilities`/`-abilities` aggiungono o tolgono).
class_id: {class_id}
extends: warrior
index: {next_index}  # il bit multiclasse e' 1 << index: deve essere unico
name: {_q(title)}
abbreviation: {_q(abbreviation)}
description: TODO
# Capacita' ereditate dal guerriero: bash kick rescue disarm bellow panic_flee. Altre: backstab doorbash feign berserk springleap quivering
# heroic blessing layhands warcry carve memorize (docs/estendere.md).
# +abilities: [memorize]
# -abilities: [bellow]
# cast_order: 9    # chi decide il livello di lancio se si hanno piu' classi (0 = mago ... 11 = monaco)
# mana: {{base: 100, per_level: 3, level_divisor: 1}}
"""
    files = {into / "classes" / f"{class_id}.yaml": text, **_catalog("class", class_id, title, into)}
    notes = [
        f"la classe non e' ammessa a nessuna razza finche' non la aggiungi a class_max_level delle razze (es. `{class_id}: 51`) o non scrivi `races: {{\"*\": 51}}` nella classe stessa",
        f"descrizioni da scrivere in locales/<lingua>/class_{class_id}.yaml; le skill che impara: `skills: {{<id skill>: <livello>}}` nella classe o `levels: {{{class_id}: <livello>}}` nei file di skills/",
    ]
    return Plan(files=files, notes=notes)


def _free_abbreviation(title: str, used: set[str]) -> str:
    """Una sigla di due lettere del nome che nessuna classe usa (la prima lettera piu' una delle altre; poi lettera e cifra)."""
    letters = [c for c in title if c.isalpha()] or ["X"]
    first = letters[0].upper()
    candidates = [first + c.lower() for c in letters[1:]] + [first + str(n) for n in range(10)]
    return next((c for c in candidates if c.lower() not in used), first + "X")


def _skill(skill_id: str, into: Path, index: Index, name: str | None, replace: bool) -> Plan:
    """`skills/<id>.yaml`: un incantesimo di danno con i testi italiani e inglesi da riempire (`messages:`)."""
    _check_id("skill", skill_id, index.skills, replace)
    title = name or skill_id.replace("_", " ")
    cls = "mage" if "mage" in index.classes else next(iter(sorted(index.classes)), "mage")
    texts = {
        "hit.you": ("Colpisci {target}.", "You hit {target}."),
        "hit.victim": ("{player} ti colpisce.", "{player} hits you."),
        "hit.room": ("{player} colpisce {target}.", "{player} hits {target}."),
        "miss.you": ("Non riesci a colpire {target}.", "You fail to hit {target}."),
        "miss.victim": ("{player} ti manca.", "{player} misses you."),
        "miss.room": ("{player} manca {target}.", "{player} misses {target}."),
    }
    messages = "".join(f"  {key}:\n    it: {_q(it)}\n    en: {_q(en)}\n" for key, (it, en) in texts.items())
    text = f"""# Incantesimo: i testi stanno qui, per lingua (`messages`), e si usano come `skill:{skill_id}.<chiave>`.
skill_id: {skill_id}
kind: spell  # spell o skill
name: {_q(title)}
description: TODO
element: energy  # fire, elec, cold, energy, acid, poison, blunt, pierce, slash
levels:  # livello minimo per classe
  {cls}: 10
mana: 10
beats: 12
min_position: STANDING
targets:
  - CHAR_ROOM
  - FIGHT_VICT
violent: true
fail: 10
# saving: spell  # para, rod, petri, breath, spell
effects:  # damage, heal, affect, restore, summon, charm, poison, remove_affect, object_flag(s), cure_poison
  - type: damage
    amount: dice(level, 4)
# handler: pacchetto.modulo:funzione  # per cio' che i dati non descrivono
messages:
{messages}"""
    return Plan(files={into / "skills" / f"{skill_id}.yaml": text})


# --- oggetto, mob, stanza (in una zona) ----------------------------------------------------------------------------------


_OBJECT_EXTRA = {
    "WEAPON": "dice_count: 1\ndie_size: 4\nweapon_type: 3",
    "ARMOR": "armor_class: 1",
    "FOOD": "hours: 6",
    "DRINKCON": "capacity: 10\nunits: 10\nliquid: water",
    "LIGHT": "hours: 100",
    "CONTAINER": "max_weight: 20",
    "KEY": "key_type: 0",
}


def _entry(kind: str, vnum: int, index: Index, name: str | None, obj_type: str) -> str:
    """Il blocco YAML (una voce di elenco, senza indentazione) di un oggetto, un mob o una stanza."""
    title = name or f"{kind} {vnum}"
    if kind == "object":
        extra = _OBJECT_EXTRA.get(obj_type.upper(), "")
        body = f"""vnum: {vnum}
keywords: {_q(title.lower())}
short_description: {_q(title)}
long_description: {_q(f"{title[:1].upper()}{title[1:]} e' qui.")}
object_type: {obj_type.upper()}
weight: 1
cost: 0
wear_flags:
  - TAKE
"""
        return body + (extra + "\n" if extra else "")
    if kind == "mob":
        race = "human" if "human" in index.races else next(iter(sorted(index.races)), "human")
        return f"""vnum: {vnum}
keywords: {_q(title.lower())}
short_description: {_q(title)}
long_description: {_q(f"{title[:1].upper()}{title[1:]} e' qui.")}
detailed_description: Non c'e' nulla di speciale in lui.
level: 1
thac0: 20
armor_class: 10
hp_dice: 1d8+10
damage_dice: 1d4+0
race_id: {race}
sex: NEUTRAL
# flags: [sentinel]
# shop: {{produces: [], trades: [], room: <vnum>}}   # `pachimud new shop {vnum}` ne stampa uno completo
"""
    return f"""vnum: {vnum}
name: {_q(f"{title[:1].upper()}{title[1:]}")}
description: |
  Descrivi qui la stanza.
sector_type: INSIDE
# climate: temperate  # temperate, desert o arctic; vuoto: eredita quello della zona
"""


def _in_zone(kind: str, vnum: int, into: Path, index: Index, zone: str | None, name: str | None, obj_type: str) -> Plan:
    """Aggiunge un oggetto, un mob o una stanza in coda al file della zona `zone` in `into`."""
    if not zone:
        raise ScaffoldError(f"{kind} {vnum}: serve --zone <id della zona> (la cartella zones/<id>/ in --into)")
    folder = into / "zones" / zone
    zone_file = folder / "zone.yaml"
    if not zone_file.is_file():
        raise ScaffoldError(f"la zona '{zone}' non e' in {into}/zones/: crea la zona con `pachimud new zone` o scegli un altro --into")
    zdata = yaml.safe_load(zone_file.read_text(encoding="utf-8")) or {}
    low, high = zdata.get("bottom_vnum", 0), zdata.get("top_vnum", -1)
    used = {"object": index.objects, "mob": index.mobs, "room": index.rooms}[kind]
    _free(vnum, used, {"object": "l'oggetto", "mob": "il mob", "room": "la stanza"}[kind])
    if kind == "room" and not low <= vnum <= high:
        raise ScaffoldError(f"la stanza {vnum} e' fuori dai vnum della zona '{zone}' ({low}-{high})")
    stem, key = {"object": ("objects", "objects"), "mob": ("mobs", "mobs"), "room": ("rooms", "rooms")}[kind]
    target = folder / f"{stem}.yaml"
    block = _entry(kind, vnum, index, name, obj_type)
    text = target.read_text(encoding="utf-8") if target.is_file() else f"{key}: []\n"
    match = list(re.finditer(r"^(\s*)- vnum:", text, re.M))
    indent = match[-1].group(1) if match else "  "
    new_text = _append(text, key, indent, block)
    parsed = yaml.safe_load(new_text) or {}
    if vnum not in {e.get("vnum") for e in (parsed.get(key) or []) if isinstance(e, dict)}:
        raise ScaffoldError(f"non riesco ad aggiungere in coda a {target}: la voce '{key}' non e' l'ultima del file; aggiungila a mano")
    return Plan(edits={target: new_text}) if target.is_file() else Plan(files={target: new_text})


def _append(text: str, key: str, indent: str, block: str) -> str:
    """Il testo con la nuova voce in coda all'elenco `key` (un `key: []` vuoto diventa un elenco)."""
    text = re.sub(rf"^{key}:\s*\[\]\s*$", f"{key}:", text, count=1, flags=re.M)
    if not text.endswith("\n"):
        text += "\n"
    lines = block.rstrip("\n").splitlines()
    out = [f"{indent}- {lines[0]}", *(f"{indent}  {line}" if line else "" for line in lines[1:])]
    return text + "\n".join(out) + "\n"


def _shop_snippet(mob_vnum: int, index: Index) -> str:
    """Il blocco `shop:` da incollare nel mob `mob_vnum` (non scrive nulla: un negozio e' un campo del mob)."""
    note = "" if mob_vnum in index.mobs else f"# Attenzione: il mob {mob_vnum} non esiste ancora.\n"
    return f"""{note}# Incolla sotto il mob {mob_vnum} (stessa indentazione degli altri campi):
shop:
  produces: []          # vnum degli oggetti sempre in vendita (al massimo 5)
  trades: [WEAPON]      # tipi di oggetto che compra (al massimo 5)
  profit_buy: 1.2       # moltiplicatore del costo per chi compra
  profit_sell: 0.4      # moltiplicatore del costo per chi vende
  room: null            # vnum della stanza del negozio (null: ovunque)
  open1: 7              # orari di gioco (0-23); close1 28 = sempre aperto
  close1: 21
  # open2: 0
  # close2: 0
  # no_money_reaction: puke   # puke, grin o none
  # attacked_reaction: warn   # warn, insult o none
  # messages: {{}}            # testi propri per lingua
  # handler: pacchetto.modulo:funzione
"""


def apply_plan(plan: Plan, force: bool = False) -> list[Path]:
    """Scrive i file del piano; un file nuovo che esiste gia' si sostituisce solo con `force`. Ritorna i file toccati."""
    for path in plan.files:
        if path.exists() and not force:
            raise ScaffoldError(f"{path} esiste gia': --force per sostituirlo")
    for path, text in plan.files.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    for path, text in plan.edits.items():
        path.write_text(text, encoding="utf-8")
    return plan.paths
