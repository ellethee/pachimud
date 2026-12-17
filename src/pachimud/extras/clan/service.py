"""Operazioni sul DB dei clan. Gli errori ritornano come chiave (`commands.clan.errors.<chiave>`), `None` se va bene.

Le funzioni che cambiano l'appartenenza di un personaggio collegato ne aggiornano la copia in memoria (`sync_online`)."""

from __future__ import annotations

from collections import Counter
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import delete, func, select

from pachimud.extras.clan.balance import balance
from pachimud.character.character import cap_counter
from pachimud.character.models import PlayerCharacter
from pachimud.extras.clan.models import Clan, ClanDiary, ClanMember
from pachimud.extras.clan import rules

Membership = tuple[ClanMember, Clan]


def _key(name: str) -> str:
    return name.strip().lower()


async def clan_by_tag(srv: Any, tag: str) -> Clan | None:
    """Il clan con la sigla `tag` (maiuscole ignorate)."""
    async with srv.get_session() as s:
        return (await s.execute(select(Clan).where(Clan.tag == _key(tag)))).scalar_one_or_none()


async def membership(srv: Any, name: str) -> Membership | None:
    """Membro e clan di un personaggio, o `None` se non e' in un clan."""
    async with srv.get_session() as s:
        row = (await s.execute(select(ClanMember, Clan).join(Clan, Clan.id == ClanMember.clan_id)
                               .where(ClanMember.name_key == _key(name)))).first()
        return (row[0], row[1]) if row else None


async def all_clans(srv: Any) -> list[tuple[Clan, int]]:
    """Tutti i clan con il numero di membri, dal piu' glorioso."""
    async with srv.get_session() as s:
        counts = Counter((await s.execute(select(ClanMember.clan_id))).scalars())
        clans = (await s.execute(select(Clan).order_by(Clan.glory.desc(), Clan.tag))).scalars().all()
        return [(c, counts[c.id]) for c in clans]


async def members(srv: Any, clan_id: int) -> list[ClanMember]:
    """I membri di un clan: per livello sociale, poi per nome."""
    async with srv.get_session() as s:
        rows = (await s.execute(select(ClanMember).where(ClanMember.clan_id == clan_id))).scalars().all()
        return sorted(rows, key=lambda m: (m.social_level, m.name_key))


async def _character_row(srv: Any, name: str) -> tuple[str, int | None] | None:
    async with srv.get_session() as s:
        row = (await s.execute(select(PlayerCharacter.name, PlayerCharacter.account_id)
                               .where(func.lower(PlayerCharacter.name) == _key(name)))).first()
        return (row[0], row[1]) if row else None


async def _counts(srv: Any, clan_id: int) -> Counter[str]:
    """Conteggi per i limiti di `rules`."""
    c: Counter[str] = Counter()
    for m in await members(srv, clan_id):
        c["total"] += 1
        c["aspirants"] += m.social_level == rules.ASPIRANT
        c["social_circle"] += rules.in_circle(m.social_level)
        c["commanders"] += m.social_level == 1
        c["military_circle"] += rules.in_circle(m.military_level)
    return c


async def sync_online(srv: Any, name: str) -> None:
    """Aggiorna `clan_id`/`clan_social`/`clan_military`/`clan_title`/`clan_captain` del personaggio collegato `name`."""
    player = srv.get_player_by_character(name) if hasattr(srv, "get_player_by_character") else None
    ch = getattr(player, "character", None)
    if ch is None:
        return
    found = await membership(srv, name)
    if found is None:
        ch.clan_id, ch.clan_social, ch.clan_military, ch.clan_title, ch.clan_captain = None, None, None, "", False
        return
    m, c = found
    ch.clan_id, ch.clan_social, ch.clan_military, ch.clan_captain = c.tag, m.social_level, m.military_level, m.is_captain
    ch.clan_title = c.titles.get(rules.SOCIAL, {}).get(str(m.social_level), "")


async def diary_add(srv: Any, clan_id: int, text: str) -> None:
    """Aggiunge una nota al diario."""
    async with srv.get_session() as s:
        s.add(ClanDiary(clan_id=clan_id, text=text))
        await s.commit()


async def diary(srv: Any, clan_id: int) -> list[ClanDiary]:
    """Le note del diario, dalla piu' vecchia."""
    async with srv.get_session() as s:
        return list((await s.execute(select(ClanDiary).where(ClanDiary.clan_id == clan_id).order_by(ClanDiary.id))).scalars())


