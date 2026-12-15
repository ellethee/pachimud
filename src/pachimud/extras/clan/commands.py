"""Comandi di clan: `cllista`, `clinfo`, `clurlo`, `clesci`, `cldiario`, `cldico`,
`noclan`, `claggiungi`, `clmercenario`, `clvoto`, `cltitolo`, `clcambia`, `cltogli`, piu' i comandi degli Immortali per
fondare e sciogliere un clan e cambiarne la gloria (la fondazione e' una concessione degli Immortali).

Fortezze, banca dei punti esperienza, premi e oggetti/mob di clan non sono implementati (guerre, giostre e spedizioni sono le estensioni `clanwar`, `joust` ed `expedition`)."""

from __future__ import annotations

from typing import Any

from pachimud.character.character import Character
from pachimud.character.creature import Creature
from pachimud.character.enums import Position
from pachimud.api import IMPLEMENTOR, async_command, requires_level
from pachimud.extras.clan.models import Clan, ClanMember
from pachimud.extras.clan import rules, service

from pachimud.common.helpers.numbers import is_int, is_uint

GROUP = "clan"
GROUP_DESCRIPTION = "Clan"
P = f"commands.{GROUP}"
KINDS = {"sociale": rules.SOCIAL, "social": rules.SOCIAL, "militare": rules.MILITARY, "military": rules.MILITARY}
"""Parole per il tipo di livello (italiano e inglese)."""


def _srv(ch: Creature) -> Any:
    return ch.srv


async def _ctx(ch: Creature, max_level: int = rules.ASPIRANT) -> tuple[ClanMember, Clan] | None:
    """Membro e clan di `ch`, se ha almeno il livello sociale `max_level` (1 e' il piu' alto); altrimenti lo dice e ritorna `None`."""
    found = await service.membership(_srv(ch), ch.name) if isinstance(ch, Character) else None
    if found is None:
        ch.message(ch.t(f"{P}.errors.not_in_clan"))
    elif found[0].social_level > max_level:
        ch.message(ch.t(f"{P}.errors.level"))
    else:
        return found
    return None


def _note(ch: Creature, key: str, **params: Any) -> str:
    """Testo di una nota del diario, nella lingua predefinita del server."""
    return _srv(ch).i18n.t(f"{P}.diary.{key}", **params)


def _fail(ch: Creature, key: str | None, ok: str, **params: Any) -> bool:
    """Dice l'errore `key` o il messaggio `ok`; vero se e' andato a buon fine."""
    ch.message(ch.t(f"{P}.errors.{key}") if key else ch.t(f"{P}.{ok}", **params))
    return key is None


def _title(clan: Clan, kind: str, level: int) -> str:
    return clan.titles.get(kind, {}).get(str(level), "")


@async_command("clanlist", min_position=Position.DEAD, aliases=("cllista",))
async def clanlist(character: Creature, *_: str) -> None:
    """Elenca i clan, con sigla, membri e gloria. (cllista)
    usage: clanlist
    """
    clans = await service.all_clans(_srv(character))
    if not clans:
        character.message(character.t(f"{P}.list.none"))
        return
    character.tell(character.t(f"{P}.list.header"), *(
        character.t(f"{P}.list.row", tag=c.tag.upper(), name=c.name, members=n, glory=c.glory, record=c.glory_record)
        for c, n in clans))


@async_command("claninfo", min_position=Position.DEAD, aliases=("clinfo",))
async def claninfo(character: Creature, *_: str) -> None:
    """Informazioni sul proprio clan e sulla propria posizione. (clinfo)
    usage: claninfo
    """
    if (ctx := await _ctx(character)) is None:
        return
    me, clan = ctx
    srv, t = _srv(character), character.t
    people = await service.members(srv, clan.id)
    notes = await service.diary(srv, clan.id)
    lines = [t(f"{P}.info.header", name=clan.name, tag=clan.tag.upper()),
             t(f"{P}.info.glory", glory=clan.glory, record=clan.glory_record),
             t(f"{P}.info.bank", xp=clan.xp_bank),
             t(f"{P}.info.members", members=len(people)),
             t(f"{P}.info.diary", notes=len(notes), unread=sum(n.id > me.diary_read for n in notes)),
             t(f"{P}.info.you", social=me.social_level, military=me.military_level,
               social_title=_title(clan, rules.SOCIAL, me.social_level), military_title=_title(clan, rules.MILITARY, me.military_level))]
    if me.is_captain:
        lines.append(t(f"{P}.info.captain_you"))
    if me.vote and rules.in_circle(me.social_level):
        lines.append(t(f"{P}.info.vote", name=me.vote))
    for m in people:
        lines.append(t(f"{P}.info.member", name=m.name, social=m.social_level, military=m.military_level,
                       flag=t(f"{P}.info.captain") if m.is_captain else t(f"{P}.info.mercenary") if m.mercenary else ""))
    character.tell(*lines)


