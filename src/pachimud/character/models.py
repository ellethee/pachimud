"""The `PlayerCharacter` model: a player-controlled character owned by an `Account`."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any, Self

import sqlalchemy as sa
from sqlalchemy import ForeignKey, select
from sqlalchemy.orm import Mapped, mapped_column, relationship

from pachimud.database.base import Base
from pachimud.database.sa_helpers import (
    UTCDateTime,
    int_enum_column,
    json_dict_list_column,
    json_int_dict_column,
    json_str_list_column,
)

from .enums import Position, Sex
from pachimud.hooks import CHARACTER_DELETERS
from pachimud.messages.models import MailMessage
from sqlalchemy import func
from sqlalchemy import delete
from pachimud.server.instance import get_server

if TYPE_CHECKING:
    from pachimud.account.models import Account


class PlayerCharacter(Base):
    """Un personaggio con cui un giocatore entra: stato persistito di `Character`.

    `class_id`/`race_id` sono stringhe, non chiavi esterne: classi e razze sono contenuto YAML
    e non righe del database; la validità si controlla alla creazione sul registro caricato.
    `current_room_vnum` è nullable: dove finisce un personaggio nuovo (o la cui stanza non
    esiste più) lo decide il server di gioco.
    """

    __tablename__ = "player_character"

    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("account.id"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(unique=True, index=True, nullable=False)
    level: Mapped[int] = mapped_column(default=1, nullable=False)
    experience: Mapped[int] = mapped_column(default=0, nullable=False)
    hit_points_current: Mapped[int] = mapped_column(nullable=False)
    hit_points_max: Mapped[int] = mapped_column(nullable=False)
    gold: Mapped[int] = mapped_column(default=0, nullable=False)
    current_room_vnum: Mapped[int | None] = mapped_column(default=None, nullable=True)
    sex: Mapped[Sex] = int_enum_column(Sex, nullable=False)
    class_id: Mapped[str] = mapped_column(nullable=False)
    race_id: Mapped[str] = mapped_column(nullable=False)
    class_levels: Mapped[dict[str, int]] = json_int_dict_column(default=dict, nullable=False)
    """Livello per `class_id` (multiclasse); `level` e' il piu' alto. Vuoto = solo `class_id` al `level`."""
    strength: Mapped[int] = mapped_column(nullable=False)
    dexterity: Mapped[int] = mapped_column(nullable=False)
    constitution: Mapped[int] = mapped_column(nullable=False)
    intelligence: Mapped[int] = mapped_column(nullable=False)
    wisdom: Mapped[int] = mapped_column(nullable=False)
    charisma: Mapped[int] = mapped_column(nullable=False)
    mana_current: Mapped[int] = mapped_column(nullable=False)
    mana_max: Mapped[int] = mapped_column(nullable=False)
    move_current: Mapped[int] = mapped_column(default=0, nullable=False)
    move_max: Mapped[int] = mapped_column(default=0, nullable=False)
    height: Mapped[int] = mapped_column(default=0, nullable=False)
    """Altezza in cm (0 = da assegnare dalla razza, vedi `Character.ensure_body`)."""
    weight: Mapped[int] = mapped_column(default=0, nullable=False)
    """Peso corporeo in kg (0 = da assegnare dalla razza)."""
    played_seconds: Mapped[int] = mapped_column(default=0, nullable=False)
    """Secondi giocati nelle sessioni precedenti; la sessione in corso la somma `Character.played`."""
    rejuvenated_seconds: Mapped[int] = mapped_column(default=0, nullable=False, server_default="0")
    """Tempo giocato tolto dal ringiovanimento: l'eta' si calcola da `played_seconds - rejuvenated_seconds`."""
    known_skill_ids: Mapped[list[str]] = json_str_list_column(default=list, nullable=False)
    """Id delle abilità imparate (`learn`/`impara`), risolti sul registro delle abilità: non è una chiave esterna, le abilità sono contenuto YAML."""
    practices: Mapped[int] = mapped_column(default=0, nullable=False)
    """Punti pratica accumulati, spendibili con `pratica`/`practice` per
    alzare la percentuale di riuscita di un'abilità conosciuta
    (`skill_percentages`). Guadagnati a ogni livello via
    `class_tables.practices_per_level()`."""
    skill_percentages: Mapped[dict[str, int]] = json_int_dict_column(default=dict, nullable=False)
    """Percentuale di riuscita (0-100) per id di abilità conosciuta, più la chiave sintetica `"backstab"` per il Ladro (comando dedicato). Un'abilità assente vale 0 (imparata, mai praticata)."""
    alignment: Mapped[int] = mapped_column(default=0, nullable=False)
    """Da -1000 (malvagio) a 1000 (buono), 0 = neutrale alla creazione. Cambia a ogni uccisione e decide i flag `anti_good`/`anti_evil`/`anti_neutral` degli oggetti che si indossano."""
    preferences: Mapped[list[str]] = json_str_list_column(default=list, nullable=False)
    """Nomi delle preferenze (`PRF_*`) accese, una stringa per ciascuna. I canali spenti si salvano col nome `no*` (`notell`, `noshout`, ...)."""
    position: Mapped[Position] = mapped_column(
        sa.Enum(Position, name="position_type"),  # `position` e' una parola riservata di PostgreSQL: non puo' nomare il tipo
        default=Position.STANDING,
        nullable=False,
    )
    """Posizione salvata: `STANDING`, `SITTING`, `RESTING` o `SLEEPING`. `FIGHTING` non si salva (è "in piedi mentre si combatte"). Al login torna `STANDING`."""
    hunger: Mapped[int] = mapped_column(default=24, nullable=False)
    thirst: Mapped[int] = mapped_column(default=24, nullable=False)
    drunk: Mapped[int] = mapped_column(default=0, nullable=False)
    """Condizioni `HUNGER/THIRST/DRUNK`: `hunger`/`thirst` partono a 24 e scendono di un punto a ogni tick di rigenerazione, `drunk` parte sobrio a 0. `-1` = la condizione non cambia mai."""
    affects: Mapped[dict[str, int]] = json_int_dict_column(default=dict, nullable=False)
    """Effetti temporanei (es. `SLEEP`) con i tick che mancano alla fine."""
    affect_mods: Mapped[dict[str, dict[str, int]]] = mapped_column(sa.JSON, default=dict, nullable=False)
    """Per ogni effetto attivo cio' che ha cambiato (`{"ARMOR": {"ac": -20}}`): serve a ridarlo alla fine."""
    spellbook: Mapped[dict[str, Any]] = mapped_column(sa.JSON, default=dict, nullable=False)
    """Incantesimi memorizzati dallo stregone (`memorized`) e memorizzazioni in corso (`learning`)."""
    poison_ticks: Mapped[int] = mapped_column(default=0, nullable=False)
    """Remaining ticks of poison (`AFF_POISON` duration): 2 damage and quartered regen per tick."""
    speaks: Mapped[str] = mapped_column(default="common", nullable=False)
    """Lingua parlata."""
    poison_strength: Mapped[int] = mapped_column(default=0, nullable=False)
    """Forza tolta dal veleno in corso, da restituire alla fine."""
    wimpy_level: Mapped[int] = mapped_column(default=0, nullable=False)
    """Soglia di PF (0-500, `wimpy`/`impaurisciti`) sotto la quale il personaggio fugge da solo dal combattimento. `0` = spento."""
    is_player_killer: Mapped[bool] = mapped_column(default=False, nullable=False)
    """`PLR_KILLER`: acceso la prima volta che il personaggio inizia un combattimento contro un altro giocatore; attaccare chi è già segnato non segna l'attaccante."""
    title: Mapped[str] = mapped_column(default="", nullable=False)
    """Suffisso libero dopo il nome in `who`/`score` (stringa vuota = nessun titolo)."""
    aliases: Mapped[dict[str, str]] = mapped_column(sa.JSON, default=dict, nullable=False)
    """Gli alias (`alias`, da `0` a `9`): numero -> comando."""
    prompt: Mapped[str] = mapped_column(default="", nullable=False)
    """Il prompt; vuoto: quello predefinito."""
    description: Mapped[str] = mapped_column(default="", nullable=False)
    """Testo che vede chi guarda il personaggio (`look <nome>`); lo scrive il giocatore dal menu di login."""
    active_quest_ids: Mapped[list[str]] = json_str_list_column(default=list, nullable=False)
    """Ids of `content/quests/*.yaml` `Quest` entries currently accepted but not finished —
    `quest.c`'s per-character quest state, kept here rather than a join table for the same
    reason as `known_skill_ids`: a handful of ids, read/written whole, never queried in SQL."""
    completed_quest_ids: Mapped[list[str]] = json_str_list_column(default=list, nullable=False)
    """Ids of `Quest` entries already finished — `quest history` (`quest_hist()`), and checked
    by `cmd_quest`'s "list" so an already-done quest isn't offered again."""
    quest_progress: Mapped[dict[str, int]] = json_int_dict_column(default=dict, nullable=False)
    """`active_quest_ids` entry -> kills toward that quest's `Quest.quantity` so far. Cleared
    of an id the moment that quest is completed or abandoned."""
    inventory: Mapped[list[dict]] = json_dict_list_column(default=list, nullable=False)
    """Oggetti trasportati e indossati, salvati interi col personaggio come il file giocatore di ROM
    (gli oggetti non hanno una tabella: vivono in memoria). Ogni voce:
    `{"vnum": int | None, "overrides": dict, "equipped_slot": str | None, "state": dict, "contents": [...]}`.
    `vnum` è il prototipo di partenza; `overrides` contiene solo i campi di `ObjectPrototype` che l'oggetto
    ha diverso dal prototipo (`keywords`, `short_description`, `long_description`, `action_description`,
    `object_type`, `weight`, `cost`, `rent`, `value_0`..`value_3`, `extra_flags`, `wear_flags`, `affects`),
    come fa ROM in `fwrite_obj`: è così che si salvano gli oggetti unici personalizzati, e un oggetto non
    modificato resta solo `vnum`. Con `vnum` a `None` (oggetto senza prototipo) `overrides` li ha tutti.
    `state` porta lo stato per-istanza (cariche, liquido); `contents` le voci annidate di un contenitore."""
    quest_points: Mapped[int] = mapped_column(default=0, nullable=False)
    """`GET_QUESTPOINTS` — the running total of every completed quest's `Quest.
    quest_points_reward`, shown by `score`."""
    bank_gold: Mapped[int] = mapped_column(default=0, nullable=False)
    """Oro depositato presso un banchiere (`MobPrototype.is_banker`), separato dall'oro portato: non si perde nello svuotamento alla morte."""
    safe_box: Mapped[list[dict] | None] = mapped_column(sa.JSON, default=None, nullable=True)
    """La cassetta di sicurezza della banca (`cassetta`): `None` se non l'ha comprata, altrimenti gli oggetti custoditi nello stesso
    formato di `inventory` (senza `equipped_slot`)."""
    transfer_day: Mapped[str] = mapped_column(default="", nullable=False)
    """Il giorno reale (UTC, `AAAA-MM-GG`) dell'ultimo accredito bancario fatto (`credit`/`accredito`); vuoto: nessuno."""
    transfer_count: Mapped[int] = mapped_column(default=0, nullable=False)
    """Quanti accrediti ha fatto in `transfer_day` (al massimo `balance.bank.daily_transfers`)."""
    rented_at: Mapped[datetime | None] = mapped_column(UTCDateTime, default=None, nullable=True)
    """Quando il personaggio ha lasciato il gioco con `rent` (o `forcerent`): al rientro si addebita la custodia dei giorni
    trascorsi (`last_update` del file degli oggetti). `None`: non e' in pensione (un semplice `quit` non costa nulla)."""
    rent_cost: Mapped[int] = mapped_column(default=0, nullable=False)
    """Monete al giorno della custodia dell'equipaggiamento (`total_cost` del file degli oggetti)."""
    hometown: Mapped[int | None] = mapped_column(default=None, nullable=True)
    """La stanza a cui riporta `word of recall`; a ogni ingresso in gioco diventa quella in cui si entra."""
    quests: Mapped[dict[str, Any]] = mapped_column(sa.JSON, default=dict, nullable=False)
    """Quest di zona (`docs/quest.md`): `{"active": {id: {"progress": {obj: n}, "started": ts}}, "done": {id: {"count": n, "last": ts}}, "legend": bool}`."""
    missions: Mapped[dict[str, Any]] = mapped_column(sa.JSON, default=dict, nullable=False)
    """Missioni degli assegnatari: punti, statistiche, pausa e missione in corso (`quest/missions.py`)."""
    trigger_vars: Mapped[dict[str, Any]] = mapped_column(sa.JSON, default=dict, nullable=False)
    """Variabili persistenti dei trigger (`mpsetvar`, `mpaddvar`; condizione `pvar`): nome -> testo, al massimo 50 da 200 caratteri."""
    layout: Mapped[dict[str, Any]] = mapped_column(sa.JSON, default=dict, nullable=False)
    """`Config.Layout` del client grafico italiano: `interfaccia` (0-2), `profilo` (40 caratteri) e `chiave_univoca` (64), impostati dal client."""
    personal_mounts: Mapped[dict[str, Any]] = mapped_column(sa.JSON, default=dict, nullable=False)
    """Cavalcature personali (`docs/cavalcature.md`): `{"owned": [{"mob": vnum, "name": str, "color": str, "dead": bool, "hp": int|None,
    "mv": int|None, "parked": ts|None}], "active": indice|None}`."""
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=lambda: datetime.now(UTC))
    last_played_at: Mapped[datetime | None] = mapped_column(UTCDateTime, default=None, nullable=True)

    account: Mapped["Account"] = relationship(back_populates="characters")

    @classmethod
    async def get_by_name(cls, name: str, account: Account) -> Self | None:
        """Il personaggio `name` dell'account `account` (confronto esatto), o `None`."""

        server = get_server()
        async with server.get_session() as session:
            result = await session.execute(
                select(cls).where(cls.name == name, cls.account_id == account.id)
            )
            return result.scalar_one_or_none()

    @classmethod
    async def name_taken(cls, name: str) -> bool:
        """True se un personaggio di qualunque account si chiama `name` (senza distinguere le maiuscole)."""

        async with get_server().get_session() as session:
            result = await session.execute(select(cls.id).where(func.lower(cls.name) == name.lower()))
            return result.first() is not None

    @classmethod
    async def delete_by_name(cls, name: str, account: Account) -> None:
        """Cancella dal DB il personaggio `name` di `account`, con la sua posta e i dati delle estensioni legati al nome
        (`character_deleter`, es. l'appartenenza al clan): un altro account che riusa il nome non deve ereditarli."""

        async with get_server().get_session() as session:
            result = await session.execute(delete(cls).where(cls.name == name, cls.account_id == account.id))
            if result.rowcount:  # type: ignore[attr-defined]
                for deleter in list(CHARACTER_DELETERS.values()):
                    await deleter(session, name.lower())
                await session.execute(delete(MailMessage).where(MailMessage.recipient == name.lower()))
            await session.commit()

    @classmethod
    async def get_by_account_id(cls, account_id: int) -> list[Self]:
        """Tutti i personaggi dell'account `account_id`, in lista (vuota se non ne ha)."""

        server = get_server()
        async with server.get_session() as session:
            result = await session.execute(select(cls).where(cls.account_id == account_id))
            return list(result.scalars().all())

    @classmethod
    async def create(cls, name: str, account: Account) -> Self:
        """Crea e salva il personaggio `name` per `account`; ritorna l'istanza con l'id."""

        server = get_server()
        async with server.get_session() as session:
            character = cls(name=name, account=account)
            session.add(character)
            await session.commit()
            await session.refresh(character)
            return character