async def found(srv: Any, tag: str, name: str, captain: str) -> str | None:
    """Crea un clan con `captain` Capoclan (livelli sociale e militare 1): la fondazione spetta agli Immortali."""
    if not tag.strip() or " " in tag.strip():
        return "bad_tag"
    if await clan_by_tag(srv, tag):
        return "tag_taken"
    if (row := await _character_row(srv, captain)) is None:
        return "no_such_player"
    if await membership(srv, row[0]):
        return "target_in_clan"
    async with srv.get_session() as s:
        clan = Clan(tag=_key(tag), name=name, titles={})
        s.add(clan)
        await s.flush()
        s.add(ClanMember(clan_id=clan.id, name_key=_key(row[0]), name=row[0], account_id=row[1], social_level=1,
                         military_level=1, is_captain=True))
        await s.commit()
    await sync_online(srv, row[0])
    return None


async def disband(srv: Any, tag: str) -> str | None:
    """Scioglie un clan (e ne toglie i membri)."""
    clan = await clan_by_tag(srv, tag)
    if clan is None:
        return "no_such_clan"
    names = [m.name for m in await members(srv, clan.id)]
    async with srv.get_session() as s:  # niente cascade garantita su SQLite: si cancella a mano
        await s.execute(delete(ClanMember).where(ClanMember.clan_id == clan.id))
        await s.execute(delete(ClanDiary).where(ClanDiary.clan_id == clan.id))
        await s.execute(delete(Clan).where(Clan.id == clan.id))
        await s.commit()
    for n in names:
        await sync_online(srv, n)
    return None


async def add_member(srv: Any, clan: Clan, name: str, mercenary: bool = False) -> str | None:
    """Aggiunge un personaggio come aspirante (o mercenario: sociale 9, militare 2 se c'e' posto nel Cerchio di Guerra)."""
    if (row := await _character_row(srv, name)) is None:
        return "no_such_player"
    if await membership(srv, row[0]):
        return "target_in_clan"
    c = await _counts(srv, clan.id)
    if c["total"] >= balance.max_members:
        return "clan_full"
    if not mercenary and c["aspirants"] >= balance.max_aspirants:
        return "too_many_aspirants"
    async with srv.get_session() as s:  # un solo personaggio per profilo di gioco
        others = {r for r in (await s.execute(select(ClanMember.account_id))).scalars() if r is not None}
    if row[1] in others and not mercenary:
        return "same_account"
    social, military = rules.ASPIRANT, rules.ASPIRANT
    if mercenary:
        social = rules.MERCENARY_SOCIAL
        military = rules.MERCENARY_MILITARY if c["military_circle"] < balance.max_circle else rules.ASPIRANT
    async with srv.get_session() as s:
        s.add(ClanMember(clan_id=clan.id, name_key=_key(row[0]), name=row[0], account_id=row[1], social_level=social,
                         military_level=military, mercenary=mercenary))
        await s.commit()
    await sync_online(srv, row[0])
    return None


async def remove_member(srv: Any, name: str) -> str | None:
    """Toglie `name` dal suo clan (e i voti che lo indicavano)."""
    found_ = await membership(srv, name)
    if found_ is None:
        return "target_not_member"
    m = found_[0]
    async with srv.get_session() as s:
        await s.execute(delete(ClanMember).where(ClanMember.id == m.id))
        for other in (await s.execute(select(ClanMember).where(ClanMember.vote == m.name))).scalars():
            other.vote = None
        await s.commit()
    await sync_online(srv, m.name)
    return None


async def _level_refusal(srv: Any, clan: Clan, m: ClanMember, level: int, social: bool) -> str | None:
    """Perche' il membro `m` non puo' passare a `level` (sociale o militare), o `None` se puo'."""
    if m.mercenary:
        return "mercenary_fixed"
    if not 1 <= level <= rules.ASPIRANT:
        return "bad_level"
    if social and m.is_captain and level != 1:
        return "captain_level"
    c = await _counts(srv, clan.id)
    current = m.social_level if social else m.military_level
    if level == current:
        return None
    if social and level == rules.ASPIRANT and c["aspirants"] >= balance.max_aspirants:
        return "too_many_aspirants"
    if rules.in_circle(level) and not rules.in_circle(current) and c["social_circle" if social else "military_circle"] >= balance.max_circle:
        return "circle_full"
    if social and level == 1 and c["commanders"] >= balance.max_commanders:
        return "too_many_commanders"
    return None