@async_command("clanleave", min_position=Position.DEAD, aliases=("clesci",))
async def clanleave(character: Creature, *_: str) -> None:
    """Abbandona il proprio clan. (clesci)
    usage: clanleave
    """
    if (ctx := await _ctx(character)) is None:
        return
    clan = ctx[1]
    await service.remove_member(_srv(character), character.name)
    await service.diary_add(_srv(character), clan.id, _note(character, "left", name=character.name))
    character.message(character.t(f"{P}.leave.done", clan=clan.name))


@async_command("clanadd", min_position=Position.DEAD, aliases=("claggiungi",))
async def clanadd(character: Creature, *words: str) -> None:
    """Aggiunge un personaggio al clan come aspirante (livello sociale 1 o 2). (claggiungi)
    usage: clanadd <nome>
    """
    if (ctx := await _ctx(character, 2)) is None:
        return
    if not words:
        character.message(character.t(f"{P}.errors.who"))
        return
    if _fail(character, await service.add_member(_srv(character), ctx[1], words[0]), "add.done", name=words[0]):
        await service.diary_add(_srv(character), ctx[1].id, _note(character, "added", name=words[0].capitalize()))


@async_command("clanmerc", min_position=Position.DEAD, aliases=("clmercenario",))
async def clanmerc(character: Creature, *words: str) -> None:
    """Aggiunge un personaggio come mercenario fino al prossimo riavvio (livello sociale 1 o 2). (clmercenario)
    usage: clanmerc <nome>
    """
    if (ctx := await _ctx(character, 2)) is None:
        return
    if not words:
        character.message(character.t(f"{P}.errors.who"))
        return
    if _fail(character, await service.add_member(_srv(character), ctx[1], words[0], mercenary=True), "merc.done", name=words[0]):
        await service.diary_add(_srv(character), ctx[1].id, _note(character, "mercenary", name=words[0].capitalize()))


@async_command("clanremove", min_position=Position.DEAD, aliases=("cltogli",))
async def clanremove(character: Creature, *words: str) -> None:
    """Toglie un membro dal clan, anche se non e' collegato (comandanti). (cltogli)
    usage: clanremove <nome>
    """
    if (ctx := await _ctx(character, 1)) is None:
        return
    me, clan = ctx
    if not words:
        character.message(character.t(f"{P}.errors.who"))
        return
    target = await service.membership(_srv(character), words[0])
    if target is None or target[1].id != clan.id:
        character.message(character.t(f"{P}.errors.target_not_member"))
    elif target[0].id == me.id:
        character.message(character.t(f"{P}.errors.use_leave"))
    elif target[0].is_captain:
        character.message(character.t(f"{P}.errors.is_captain"))
    elif _fail(character, await service.remove_member(_srv(character), target[0].name), "remove.done", name=target[0].name):
        await service.diary_add(_srv(character), clan.id, _note(character, "removed", name=target[0].name))


@async_command("clanlevel", min_position=Position.DEAD, aliases=("clcambia",))
async def clanlevel(character: Creature, *words: str) -> None:
    """Cambia il livello sociale o militare di un membro (comandanti). (clcambia)
    usage: clanlevel <nome> <livello 1-10> <sociale|militare>
    """
    if (ctx := await _ctx(character, 1)) is None:
        return
    if len(words) < 3 or not is_uint(words[1]) or words[2].lower() not in KINDS:
        character.message(character.t(f"{P}.level.usage"))
        return
    kind, level = KINDS[words[2].lower()], int(words[1])
    if _fail(character, await service.set_level(_srv(character), ctx[1], words[0], level, kind), "level.done", name=words[0], level=level):
        await service.diary_add(_srv(character), ctx[1].id, _note(character, kind, name=words[0].capitalize(), level=level))


