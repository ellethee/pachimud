from __future__ import annotations

import asyncio
import copy
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from logging import getLogger
from typing import TYPE_CHECKING, Any, ClassVar, Self

from pachimud.account.models import Account
from pachimud.character.classes.base_class import BaseClass
from pachimud.character.creation import (
    assign_stats,
    body_for,
    class_title,
    mana_limit,
    move_limit,
    start_hit_points,
    starting_skills,
)
from pachimud.character.enums import Position
from pachimud.character.ext_state import ExtStates
from pachimud.character.models import PlayerCharacter
from pachimud.character.race.base_race import BaseRace
from pachimud.character.schema.stats import Stats
from pachimud.common.helpers.stats_helper import generate_stats
from pachimud.object.enums import ObjectWearPosition
from pachimud.object.object import Object
from pachimud.zone.room.room import VOID_ROOM_ID

from .creature import Creature
from .enums import Sex
from pachimud.server.instance import get_server
from pachimud.server.metrics import METRICS

if TYPE_CHECKING:
    # from pachimud.account import Account
    from pachimud.server.player import Player
    from pachimud.zone.room.room import Room


STAT_NAMES = (
    "strength",
    "dexterity",
    "constitution",
    "intelligence",
    "wisdom",
    "charisma",
)

log = getLogger(__name__)

MAX_COUNTER = 2**31 - 1
"""Il massimo di una colonna intera del database (`INTEGER` di PostgreSQL, 32 bit): oltre, il salvataggio del personaggio fallisce.
Lo stesso tetto vale per monete, banca ed esperienza."""
_CAPPED = frozenset({"gold", "bank_gold", "experience", "quest_points"})
"""Monete, banca, esperienza e punti quest: restano tra 0 e `MAX_COUNTER` (`Character.__setattr__`)."""


def cap_counter(value: int, what: str, who: str) -> int:
    """`value` riportato tra 0 e `MAX_COUNTER`; se lo taglia lo scrive nel log (un guadagno fuori misura e' un errore da trovare)."""
    capped = max(0, min(MAX_COUNTER, value))
    if capped != value:
        log.warning("%s di %s: %s fuori da 0..%d, diventa %d", what, who, value, MAX_COUNTER, capped)
    return capped


_PERSISTED_COLLECTIONS = (
    "class_levels",
    "known_skill_ids",
    "skill_percentages",
    "preferences",
    "affects",
    "affect_mods",
    "spellbook",
    "aliases",
    "active_quest_ids",
    "completed_quest_ids",
    "quest_progress",
    "quests",
    "missions",
    "personal_mounts",
    "trigger_vars",
    "layout",
)