async def set_level(srv: Any, clan: Clan, name: str, level: int, kind: str) -> str | None:
    """Cambia il livello sociale o militare di un membro, rispettando i limiti del manuale."""
    found_ = await membership(srv, name)
    if found_ is None or found_[1].id != clan.id:
        return "target_not_member"
    m = found_[0]
    social = kind == rules.SOCIAL
    if refusal := await _level_refusal(srv, clan, m, level, social):
        return refusal
    async with srv.get_session() as s:
        row = await s.get(ClanMember, m.id)
        assert row is not None
        if social:
            row.social_level = level
        else:
            row.military_level = level
        await s.commit()
    await sync_online(srv, m.name)
    return None


async def set_title(srv: Any, clan: Clan, kind: str, level: int, title: str) -> None:
    """Imposta il titolo di un livello (sostituisce quello di prima)."""
    async with srv.get_session() as s:
        row = await s.get(Clan, clan.id)
        assert row is not None
        titles = {k: dict(v) for k, v in row.titles.items()}  # nuova struttura: il JSON non vede le mutazioni
        titles.setdefault(kind, {})[str(level)] = title
        row.titles = titles
        await s.commit()
    for m in await members(srv, clan.id):
        await sync_online(srv, m.name)


async def set_shout(srv: Any, clan: Clan, text: str) -> None:
    """Imposta l'urlo di clan."""
    async with srv.get_session() as s:
        row = await s.get(Clan, clan.id)
        assert row is not None
        row.shout = text
        await s.commit()


async def set_vote(srv: Any, member: ClanMember, candidate: str) -> str | None:
    """Esprime (o cambia) il voto per un comandante."""
    found_ = await membership(srv, candidate)
    if found_ is None or found_[1].id != member.clan_id or found_[0].social_level != 1:
        return "bad_candidate"
    async with srv.get_session() as s:
        row = await s.get(ClanMember, member.id)
        assert row is not None
        row.vote = found_[0].name
        await s.commit()
    return None


async def mark_diary_read(srv: Any, member: ClanMember, upto: int) -> None:
    """Segna come lette le note fino all'id `upto`."""
    async with srv.get_session() as s:
        row = await s.get(ClanMember, member.id)
        assert row is not None
        row.diary_read = max(row.diary_read, upto)
        await s.commit()


async def add_glory(srv: Any, clan: Clan, delta: int) -> int:
    """Cambia la gloria (mai sotto zero) e aggiorna il record; ritorna il nuovo valore."""
    async with srv.get_session() as s:
        row = await s.get(Clan, clan.id)
        assert row is not None
        row.glory = cap_counter(max(0, row.glory + delta), "glory", f"clan {row.tag}")  # mai sotto zero; colonna a 32 bit
        row.glory_record = max(row.glory_record, row.glory)
        await s.commit()
        return row.glory


async def run_election(srv: Any, clan: Clan) -> str | None:
    """Capoclan eletto: chi ha piu' voti dal cerchio di comando (pareggio o nessun voto: nessun cambio)."""
    ms = await members(srv, clan.id)
    tally = Counter(m.vote for m in ms if m.vote and rules.in_circle(m.social_level))
    top = tally.most_common(2)
    if not top or (len(top) > 1 and top[0][1] == top[1][1]):
        return None
    winner = next((m for m in ms if m.name == top[0][0] and m.social_level == 1), None)
    if winner is None or winner.is_captain:
        return None
    async with srv.get_session() as s:
        for m in ms:
            row = await s.get(ClanMember, m.id)
            assert row is not None
            row.is_captain = m.id == winner.id
        await s.commit()
    for m in ms:
        await sync_online(srv, m.name)
    return winner.name


async def startup_maintenance(srv: Any, today: datetime | None = None) -> None:
    """Al riavvio: toglie i mercenari, le appartenenze senza personaggio e, di sabato, elegge i Capiclan (8.4.3, 8.4.4)."""
    today = today or datetime.now(UTC)
    async with srv.get_session() as s:
        names = list((await s.execute(select(ClanMember.name).where(ClanMember.mercenary.is_(True)))).scalars())
        await s.execute(delete(ClanMember).where(ClanMember.mercenary.is_(True)))
        # personaggi cancellati con l'estensione spenta (il nucleo non conosce `clan_member`): senza personaggio non c'e' appartenenza
        await s.execute(delete(ClanMember).where(ClanMember.name_key.not_in(select(func.lower(PlayerCharacter.name)))))
        await s.commit()
    for n in names:
        await sync_online(srv, n)
    if today.weekday() == 5:
        for clan, _ in await all_clans(srv):
            if winner := await run_election(srv, clan):
                await diary_add(srv, clan.id, srv.i18n.t("commands.clan.diary.captain", name=winner))