@async_command("clantitle", min_position=Position.DEAD, aliases=("cltitolo",))
async def clantitle(character: Creature, *words: str) -> None:
    """Imposta il titolo di un livello di clan, anche con codici colore (comandanti). (cltitolo)
    usage: clantitle <livello 1-10> <sociale|militare> <titolo>
    """
    if (ctx := await _ctx(character, 1)) is None:
        return
    if len(words) < 3 or not is_uint(words[0]) or words[1].lower() not in KINDS or not 1 <= int(words[0]) <= rules.ASPIRANT:
        character.message(character.t(f"{P}.title.usage"))
        return
    kind, level, text = KINDS[words[1].lower()], int(words[0]), " ".join(words[2:])
    await service.set_title(_srv(character), ctx[1], kind, level, text)
    await service.diary_add(_srv(character), ctx[1].id, _note(character, "title", kind=kind, level=level, title=text))
    character.message(character.t(f"{P}.title.done", level=level, title=text))


@async_command("clanvote", min_position=Position.DEAD, aliases=("clvoto",))
async def clanvote(character: Creature, *words: str) -> None:
    """Vota un comandante come Capoclan (livello sociale 1 o 2). (clvoto)
    usage: clanvote <nome>
    """
    if (ctx := await _ctx(character, 2)) is None:
        return
    if not words:
        character.message(character.t(f"{P}.errors.who"))
        return
    _fail(character, await service.set_vote(_srv(character), ctx[0], words[0]), "vote.done", name=words[0].capitalize())


@async_command("clanshout", min_position=Position.RESTING, aliases=("clurlo",))
async def clanshout(character: Creature, *words: str) -> None:
    """Urla l'urlo del clan a tutti, o (il Capoclan) lo imposta. (clurlo)
    usage: clanshout | clanshout imposta <testo>
    """
    if (ctx := await _ctx(character)) is None:
        return
    me, clan = ctx
    if words and words[0].lower() in ("imposta", "set"):
        if not me.is_captain:
            character.message(character.t(f"{P}.errors.captain_only"))
        elif len(words) < 2:
            character.message(character.t(f"{P}.shout.usage"))
        else:
            await service.set_shout(_srv(character), clan, " ".join(words[1:]))
            character.message(character.t(f"{P}.shout.set"))
        return
    if not clan.shout:
        character.message(character.t(f"{P}.shout.none"))
        return
    for pc in list(getattr(_srv(character), "pcs", {}).values()):
        if (person := getattr(pc, "character", None)) is not None:
            person.tell(person.t(f"{P}.shout.said", name=character.name, clan=clan.name, text=clan.shout))


@async_command("clansay", min_position=Position.DEAD, aliases=("cldico",))
async def clansay(character: Creature, *words: str) -> None:
    """Parla a tutti i membri del clan collegati (aspiranti esclusi); serve gloria 30. (cldico)
    usage: clansay <frase>
    """
    if (ctx := await _ctx(character, rules.ASPIRANT - 1)) is None:
        return
    if ctx[1].glory < rules.GLORY_FOR_CHANNEL:
        character.message(character.t(f"{P}.errors.glory", glory=rules.GLORY_FOR_CHANNEL))
    elif "noclan" in getattr(character, "preferences", []):
        character.message(character.t(f"{P}.errors.listening_off"))
    elif not words:
        character.message(character.t(f"{P}.say.what"))
    else:
        text = " ".join(words)
        for pc in list(getattr(_srv(character), "pcs", {}).values()):
            p = getattr(pc, "character", None)
            if p is not None and p.clan_id == ctx[1].tag and (p.clan_social or 99) < rules.ASPIRANT and "noclan" not in p.preferences:
                p.tell(p.t(f"{P}.say.said", name=character.name, text=text))


@async_command("noclan", min_position=Position.DEAD)
async def noclan(character: Creature, *_: str) -> None:
    """Disattiva o riattiva l'ascolto del canale di clan.
    usage: noclan
    """
    if (ctx := await _ctx(character, rules.ASPIRANT - 1)) is None:
        return
    prefs = character.preferences if isinstance(character, Character) else []
    on = "noclan" not in prefs
    if isinstance(character, Character):
        character.preferences = [*prefs, "noclan"] if on else [p for p in prefs if p != "noclan"]  # riassegnata: il dirty tracking non vede le mutazioni
    character.message(character.t(f"{P}.channel.{'muted' if on else 'listening'}"))