@dataclass
class Character(Creature):
    """Un personaggio giocatore: aggiunge a `Creature` account, statistiche, abilita', quest e salvataggio."""

    db_model: ClassVar[type[PlayerCharacter]] = PlayerCharacter  # type: ignore
    # `inventory` su DB e' JSON: in lettura lo riempie `load_inventory` (il valore grezzo non va nella lista di Object)
    field_converters: ClassVar[dict] = {"inventory": lambda raw: [], "safe_box": lambda raw: None if raw is None else []}
    field_unconverters: ClassVar[dict] = {
        "inventory": lambda char, row, value: char.inventory_to_json(),
        "safe_box": lambda char, row, value: char.safe_box_to_json(),
    }

    account_id: int = 0
    name: str = ""
    current_stats: Stats = field(default_factory=Stats)
    """Stat correnti (perm + bonus razza/classe, capped) — mai persistite: nessuna
    colonna corrispondente su `PlayerCharacter`. Si ricalcolano da `strength`/
    `dexterity`/..., come `char_get_curr_stat` in ROM
    (`chars.c:475-489`), non uno snapshot salvato una tantum."""
    known_skill_ids: list[str] = field(default_factory=list)
    """Ids of `etemud.content.models.Skill` entries this character has
    learned (via `learn`/`impara`), resolved against `ServerState.
    skill_registry` — like `class_id`/`race_id`, not a foreign key:
    skills are static YAML content, not database rows."""
    practices: int = 0
    """Punti pratica accumulati, spendibili con `pratica`/`practice` per
    alzare la percentuale di riuscita di un'abilità conosciuta
    (`skill_percentages`). Guadagnati a ogni livello via
    `class_tables.practices_per_level()`."""
    skill_percentages: dict[str, int] = field(default_factory=dict)
    """Percentuale di riuscita (0-100) per id di `Skill` conosciuta, più
    la chiave sintetica `"backstab"` per il Ladro (non è un `Skill` di
    contenuto, è un comando dedicato — vedi `etemud.server.commands.
    cmd_backstab`). Una skill assente da questo dict ha percentuale 0
    (appena imparata, mai praticata)."""
    preferences: list[str] = field(default_factory=list)
    """Names of the `PRF_*` toggles currently switched on (`etemud.server.preferences.
    PREFERENCES`) — tbaMUD's `PRF_FLAGS(ch)` bitvector, one string per set bit, same shape as
    `known_skill_ids`. Channel opt-outs are stored as their `no*` name (`notell`, `noshout`, ...),
    like tbaMUD's own `PRF_NOTELL`/`PRF_NOSHOUT`/..."""
    hunger: int = 24
    thirst: int = 24
    full: int = 100
    drunk: int = 0
    """`GET_COND(ch, HUNGER/THIRST/DRUNK)` (`src/structs.h:493-495`, `etemud.server.conditions`):
    `hunger`/`thirst` start full at 24 and fall one point per regen tick, `drunk` starts sober at 0.
    `-1` means the condition never changes."""
    speaks: str = "common"
    """Lingua parlata: quella della razza alla creazione."""
    poison_ticks: int = 0
    """Remaining ticks of poison (`AFF_POISON` duration): 2 damage and quartered regen per tick."""
    wimpy_level: int = 0
    """HP threshold (0-500, `wimpy`/`impaurisciti`) below which the
    character auto-flees a fight instead of taking the next hit —
    `GET_WIMP_LEV` (`src/prefedit.c`, `MAX(0, MIN(number, 500))`); tbaMUD
    exposes it through a preferences menu rather than a direct command,
    simplified here to a single `cmd_wimpy`. `0` (the default) disables
    it, matching tbaMUD's own "0 = off" convention — see
    `etemud.server.combat._player_attempts_wimpy_flee`."""
    is_player_killer: bool = False
    """`PLR_KILLER` (`src/fight.c`'s `check_killer()`): set the first
    time this character initiates a fight against another player
    (`cmd_attack`, targeting a `PlayerCharacter` rather than a
    mob) — a minimal, hardcoded stand-in for tbaMUD's
    `CONFIG_PK_SETTING == CONFIG_PK_LIMITED` mode (etemud has no
    server-config system to make PK "off"/"limited"/"unlimited"
    switchable). Attacking an already-flagged killer never flags the
    attacker in turn, same as the original — killing a known killer is
    "fair game". `PLR_THIEF` (tbaMUD's other `check_killer`-exempt
    flag, set by stealing from a player) is not ported: etemud's
    `cmd_steal` only ever targets mobs, so nothing could set it."""
    title: str = ""
    aliases: dict[str, str] = field(default_factory=dict)
    """Gli alias `0`-`9` del giocatore: numero -> comando."""
    prompt: str = ""
    """Il prompt scelto con `prompt` (vuoto: quello predefinito)."""
    """`GET_TITLE` (`do_title`, `src/act.other.c`): a free-text suffix shown after the
    character's name in `who`/`score`, e.g. "Aldric the Brave". Empty string (not `None`,
    matching tbaMUD's own `""` default) means no title set. `PLR_NOTITLE`/the `(`/`)`-forbidding
    validation live in `etemud.server.commands.cmd_title`, not here."""
    description: str = ""
    """Testo che vede chi guarda il personaggio; lo scrive il giocatore dal menu di login."""
    active_quest_ids: list[str] = field(default_factory=list)
    """Ids of `content/quests/*.yaml` `Quest` entries currently accepted but not finished —
    `quest.c`'s per-character quest state, kept here rather than a join table for the same
    reason as `known_skill_ids`: a handful of ids, read/written whole, never queried in SQL."""
    completed_quest_ids: list[str] = field(default_factory=list)
    """Ids of `Quest` entries already finished — `quest history` (`quest_hist()`), and checked
    by `cmd_quest`'s "list" so an already-done quest isn't offered again."""
    quest_progress: dict[str, int] = field(default_factory=dict)
    """`active_quest_ids` entry -> kills toward that quest's `Quest.quantity` so far. Cleared
    of an id the moment that quest is completed or abandoned."""
    # `inventory`/`equipped` stanno in `Creature`; su DB sono la colonna JSON `PlayerCharacter.inventory`
    # (formato delle voci: vedi li'), riempita da `load_inventory` dopo il caricamento.
    quest_points: int = 0
    """`GET_QUESTPOINTS` — the running total of every completed quest's `Quest.
    quest_points_reward`, shown by `score`."""
    bank_gold: int = 0
    """`GET_BANK_GOLD` (`SPECIAL(bank)`, `src/spec_procs.c`) — gold deposited at a banker mob
    (`MobPrototype.is_banker`), separate from carried `gold`: safe from `spawn_player_corpse`'s
    on-death gold wipe, exactly like a real tbaMUD bank balance. See `etemud.server.commands.
    cmd_balance`/`cmd_deposit`/`cmd_withdraw`."""
    kept_items: list[dict] = field(default_factory=list)
    """Voci di inventario/cassetta non ricreabili (vnum o posizione sconosciuti): si tengono e si risalvano, mai scartate."""
    safe_box: list[Object] | None = None
    """La cassetta di sicurezza della banca: `None` se non ce l'ha, altrimenti gli oggetti custoditi (vedi `PlayerCharacter.safe_box`)."""
    transfer_day: str = ""
    """Giorno reale (UTC, `AAAA-MM-GG`) dell'ultimo accredito bancario (vedi `PlayerCharacter.transfer_day`)."""
    transfer_count: int = 0
    """Accrediti fatti in `transfer_day`."""
    rented_at: datetime | None = None
    """Quando ha lasciato il gioco con `rent`/`forcerent` (vedi `PlayerCharacter.rented_at`); `None`: non e' in pensione."""
    rent_cost: int = 0
    """Monete al giorno della custodia dell'equipaggiamento."""
    quests: dict[str, Any] = field(default_factory=dict)
    """Quest di zona in corso e completate (vedi `PlayerCharacter.quests`)."""
    missions: dict[str, Any] = field(default_factory=dict)
    """Punti, statistiche e missione in corso degli assegnatari (vedi `PlayerCharacter.missions`)."""
    trigger_vars: dict[str, str] = field(default_factory=dict)
    """Variabili persistenti dei trigger (`mpsetvar`, condizione `pvar`; vedi `PlayerCharacter.trigger_vars`)."""
    layout: dict[str, Any] = field(default_factory=dict)
    """`Config.Layout` del client grafico italiano (`interfaccia`, `profilo`, `chiave_univoca`; vedi `PlayerCharacter.layout`)."""
    ext: ExtStates = field(default_factory=ExtStates, repr=False, compare=False)
    """Stato per personaggio delle estensioni attive, `ch.ext["nome"]` (tabella `ext_<nome>`, `hooks.character_state`): caricato col personaggio e salvato solo se cambia."""
    personal_mounts: dict[str, Any] = field(default_factory=dict)
    """Le cavalcature personali (vedi `PlayerCharacter.personal_mounts`)."""
    active_mount: Any = field(default=None, repr=False)
    """Il mob della cavalcatura personale in circolazione (solo in memoria)."""
    hometown: int | None = None
    """Stanza a cui riporta `word of recall` (vedi `PlayerCharacter.hometown`); `None`: la stanza iniziale."""
    clan_id: str | None = field(default=None, repr=False, compare=False)
    """Sigla del clan (`Clan.tag`), caricata all'ingresso in gioco: non e' una colonna, la verita' sta in `clan_member`."""
    clan_social: int | None = field(default=None, repr=False, compare=False)
    """Livello sociale nel clan (1..10)."""
    clan_military: int | None = field(default=None, repr=False, compare=False)
    """Livello militare nel clan (1..10; 1 e 2 sono il Cerchio di Guerra)."""
    clan_title: str = field(default="", repr=False, compare=False)
    """Titolo di clan del livello sociale (sostituisce il titolo nel `chi`)."""
    clan_captain: bool = field(default=False, repr=False, compare=False)
    played_seconds: int = 0
    """Secondi giocati fino all'ultimo salvataggio; per il totale con la sessione in corso vedi `played`."""
    session_start: float = field(default_factory=time.monotonic, repr=False, compare=False)
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    last_played_at: datetime | None = None

    # account: Account
    current_room: Room | None = None
    """Not populated by `Syncable.load_from_db_and_create` (it isn't in
    `eager_load`) — stays `None` until something loads it explicitly.
    Materializing this as a domain `Room` (not the ORM row) is a
    separate, not yet designed piece."""

    race: BaseRace | None = None
    player_class: BaseClass | None = None
    """La classe principale (`class_id`)."""
    class_defs: dict[str, BaseClass] = field(default_factory=dict, repr=False, compare=False)
    """Le classi di `class_levels`, per id (nome, abbreviazione, tabella dell'esperienza)."""

    dirty: bool = field(default=True, repr=False, compare=False)
    """Modificato dall'ultimo salvataggio: lo imposta `__setattr__`, lo azzera `save_if_dirty`.
    Parte `True` perché un character appena creato non è ancora su DB."""
    _save_lock: asyncio.Lock = field(default_factory=asyncio.Lock, init=False, repr=False, compare=False)
    """Un salvataggio alla volta per personaggio (periodico, `save`, logout e arresto possono incrociarsi)."""
    _linked: list[Character] = field(default_factory=list, init=False, repr=False, compare=False)
    """Personaggi con cui si e' scambiato qualcosa (`link_for_save`) e che non sono ancora stati salvati insieme a questo."""

    def __setattr__(self, name: str, value: object) -> None:
        if name in _CAPPED and not 0 <= value <= MAX_COUNTER:  # type: ignore[operator]  # il solo punto da cui passa ogni guadagno o perdita
            value = cap_counter(value, name, getattr(self, "name", "?"))  # type: ignore[arg-type]
        super().__setattr__(name, value)
        # le modifiche in place delle collezioni salvate non passano di qui: le vede `save_if_dirty` confrontando
        # lo stato di `_PERSISTED_COLLECTIONS` con quello dell'ultimo salvataggio; `id` lo assegna il salvataggio stesso
        if name not in ("dirty", "_saved_collections", "id", "_linked"):
            super().__setattr__("dirty", True)

    @property
    def played(self) -> int:
        """Secondi giocati in tutto, sessione in corso compresa."""
        return self.played_seconds + int(time.monotonic() - self.session_start)

    def close_session(self) -> None:
        """Somma la sessione in corso al tempo giocato (al logout) e ne apre una nuova."""
        self.played_seconds = self.played
        self.session_start = time.monotonic()

    def _collections_state(self) -> tuple:
        """Copia delle collezioni salvate su DB che si modificano in place (liste/dict di str e int), piu' l'inventario."""
        return (
            *(copy.deepcopy(getattr(self, name)) for name in _PERSISTED_COLLECTIONS),
            self.inventory_to_json(),
            self.safe_box_to_json(),
        )

    def inventory_to_json(self) -> list[dict]:
        """Inventario e oggetti indossati per la colonna JSON: questi ultimi con `worn` = nome della posizione."""
        return (
            [o.to_json() for o in self.inventory]
            + [{**o.to_json(), "worn": pos.name} for pos, o in self.equipped.items()]
            + [e for e in self.kept_items if "safe" not in e]
        )

    def safe_box_to_json(self) -> list[dict] | None:
        """La cassetta di sicurezza per la colonna JSON (`None`: non ce l'ha)."""
        if self.safe_box is None:
            return None
        return [o.to_json() for o in self.safe_box] + [e["safe"] for e in self.kept_items if "safe" in e]

    def _objects_from_json(
        self, data: list[dict] | None, unknown: list[dict] | None = None
    ) -> list[tuple[Object, dict]]:
        """Le istanze delle voci di `inventory_to_json`, con la voce; le voci non ricreabili (vnum sconosciuto) vanno in
        `unknown` se dato (da risalvare), altrimenti sono saltate."""

        manager = get_server().object_manager

        def new_instance(vnum: int) -> Object:
            """Istanza dal prototipo, fuori dal registro di `object_manager`: quello e' dei reset di zona e non si svuota."""
            if (proto := manager.objects_protos.get(vnum)) is None:
                raise ValueError(f"vnum {vnum} sconosciuto")
            obj = Object.from_proto(proto)
            obj.instance_id = manager.get_next_instance_id()
            return obj

        found: list[tuple[Object, dict]] = []
        for entry in data or []:
            try:
                found.append((Object.from_json(entry, new_instance), entry))
            except (ValueError, KeyError):
                log.warning("Oggetto %s di %s non valido: conservato.", entry.get("vnum"), self.name)
                if unknown is not None:
                    unknown.append(entry)
        return found

    def load_inventory(self, data: list[dict] | None) -> None:
        """Riempie inventario ed equipaggiamento da `inventory_to_json`; salta gli oggetti il cui vnum non esiste piu'."""
        self.kept_items = [e for e in self.kept_items if "safe" in e]
        for obj, entry in self._objects_from_json(data, self.kept_items):
            try:
                worn = ObjectWearPosition[entry["worn"]] if entry.get("worn") else None
            except KeyError:
                log.warning("Posizione %s di %s non valida: oggetto conservato.", entry.get("worn"), self.name)
                self.kept_items.append(entry)
                continue
            if worn is None:
                self.inventory.append(obj)
            else:
                self.equipped[worn] = obj

    def load_safe_box(self, data: list[dict] | None) -> None:
        """Riempie la cassetta di sicurezza da `safe_box_to_json` (`None`: non ce l'ha)."""
        unknown: list[dict] = []
        self.safe_box = None if data is None else [obj for obj, _ in self._objects_from_json(data, unknown)]
        self.kept_items = [e for e in self.kept_items if "safe" not in e] + [{"safe": e} for e in unknown]

    def reset_for_login(self) -> None:
        """Al login si e' sempre in piedi e un sonno magico residuo (che bloccherebbe `wake`)
        e' finito."""
        self.affects.pop("SLEEP", None)
        self.position = Position.STANDING

    @classmethod
    async def load_from_db_and_create(cls, *whereclause, post_hook=None) -> Self | None:
        """Come `Syncable.load_from_db_and_create`, poi carica anche l'inventario."""

        async def hook(row, instance) -> None:
            instance.load_inventory(row.inventory)
            instance.load_safe_box(row.safe_box)
            instance.reset_for_login()
            await instance.ext.load(instance.id)
            if post_hook:
                await post_hook(row, instance)

        return await super().load_from_db_and_create(*whereclause, post_hook=hook)

    @classmethod
    def create(
        cls,
        name: str,
        account: Account,
        race: BaseRace,
        player_classes: list[BaseClass],
        sex: Sex,
        player: Player,
        attrs_priority: list[str] | None = None,
    ) -> Self:
        """Un personaggio nuovo con una o piu' classi (multiclasse, tutte al livello 1)."""
        if not name:
            raise ValueError("Character name cannot be empty.")
        if not account:
            raise ValueError("Account cannot be None.")
        if not race:
            raise ValueError("Race cannot be None.")
        if not player_classes:
            raise ValueError("Player class cannot be None.")
        classes = {c.class_id: c for c in player_classes}
        character = cls(
            name=name,
            account_id=account.id,
            race_id=race.race_id,
            class_id=player_classes[0].class_id,
            class_levels=dict.fromkeys(classes, 1),
            sex=sex,
            current_room_vnum=race.start_room or VOID_ROOM_ID,
            player=player,
        )
        stats = assign_stats(generate_stats(), attrs_priority or player_classes[0].attrs_priority, race)
        for stat_name, value in stats.items():
            setattr(character, stat_name, value)
            setattr(character.current_stats, stat_name, value)
        character.hit_points_max = character.hit_points_current = start_hit_points(player_classes, race)
        character.mana_max = character.mana_current = mana_limit(
            character.class_levels, classes, character.intelligence
        )
        character.move_max = character.move_current = move_limit(character.constitution, race, player_classes)
        if body := body_for(race, sex):
            character.height, character.weight = body
        from pachimud.character.speech import starting_language  # in funzione: rompe un ciclo di import

        starting_language(character, race.default_language)
        character.skill_percentages.update(starting_skills(race, player_classes))
        character.gold, character.experience = 150, 1  # in partenza: 150 monete e 1 punto esperienza
        # `advance_level` per ogni classe, prima di tirare i punteggi (saggezza ancora a 0: bonus 0, quindi 2 sessioni
        # in tutto per una classe; senza, un personaggio nuovo non potrebbe praticare nulla fino al livello 2).
        n = len(classes)
        character.practices = n * max(1, (2 + n - 1) // n)
        character.title = (
            f"the {race.name} {class_title(classes, character.class_levels, sex)}"
        )
        starts = [c.start_alignment for c in player_classes if c.start_alignment is not None]
        if starts:
            character.alignment = max(starts)
        character.ensure_body(race, classes)
        return character

    @classmethod
    async def fetch_by_id(cls, character_id: int) -> Self | None:
        self = await cls.load_from_db_and_create(cls.db_model.id == character_id)
        return self

    @classmethod
    async def fetch_by_name(cls, character_name: str) -> Self | None:
        self = await cls.load_from_db_and_create(cls.db_model.name == character_name)
        return self

    def link_for_save(self, other: Character) -> None:
        """Chiamata da chi sposta oggetti o monete fra due giocatori (`give`, mercato, sfida): finche' non sono salvati insieme,
        ogni salvataggio dell'uno scrive anche l'altro nella stessa transazione, cosi' dopo un crash l'oggetto o l'oro sono
        in un posto solo (tutti e due prima del passaggio, o tutti e due dopo), mai in due e mai in nessuno."""
        if other is not self and not any(c is other for c in self._linked):
            self._linked.append(other)
            other._linked.append(self)

    def _save_group(self) -> list[Character]:
        """`self` e i personaggi legati a lui, anche indirettamente (A ha dato a B, B a C), in un ordine fisso (quello dei lock)."""
        group: list[Character] = [self]
        todo: list[Character] = [self]
        while todo:
            for other in todo.pop()._linked:
                if not any(c is other for c in group):
                    group.append(other)
                    todo.append(other)
        return sorted(group, key=id)

    @asynccontextmanager
    async def _locked_group(self) -> AsyncIterator[list[Character]]:
        """Prende il lock di salvataggio di tutto il gruppo, sempre nello stesso ordine (niente deadlock). Se mentre aspettava si e'
        aggiunto qualcuno al gruppo (un altro `give`), rilascia e ricomincia: un'istantanea non esce mai senza il suo partner."""
        while True:
            held: list[Character] = []
            try:
                for c in self._save_group():
                    await c._save_lock.acquire()
                    held.append(c)
                group = self._save_group()
                if all(any(c is h for h in held) for c in group):
                    yield group
                    return
            finally:
                for c in held:
                    c._save_lock.release()

    async def save_to_db(self) -> bool:
        """Salva la riga del personaggio e gli stati delle estensioni cambiati in una sola transazione: tutto o niente (un errore o un
        crash a meta' non lasciano, per esempio, l'oggetto sacrificato tolto senza le rune avute in cambio). Se ha scambiato oggetti o
        monete con altri giocatori non ancora salvati (`link_for_save`) salva tutti insieme, nella stessa transazione."""
        try:
            async with self._locked_group() as group:
                if len(group) == 1:
                    async with get_server().get_session() as session:
                        captured: dict[str, dict[str, Any]] = {}
                        row = await self.write_row(session, on_copied=lambda: captured.update(self.ext.capture()))  # stesso istante della riga
                        written = await self.ext.write(session, row.id, captured)
                        await session.commit()
                        self.id = row.id
                        self.ext.mark_saved(written)
                else:
                    await self._save_linked(group)
        except BaseException:  # anche scaduto o annullato: non e' sul database
            METRICS.save_failures += 1
            raise
        METRICS.saves += len(group)
        METRICS.last_save = time.time()
        return True

    async def _save_linked(self, group: list[Character]) -> None:
        """Scrive tutto `group` (lock gia' presi) in una transazione. Le istantanee delle righe si prendono di seguito, senza `await`: un
        passaggio di mano non puo' finire a meta'. Se la scrittura fallisce i legami tornano (si riprova insieme) e i partner restano
        da salvare."""
        taken = [(c, c._linked) for c in group]
        states = {id(c): c._collections_state() for c in group if c is not self}
        try:
            async with get_server().get_session() as session:
                rows = [await c.fetch_row(session) for c in group]
                captured = []
                for c, row in zip(group, rows):
                    c.fill_row(session, row)
                    captured.append(c.ext.capture())
                    c._linked = []
                    c.dirty = c.dirty if c is self else False
                await session.flush()
                written = [await c.ext.write(session, row.id, cap) for c, row, cap in zip(group, rows, captured)]
                await session.commit()
        except BaseException:
            for c, links in taken:
                c._linked[:0] = links
                c.dirty = True
            raise
        for c, row, w in zip(group, rows, written):
            c.id = row.id
            c.ext.mark_saved(w)
            if c is not self:
                c._saved_collections = states[id(c)]

    async def save_instance(self) -> bool:
        return await self.save_to_db()

    async def save_if_dirty(self) -> bool:
        """Salva su DB solo se modificato dall'ultimo salvataggio; ritorna `True` se ha scritto. Se il salvataggio fallisce (o e'
        annullato) il personaggio resta da salvare."""
        state = self._collections_state()
        if not self.dirty and state == getattr(self, "_saved_collections", None):
            async with self._save_lock:
                return await self.ext.save(self.id) > 0  # solo le tabelle delle estensioni cambiate, non la riga del personaggio
        self.dirty = False  # prima di scrivere: un cambio durante l'attesa del database lo rimette a True e non si perde
        try:
            await self.save_to_db()
        except BaseException:
            self.dirty = True
            raise
        self._saved_collections = state
        return True

    def loginfo(self) -> str:
        """Return a string with basic info about the character for logging purposes."""
        return f"Character(name={self.name}, level={self.level}, room_vnum={self.current_room_vnum})"
