"""Base comune di `Character` (giocatori) e `Mob`: l'equivalente del `CHAR_DATA` di ROM, che copre sia PC
che NPC. Qui stanno solo attributi e metodi che hanno senso per entrambi; il resto sta nelle sottoclassi."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, TypeGuard, cast

from pachimud.config.balance import balance
from pachimud.character.body import random_body
from pachimud.character.classes.base_class import BaseClass
from pachimud.database.syncable_class import Syncable
from pachimud.object.enums import ObjectWearPosition
from pachimud.object.object import Object

if TYPE_CHECKING:
    from pachimud.character.character import Character
    from pachimud.mob.mob import Mob
    from pachimud.server.player import Player

    from .world import World
from logging import getLogger

from pachimud.zone.room.room import VOID_ROOM, VOID_ROOM_ID, Room

from .carry import can_carry_number, can_carry_weight
from .enums import Position, Sex
from .race.base_race import BaseRace
from .race.enums import AffectedByFlags
from pachimud.trigger import engine
from pachimud.trigger import engine as trig
from pachimud.quest.state import on_enter
from pachimud.zone.room.enums import Direction
from pachimud.fight.nodeath import saved_by_room
from pachimud.character.control import release_control
from pachimud.mount.personal import on_death
from pachimud.character.progression import band_value, progression_of
from pachimud.mount.personal import park
from pachimud.hooks import death_no_hole

log = getLogger(__name__)

_AFFECT_FLAGS = AffectedByFlags.__members__
"""Nome -> effetto di razza (`is_affected`): `__members__` crea una vista nuova a ogni accesso."""


@dataclass
class Creature(Syncable):
    """Una creatura del mondo: identita', livello, punti, posizione e stanza in cui si trova.

    Non ha `db_model`: lo definiscono `Character` (`PlayerCharacter`) e `Mob` (`MobPrototype`).
    Nemmeno `name`: in `Character` e' un campo, in `Mob` un alias di `short_description`."""

    srv: "World" = None  # type: ignore[assignment]
    """Il mondo che contiene la creatura (il server); `None` fuori dal gioco (per esempio nei test), come `player`."""
    player: Player = None  # type: ignore[assignment]
    name: str = ""
    level: int = 1
    sex: Sex = Sex.NEUTRAL
    race_id: str | None = None
    class_id: str | None = None
    class_levels: dict[str, int] = field(default_factory=dict)
    """Livello in ogni classe (multiclasse); vuoto per i mob, che hanno `class_id` e `level`."""
    strength: int = 0
    dexterity: int = 0
    constitution: int = 0
    intelligence: int = 0
    wisdom: int = 0
    charisma: int = 0
    """Le sei statistiche, per PC e mob; 0 = non impostata, ignorata dai calcoli."""
    is_mob: bool = False
    experience: int = 0
    hit_points_current: int = 0
    hit_points_max: int = 0
    mana_current: int = 0
    mana_max: int = 0
    move_current: int = 0
    move_max: int = 0
    """Punti movimento; `move_max` 0 = nessuna riserva, il movimento non costa nulla."""
    gold: int = 0
    current_room_vnum: int = VOID_ROOM_ID
    alignment: int = 0
    """-1000 (malvagio) .. 1000 (buono); 0 (neutrale) alla creazione. Cambia a ogni uccisione e decide
    gli `anti_good`/`anti_evil`/`anti_neutral` degli oggetti."""
    position: Position = Position.STANDING
    """`GET_POS(ch)`; torna `STANDING` al login."""
    fighting: "Creature | None" = None
    """L'avversario di questo round; la posizione e' `FIGHTING` finche' c'e'."""
    speaks: str = "common"
    """La lingua in cui parla (`speak`); `spoken` la rende secondo quanto la conosce (un mob non ha abilita': parla bene)."""
    hidden: bool = False
    """Nascosto: vale fino al comando successivo o finche' non colpisce; non si salva."""
    running: bool = False
    """Sta correndo (`run`): non mostra la stanza a ogni passo, solo all'arrivo; non si salva."""
    silent_move: bool = False
    """Si sposta senza che la stanza di partenza e quella d'arrivo lo annuncino (`goto`, `transfer`, il ritorno a casa di un mob); non si salva."""
    trigger_vars: dict[str, str] = field(default_factory=dict)
    """Variabili dei trigger (`mpset`, `mpsetvar`); un giocatore le salva, un mob le tiene solo in memoria."""
    afk: bool = False
    """Lontano dalla tastiera: si toglie al comando successivo; non si salva."""
    last_teller: str = ""
    """Chi ti ha scritto per ultimo con `tell` (per `reply`): non si salva."""
    hunting: "Creature | None" = None
    """La preda di `track`: `look` dice verso dove sono andate le sue tracce; non si salva."""
    charging: "Creature | None" = None
    """Un mob colpito da lontano che corre verso chi ha sparato; non si salva."""
    charge_dir: int = -1
    """La direzione (0-5) in cui corre."""
    hunt_dist: int = 0
    """Quante stanze al massimo si cercano per seguire la preda (`hunt_dist`)."""
    hated: "list[Creature]" = field(default_factory=list, repr=False, compare=False)
    """Chi un mob odia: in memoria, non si salva; vedi `fight/hatred.py`."""
    group_name: str = ""
    """Nome del gruppo che guida."""
    grouped: bool = False
    """Fa parte del gruppo di chi segue (o che guida). Si scioglie quando smette di seguire."""
    wait_until: float = 0.0
    """Fino a quando (`time.monotonic`) non puo' ripetere azioni di combattimento."""
    poison_strength: int = 0
    """Forza tolta dal veleno (dal veleno): ogni puntura ne toglie `balance.character.poison_strength` in piu' e
    tutta torna alla fine del veleno o alla morte."""
    inventory: list[Object] = field(default_factory=list)
    equipped: dict[ObjectWearPosition, Object] = field(default_factory=dict)
    followers: list[Creature] = field(default_factory=list)
    following: Creature | None = None
    is_rideable: bool = False
    mounted_on: Creature | None = None
    ridden_by: Creature | None = None
    affects: dict[str, int] = field(default_factory=dict)
    """Effetti temporanei (nome di `AffectedByFlags`, es. `SLEEP`) con i tick che mancano alla fine (per i giocatori si salvano)."""
    affect_mods: dict[str, dict[str, int]] = field(default_factory=dict)
    """Cio' che ogni effetto attivo ha cambiato (`ac` e punteggi, es. `{"ARMOR": {"ac": -20}}`), per ridarlo alla fine."""
    spellbook: dict[str, Any] = field(default_factory=dict)
    """Il libro degli incantesimi dello stregone: `memorized` (id -> volte) e `learning` (coppie `[id, tick]`:
    le memorizzazioni in corso)."""
    cooldowns: dict[str, float] = field(default_factory=dict)
    """Ultimo uso (`time.monotonic`) dei comandi con `@cooldown`, per nome della funzione."""
    height: int = 0
    """Altezza in cm; 0 = non ancora assegnata (vedi `ensure_body`)."""
    weight: int = 0
    """Peso corporeo in kg; 0 = non ancora assegnato."""

    def ensure_body(self, race: BaseRace | None, classes: Mapping[str, BaseClass]) -> None:
        """Collega razza e classi (`classes`: tutte quelle del gioco, per id) e riempie i valori ancora a zero: altezza e peso dalla taglia della razza,
        punti ferita, mana e movimento di partenza (come i personaggi creati prima di queste colonne)."""
        self.race = race
        self.player_class = classes.get(self.class_id or "")
        if not self.class_levels and self.class_id:
            self.class_levels = {self.class_id: self.level}
        self.class_defs = {cid: classes[cid] for cid in self.class_levels if cid in classes}
        if race and not self.height:
            self.height, self.weight = random_body(race.size)
        if race and has_skills(self) and not any(k.startswith("lang_") for k in self.skill_percentages):
            from pachimud.character.speech import starting_language  # in funzione: rompe un ciclo di import

            starting_language(self, race.default_language)  # un personaggio creato prima delle lingue
        if not self.hit_points_max:
            self.hit_points_max = self.hit_points_current = balance.character.start_hit_points
        if not self.mana_max:
            self.mana_max = self.mana_current = balance.character.start_mana
        if not self.move_max:
            self.move_max = self.move_current = balance.character.start_move

    @property
    def race_def(self) -> "BaseRace | None":
        """La razza: quella del giocatore o, per un mob, quella del suo `race_id` (se il mondo ha le razze)."""
        if (race := getattr(self, "race", None)) is not None:
            return race
        manager = getattr(self.srv, "race_manager", None)
        return manager.races.get(self.race_id or "") if manager else None

    def is_affected(self, flag: str) -> bool:
        """L'effetto `flag` (nome di `AffectedByFlags`) e' attivo, per un effetto temporaneo, perche' la
        razza lo ha sempre o perche' la classe lo da' (`affects` della classe, es. il paladino buono)."""
        if flag in self.affects or flag in getattr(self, "permanent_affects", ()):  # `permanent_affects`: gli `affects` del prototipo del mob
            return True
        for cls in (getattr(self, "class_defs", None) or {}).values():
            if flag in cls.affects and (cls.affects_min_alignment is None or self.alignment >= cls.affects_min_alignment):
                return True
        member = _AFFECT_FLAGS.get(flag)  # un effetto sconosciuto (es. di una magia in YAML) non e' della razza
        return member is not None and bool((race := self.race_def) and member in race.affected_by)

    @property
    def gender(self) -> str:
        """Il sesso come stringa: `male`, `female` o `other`."""
        return "male" if self.sex == Sex.MALE else "female" if self.sex == Sex.FEMALE else "other"

    @property
    def levels(self) -> dict[str, int]:
        """Livello per classe: `class_levels`, oppure la sola `class_id` al `level` della creatura."""
        return self.class_levels or ({self.class_id: self.level} if self.class_id else {})

    def set_class_level(self, class_id: str, level: int) -> None:
        """Imposta il livello in una classe (0 la toglie); `level` diventa il piu' alto tra le classi."""
        levels = {**self.levels, class_id: level}
        self.class_levels = {k: v for k, v in levels.items() if v > 0}
        self.level = max(self.class_levels.values(), default=self.level)

    @property
    def is_dead(self) -> bool:
        """True se la posizione e' `DEAD`."""
        return self.position == Position.DEAD

    @is_dead.setter
    def is_dead(self, value: bool) -> None:
        self.position = (
            Position.DEAD if value else Position.STANDING if self.position == Position.DEAD else self.position
        )

    @property
    def is_mortal(self) -> bool:
        """True se la posizione e' `MORTALLY_WOUNDED`."""
        return self.position == Position.MORTALLY_WOUNDED

    @is_mortal.setter
    def is_mortal(self, value: bool) -> None:
        self.position = (
            Position.MORTALLY_WOUNDED
            if value
            else Position.STANDING
            if self.position == Position.MORTALLY_WOUNDED
            else self.position
        )

    @property
    def is_incapacitated(self) -> bool:
        """True se la posizione e' `INCAPACITATED`."""
        return self.position == Position.INCAPACITATED

    @is_incapacitated.setter
    def is_incapacitated(self, value: bool) -> None:
        self.position = (
            Position.INCAPACITATED
            if value
            else Position.STANDING
            if self.position == Position.INCAPACITATED
            else self.position
        )

    @property
    def is_stunned(self) -> bool:
        """True se la posizione e' `STUNNED`."""
        return self.position == Position.STUNNED

    @is_stunned.setter
    def is_stunned(self, value: bool) -> None:
        self.position = (
            Position.STUNNED
            if value
            else Position.STANDING
            if self.position == Position.STUNNED
            else self.position
        )

    @property
    def is_sleeping(self) -> bool:
        """True se la posizione e' `SLEEPING`."""
        return self.position == Position.SLEEPING

    @is_sleeping.setter
    def is_sleeping(self, value: bool) -> None:
        self.position = (
            Position.SLEEPING
            if value
            else Position.STANDING
            if self.position == Position.SLEEPING
            else self.position
        )

    @property
    def is_awake(self) -> bool:
        """True se il personaggio non dorme (l'opposto di `is_sleeping`)."""
        return not self.is_sleeping

    @is_awake.setter
    def is_awake(self, value: bool) -> None:
        self.is_sleeping = not value

    @property
    def is_resting(self) -> bool:
        """True se la posizione e' `RESTING`."""
        return self.position == Position.RESTING

    @is_resting.setter
    def is_resting(self, value: bool) -> None:
        self.position = (
            Position.RESTING
            if value
            else Position.STANDING
            if self.position == Position.RESTING
            else self.position
        )

    @property
    def is_sitting(self) -> bool:
        """True se la posizione e' `SITTING`."""
        return self.position == Position.SITTING

    @is_sitting.setter
    def is_sitting(self, value: bool) -> None:
        self.position = (
            Position.SITTING
            if value
            else Position.STANDING
            if self.position == Position.SITTING
            else self.position
        )

    @property
    def is_fighting(self) -> bool:
        """True se la posizione e' `FIGHTING`."""
        return self.position == Position.FIGHTING

    @is_fighting.setter
    def is_fighting(self, value: bool) -> None:
        self.position = (
            Position.FIGHTING
            if value
            else Position.STANDING
            if self.position == Position.FIGHTING
            else self.position
        )

    @property
    def is_standing(self) -> bool:
        """True se la posizione e' `STANDING`."""
        return self.position == Position.STANDING

    @is_standing.setter
    def is_standing(self, value: bool) -> None:
        self.position = (
            Position.STANDING
            if value
            else Position.STANDING
            if self.position == Position.STANDING
            else self.position
        )

    @property
    def is_mounted(self) -> bool:
        """True se la posizione e' `MOUNTED`."""
        return self.position == Position.MOUNTED

    @is_mounted.setter
    def is_mounted(self, value: bool) -> None:
        self.position = (
            Position.MOUNTED
            if value
            else Position.STANDING
            if self.position == Position.MOUNTED
            else self.position
        )

    def write(self, *message: str) -> None:
        """Invia un messaggio al giocatore, se presente."""
        if self.player:
            self.player.write(*message)

    def writelines(self, *lines: str) -> None:
        """Alias per write, per compatibilità con il codice esistente."""
        if self.player:
            self.player.writelines(*lines)

    @property
    def receives_messages(self) -> bool:
        """`message` arriva a qualcuno: un giocatore collegato, o un mob con trigger (`act`). Chi manda un testo a tutta la stanza
        salta gli altri (mob senza trigger, link dead) senza comporlo: niente `seen_as` ne' traduzioni che `message` butterebbe."""
        return bool(self.player) or bool(self.is_mob and getattr(self, "triggers", None))

    def message(self, message: str) -> None:
        """Alias per write, per compatibilità con il codice esistente."""
        if self.player:
            self.player.send_message(message)
        elif is_mob(self) and getattr(self, "triggers", None):
            engine.act(self, message)  # trigger `act`: il mob "vede" quello che gli arriverebbe

    def tell_about(self, actor: "Creature | None", message: str) -> None:
        """Come `message`, per un testo su cio' che fa `actor`: ai mob arriva anche chi e' (`$n` nei trigger `act`)."""
        with engine.acting(actor):
            self.message(message)

    def tell(self, *lines: str) -> None:
        """Invia un messaggio privato al giocatore, se presente."""
        if self.player:
            self.player.tell(*lines)

    def t(self, key: str, **kwargs) -> str:
        """Traduce `key` nella lingua del giocatore (senza giocatore ritorna la chiave), con i parametri di default:

        - `sexend`: desinenza di genere di questa creatura (`Sei sedut{sexend}`);
        - `<x>_sexend` per ogni parametro `<x>_gender` (`male`/`female`/`other`, vedi `gender`): la desinenza di
          un'altra creatura (`{target} e' sveglio`), nella lingua di chi legge."""
        if not self.player:
            i18n = getattr(self.srv, "i18n", None)
            if i18n and self.is_mob and getattr(self, "triggers", None) and not key.startswith("skill:"):
                return i18n.t(key, None, **kwargs)  # trigger `act`: il mob "legge" il testo nella lingua predefinita
            return key
        params = {
            "sexend": self.player.t(f"common.sexend.{self.gender}"),
            "me": self.name,
            "my_target": kwargs.get("target", ""),
            "my_followers": self.followers or "",
            "my_following": self.following or "",
            "my_mount": self.mounted_on or "",
        }
        for name, value in kwargs.items():
            if name.endswith("_gender"):
                params[f"{name.removesuffix('_gender')}_sexend"] = self.player.t(f"common.sexend.{value}")
        return self.player.t(key, **params, **kwargs)

    def take(self, item: Object, check: bool = True) -> bool:
        """Prende un oggetto; con `check=False` salta i limiti di carico (il chiamante li ha gia' valutati, ad esempio
        perche' l'oggetto esce da un contenitore che porta gia')."""
        if check and not self.can_carry(item):
            return False
        self.inventory = [
            *self.inventory,
            item,
        ]  # riassegnato: il dirty tracking di Character non vede le mutazioni
        return True

    def can_wear(self, position: ObjectWearPosition | str) -> bool:
        """True se la creatura può indossare un oggetto nella posizione specificata."""
        if isinstance(position, str):
            position = ObjectWearPosition[position.upper()]
        return position not in self.equipped

    def can_remove(self, position: ObjectWearPosition | str) -> bool:
        """True se la creatura può rimuovere un oggetto dalla posizione specificata."""
        if isinstance(position, str):
            position = ObjectWearPosition[position.upper()]
        return position in self.equipped

    def wear(self, item: Object, position: ObjectWearPosition | str) -> bool:
        """Indossa un oggetto nella posizione specificata."""
        if isinstance(position, str):
            position = ObjectWearPosition[position.upper()]
        if not self.can_wear(position):
            return False
        self.equipped[position] = item
        return True

    def equip(self, item: Object, position: ObjectWearPosition | str) -> bool:
        """Equips an item at the specified position if possible."""
        if isinstance(position, str):
            position = ObjectWearPosition[position.upper()]
        if not self.can_wear(position):
            return False
        from pachimud.character import equipment as eq  # in funzione: rompe un ciclo di import

        self.equipped[position] = item
        eq.apply_item(self, position, item)
        if item.proto.object_type == "WEAPON" and self.is_mob:
            eq.give_min_str_to_wield(self, item)
        return True

    def remove(self, position: ObjectWearPosition | str) -> bool:
        """Rimuove un oggetto dalla posizione specificata se possibile."""
        if isinstance(position, str):
            position = ObjectWearPosition[position.upper()]
        if not self.can_remove(position):
            return False
        from pachimud.character import equipment as eq  # in funzione: rompe un ciclo di import

        eq.unequip(self, position)
        return True

    @property
    def carried_weight(self) -> int:
        """Peso di tutti gli oggetti trasportati e indossati."""
        return sum(i.weight for i in self.inventory) + sum(i.weight for i in self.equipped.values())

    @property
    def carried_number(self) -> int:
        """Numero di oggetti trasportati e indossati: il contenuto dei contenitori non conta."""
        return len(self.inventory) + len(self.equipped)

    @property
    def max_carry_weight(self) -> int:
        """Peso massimo trasportabile, da forza e livello."""
        bonus = getattr(self.mounted_on, "carry_bonus", 0) if getattr(self.mounted_on, "mount_owner", None) == getattr(self, "name", None) else 0
        return can_carry_weight(self.strength, self.level) + bonus

    @property
    def max_carry_number(self) -> int:
        """Numero massimo di oggetti trasportabili, da destrezza e livello."""
        return can_carry_number(self.dexterity, self.level)

    def can_carry(self, item: Object) -> bool:
        """True se `item` sta ancora nei limiti di peso e di numero."""
        return (
            self.carried_weight + item.weight <= self.max_carry_weight
            and self.carried_number + 1 <= self.max_carry_number
        )

    def can_carry_weight(self, obj: Object) -> bool:
        """True se il peso aggiuntivo `obj` rientra nei limiti di peso."""
        return self.carried_weight + obj.weight <= self.max_carry_weight

    def can_carry_number(self, obj: Object) -> bool:
        """True se il numero aggiuntivo `obj` rientra nei limiti di numero."""
        return self.carried_number + 1 <= self.max_carry_number

    def loginfo(self) -> str:
        """Return a string with basic info about the creature for logging purposes."""
        return f"Creature(level={self.level}, room_vnum={self.current_room_vnum})"

    @property
    def room(self) -> Room:
        """La stanza attuale letta dal server; `VOID_ROOM` se manca il server."""
        # un personaggio di un vecchio salvataggio puo' avere la stanza NULL (`current_room_vnum` nullable nel DB)
        vnum = VOID_ROOM_ID if self.current_room_vnum is None else self.current_room_vnum
        return self.srv.room(vnum) if self.srv else VOID_ROOM

    @room.setter
    def room(self, value: Room | None) -> None:
        self.current_room_vnum = value.vnum if value else VOID_ROOM_ID
        # VOID_ROOM e' condivisa da tutto il server: non ci si registra nessuno
        if value is not None and not value.is_void and self not in value.characters_present:
            value.characters_present.append(self)

    @property
    def players_present(self):
        """Ritorna la lista dei giocatori presenti nella stessa stanza."""
        if self.room.is_void:
            return []
        return [c for c in self.room.characters_present if c.player is not None and c != self]

    @property
    def objects_present(self) -> list[Object]:
        """Ritorna la lista degli oggetti presenti nella stessa stanza."""
        if self.room.is_void:
            return []
        return [o for o in self.room.objects_present]

    def qrm(
        self,
        to_me: str | None = None,
        to_target: tuple[Creature | None, str | None] | None = None,
        to_room: str | None = None,
        params: dict[str, Any] | None = None,
    ) -> None:
        """Quick Room Message: `(chiave, parametri)` per chi agisce e per la stanza, `(creatura, chiave, parametri)` per il bersaglio.
        Il bersaglio non riceve anche il messaggio della stanza."""
        params = params or {}
        params.setdefault("player", self.name)
        params.setdefault("player_gender", self.gender)
        if to_target is not None and to_target[0]:
            params.setdefault("target_gender", to_target[0].gender)
        params.setdefault("target", to_target[0].name) if to_target is not None and to_target[0] else None
        if to_me:
            self.message(self.t(to_me, **params))
        if to_target:
            target, msg = to_target
            if target and msg:
                target.tell_about(self, target.t(msg, **params))
        if to_room:
            exclude = [self, to_target[0]] if to_target else [self]
            self.room.echo(to_room, exclude=exclude, actor=self, **params)

    def move_to_room(self, room_vnum: int, direction: str | None = None) -> None:
        """Move the character to a new room, together with followers, mount and rider that were with it."""
        room = self.srv.room(room_vnum) if self.srv else VOID_ROOM
        if room.is_void:
            log.warning("%s non puo' andare nella stanza %s: inesistente.", self.name, room_vnum)
            self.message(self.t("commands.movement.move.errors.no_exit"))
            return
        old = self.room
        # chi e' ancora nella stanza di partenza: un cavaliere gia' spostato dalla cavalcatura non si muove due volte
        # i seguaci solo se in piedi e solo nei passi in una direzione (portali, teletrasporti e richiami non li
        # portano con se'); cavalcatura e cavaliere vanno sempre insieme
        followers = [f for f in self.followers if f.is_standing] if direction else []
        companions = [c for c in (*followers, self.ridden_by, self.mounted_on) if c and c.room is old]
        if old is not None and not old.is_void and old is not room:

            trig.leave(old, self)  # trigger `exit` della stanza che si lascia, dei mob e degli oggetti che ci sono
        if room.enter(self, direction):
            from pachimud.character.entry_rules import apply_entry_rules  # in funzione: rompe un ciclo di import

            if apply_entry_rules(self, old, room):  # e' morto entrando (stanza `DEATH`): il resto del passo non vale
                return
            if self.player and not getattr(self, "running", False):
                self.player.show_room(moved=True)

            engine.greet(room, self)  # trigger `greet` dei mob presenti, dopo che chi arriva ha visto la stanza

            on_enter(self, room)  # obiettivi `visit` delle quest
            _bring(companions, followers, old, room_vnum, direction)

    def take_damage(self, amount: int) -> bool:
        """Toglie `amount` punti ferita; a 0 la creatura muore. Ritorna `True` se e' morta."""
        self.hit_points_current = max(0, self.hit_points_current - amount)
        if self.hit_points_current > 0:
            return False

        if saved_by_room(self):  # stanza `NO_DEATH`: non e' morto
            return False
        self.die()
        return True

    def die(self, killer: "Creature | None" = None) -> None:
        """Morte: chi combatteva smette, restano il cadavere con tutto quello che aveva e, per un
        giocatore, la perdita di una parte dell'esperienza. Un giocatore torna in vita con 1 PF nella stanza iniziale,
        un mob esce dal gioco."""
        from pachimud.fight.combat import stop_all_fighting_with  # in funzione: rompe un ciclo di import
        from pachimud.fight.corpse import make_corpse  # in funzione: rompe un ciclo di import

        if saved_by_room(self, killer):  # stanza `NO_DEATH` (anche per veleno, fame o trappole) o regola di un'estensione
            return
        from pachimud.weather.events import emit  # in funzione: i test lo patchano nel modulo d'origine

        emit("death", self, killer)  # estensioni: un ricercato ucciso dal suo cacciatore non ha piu' quella taglia...
        no_hole = death_no_hole(self, killer)  # sfida mortale (estensione) o arena: niente hole
        if self.is_mob and not self.room.is_void:

            self.position = Position.STANDING  # come in ROM: un mob morente non potrebbe parlare ne' agire
            engine.fire(self, "death", killer)  # trigger `death`: l'ultima parola, prima del cadavere

        owner = self.player if getattr(self.player, "puppet", None) is self else None
        if release_control(self) and owner is not None:  # un mob comandato con `switch` che muore riporta l'immortale al suo corpo
            owner.send_message(owner.t("commands.wiz.switch.died"))
        if not self.room.is_void:
            stop_all_fighting_with(self)
            make_corpse(self)
            if self.player and hasattr(self.player, "send_char_death"):
                self.player.send_char_death()  # GMCP `Char.Death` (client italiano)
        self.fighting = None
        if is_mob(self) and self.mount_owner and self.srv:  # cavalcatura personale morta: da riacquistare
            on_death(self, self.srv)
        self.detach()
        in_game = not self.room.is_void
        if in_game:
            self.qrm(to_me="death.self", to_room="death.others")
        from .character import Character  # import locale: character.py importa questo modulo

        if self.player or isinstance(self, Character):  # anche un link dead (senza `player`) rinasce
            self._rebirth(no_hole)
            return
        self.position = Position.DEAD
        if manager := getattr(self.srv, "mob_manager", None):
            manager.mobs.pop(getattr(self, "instance_id", -1), None)  # fuori dal ticker
        if in_game:
            self.room.characters_present.remove(self)
            self.room = None

    def _rebirth(self, no_hole: bool) -> None:
        """Rinascita di un giocatore morto: perde esperienza (e forse un livello) salvo `no_hole`, gli effetti e il veleno
        finiscono, torna in vita nella stanza iniziale (fino al livello 20 a meta' dei massimali, oltre con 1 PF)."""
        if hasattr(self, "trigger_vars"):
            self.trigger_vars["deaths"] = "1"  # segna che ha gia' perso la vita (SOPRAVVISSUTO); persiste con il personaggio
        table = progression_of(self)
        top = max(self.levels.values(), default=self.level)
        from pachimud.character.leveling import death_level_loss, death_warning  # in funzione: rompe un ciclo di import

        penalty = hasattr(self, "class_defs") and not no_hole  # solo i giocatori hanno le classi
        if penalty:
            death_level_loss(cast("Character", self))
        if not no_hole:
            self.experience -= self.experience * band_value(table.death_hole, top) // 100  # esperienza persa morendo
        if penalty:
            death_warning(cast("Character", self))
        from pachimud.skill.effects import revert_affect  # in funzione: rompe un ciclo di import

        for name in [n for n in {*self.affects, *self.affect_mods} if not n.startswith("eq:")]:
            revert_affect(self, name)  # restituisce i punteggi cambiati (gli `eq:` degli oggetti indossati restano)
        self.affects.clear()  # la morte cura anche veleno e sonno (con la forza che il veleno aveva tolto)
        self.poison_ticks = 0
        self.strength += self.poison_strength
        self.poison_strength = 0
        self.hit_points_current, self.position = 1, Position.STANDING
        if top <= table.respawn.one_hp_above:  # fino al livello 20 si rinasce almeno a meta' dei massimali (5.9.3)
            pct = table.respawn.floor_percent
            self.hit_points_current = max(1, self.hit_points_max * pct // 100)
            self.mana_current = max(self.mana_current, self.mana_max * pct // 100)
            self.move_current = max(self.move_current, self.move_max * pct // 100)
        if self.srv:
            self.move_to_room(self.srv.start_room)

    def detach(self) -> None:
        """Scioglie seguiti, seguaci, cavalcatura e cavaliere (uscita dal gioco): niente riferimenti pendenti."""
        from pachimud.fight.hatred import forget  # in funzione: rompe un ciclo di import

        if getattr(self, "active_mount", None) is not None:  # chi esce dal gioco rimanda la cavalcatura personale al box
            park(cast("Character", self))
        forget(self)  # nessun mob odia piu' chi e' morto o uscito dal gioco
        self.grouped = False
        for follower in self.followers:
            follower.grouped = False
        if self.following and self in self.following.followers:
            self.following.followers.remove(self)
        self.following = None
        self.affects.pop("CHARM", None)
        for follower in self.followers:
            follower.following = None
            follower.affects.pop("CHARM", None)  # chi se ne va libera i suoi affascinati
        self.followers.clear()
        if self.mounted_on:
            self.mounted_on.ridden_by = None
        if self.ridden_by:
            self.ridden_by.mounted_on = None
        self.mounted_on = self.ridden_by = None

    def follow(self, target: Creature | None) -> None:
        """Adds the character to the target's followers list."""
        params = {
            "name": self.name,
            "target": target.name if target else self.t("common.none"),
            "current_target": self.following.name if self.following else self.t("common.none"),
        }
        if target is None:
            self.message(self.t("commands.movement.follow.errors.no_target", **params))
            return
        if self == target:  # `follow self` smette di seguire
            self.unfollow()
            return
        if self.following:
            if self.following is target:
                self.message(self.t("commands.movement.follow.errors.already_following_target", **params))
            else:
                self.message(self.t("commands.movement.follow.errors.already_following_another", **params))
            return
        if self not in target.followers:
            target.followers.append(self)
            self.following = target
            self.qrm(
                to_me="commands.movement.follow.player.start",
                to_target=(target, "commands.movement.follow.target.start"),
                to_room="commands.movement.follow.room.start",
            )

    def unfollow(self) -> None:
        """Removes the character from the target's followers list."""
        if target := (self.following if self.following and self in self.following.followers else None):
            target.followers.remove(self)
            self.following = None
            self.qrm(
                to_me="commands.movement.unfollow.player.stop",
                to_target=(target, "commands.movement.unfollow.target.stop"),
                to_room="commands.movement.unfollow.room.stop",
                params={"current_target": target.name},
            )
        else:
            self.message(self.t("commands.movement.unfollow.errors.not_following"))


def is_mob(ch: Creature) -> TypeGuard[Mob]:
    """True se `ch` e' un mob; dopo questo controllo i tipi permettono di leggere i campi di `Mob` (`flags`, `thac0`...).
    Guarda `ch.is_mob` e non il tipo, come il resto del motore: un sostituto nei test che lo dichiara funziona uguale."""
    return bool(getattr(ch, "is_mob", False))


def is_player(ch: Creature) -> TypeGuard[Character]:
    """True se `ch` non e' un mob; dopo questo controllo i tipi permettono di leggere i campi di `Character` (`preferences`, `wimpy_level`...)."""
    return not getattr(ch, "is_mob", False)


def has_skills(ch: Creature) -> TypeGuard[Character]:
    """True se `ch` ha le percentuali di abilita' (`skill_percentages`): i giocatori si', i mob no."""
    return hasattr(ch, "skill_percentages")


def _bring(companions: list[Creature], followers: list[Creature], old: "Room", room_vnum: int, direction: str | None) -> None:
    """Porta in `room_vnum` chi era con chi si e' mosso da `old`: i seguaci camminano da soli, cavalcatura e cavaliere vengono spostati."""
    for companion in companions:
        if companion in followers and direction and (direction.upper() in Direction.__members__ or direction.lower() in old.extra_exits):
            from pachimud.command.movement import move  # in funzione: rompe un ciclo di import

            move(companion, direction)  # i seguaci pagano costo, terreno, zona e trappole come chi cammina da solo
        else:
            companion.move_to_room(room_vnum, direction)