@async_command("clandiary", min_position=Position.DEAD, aliases=("cldiario",))
async def clandiary(character: Creature, *words: str) -> None:
    """Legge il diario di clan (la prima nota non letta, la nota <n>, o `letto`); il Capoclan vi scrive con `scrivi`. (cldiario)
    usage: clandiary [n | letto | scrivi]
    """
    if (ctx := await _ctx(character, rules.ASPIRANT - 1)) is None:
        return
    me, clan = ctx
    srv, t = _srv(character), character.t
    notes = await service.diary(srv, clan.id)
    arg = words[0].lower() if words else ""
    if arg in ("scrivi", "write"):
        if not me.is_captain:
            character.message(t(f"{P}.errors.captain_only"))
        elif (player := getattr(character, "player", None)) is not None and (text := await player.edit_text(t(f"{P}.diary.intro"), max_length=2000)):
            await service.diary_add(srv, clan.id, _note(character, "captain_note", text=text))
            character.message(t(f"{P}.diary.written"))
    elif arg in ("letto", "read"):
        await service.mark_diary_read(srv, me, notes[-1].id if notes else 0)
        character.message(t(f"{P}.diary.all_read"))
    elif is_uint(arg):
        if not 1 <= int(arg) <= len(notes):
            character.message(t(f"{P}.diary.no_note"))
        else:
            n = notes[int(arg) - 1]
            character.tell(t(f"{P}.diary.note", n=int(arg), total=len(notes), date=f"{n.created_at:%d/%m/%Y}", text=n.text))
    elif arg:
        character.message(t(f"{P}.diary.usage"))
    elif not (unread := [n for n in notes if n.id > me.diary_read]):
        character.message(t(f"{P}.diary.none_unread"))
    else:
        n = unread[0]
        await service.mark_diary_read(srv, me, n.id)
        character.tell(t(f"{P}.diary.note", n=notes.index(n) + 1, total=len(notes), date=f"{n.created_at:%d/%m/%Y}", text=n.text))


# --- Immortali ---------------------------------------------------------------------------------------------------------


@async_command("clanfound", min_position=Position.DEAD)
@requires_level(IMPLEMENTOR)
async def clanfound(character: Creature, *words: str) -> None:
    """Immortali: fonda un clan con un Capoclan (gli altri membri li aggiunge lui con `clanadd`).
    usage: clanfound <sigla> <capoclan> <nome del clan>
    """
    if len(words) < 3:
        character.message(character.t(f"{P}.found.usage"))
    else:
        _fail(character, await service.found(_srv(character), words[0], " ".join(words[2:]), words[1]), "found.done", tag=words[0])


@async_command("clandisband", min_position=Position.DEAD)
@requires_level(IMPLEMENTOR)
async def clandisband(character: Creature, *words: str) -> None:
    """Immortali: scioglie un clan.
    usage: clandisband <sigla>
    """
    if not words:
        character.message(character.t(f"{P}.found.usage_disband"))
    else:
        _fail(character, await service.disband(_srv(character), words[0]), "found.disbanded", tag=words[0])


@async_command("clanglory", min_position=Position.DEAD)
@requires_level(IMPLEMENTOR)
async def clanglory(character: Creature, *words: str) -> None:
    """Immortali: aggiunge (o toglie, con un numero negativo) punti gloria a un clan.
    usage: clanglory <sigla> <punti>
    """
    clan = await service.clan_by_tag(_srv(character), words[0]) if words else None
    if len(words) < 2 or not is_int(words[1]):
        character.message(character.t(f"{P}.found.usage_glory"))
    elif clan is None:
        character.message(character.t(f"{P}.errors.no_such_clan"))
    else:
        glory = await service.add_glory(_srv(character), clan, int(words[1]))
        await service.diary_add(_srv(character), clan.id, _note(character, "glory", delta=f"{int(words[1]):+d}", glory=glory))
        character.message(character.t(f"{P}.found.glory", tag=clan.tag.upper(), glory=glory))
