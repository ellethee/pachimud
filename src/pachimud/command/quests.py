"""Quest di zona e missioni (manuale del giocatore 9.5, 9.10, 10.1.2): `quest`, `mission` (`missione`) e `legends` (`leggende`).

I nomi italiani sono alias in `definitions/commands/aliases.it.yaml`; le regole stanno in `quest/state.py` e `quest/missions.py` (`docs/quest.md`)."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select

from pachimud.character.character import Character
from pachimud.character.creature import Creature
from pachimud.quest import missions, state
from pachimud.quest.registry import get_book
from pachimud.quest.schema import LoaderQuest

from .registry import async_command, command
from pachimud.character.models import PlayerCharacter

GROUP = "quest"
GROUP_DESCRIPTION = "Quest e missioni"
P = f"commands.{GROUP}"
MISSION_WORDS = ("chiedo", "completa", "tempo", "info", "rifiuto", "statistiche", "lista", "compro")
"""I sotto-comandi di `missione` (l'ordine e' quello del manuale); basta l'inizio, se non e' ambiguo."""


def _pc(ch: Creature) -> Character | None:
    """Il personaggio se e' un giocatore, altrimenti `None` (i mob non hanno quest)."""
    return ch if isinstance(ch, Character) and ch.player is not None else None


def _objective_line(ch: Character, quest: LoaderQuest) -> list[str]:
    """Le righe degli obiettivi di una quest con lo stato (fatto o conteggio)."""
    entry = ch.quests.get("active", {}).get(quest.id, {})
    lines = []
    for obj in quest.objectives:
        text = obj.text or ch.t(f"quest.objective.{obj.type}", count=obj.count, mob=obj.mob, object=obj.object, room=obj.room)
        done = state.objective_done(ch, quest, obj)
        have = obj.count if done else entry.get("progress", {}).get(obj.id, 0)
        lines.append(ch.t(f"{P}.quest.objective", mark="x" if done else " ", text=text, done=have, total=obj.count))
    return lines


@command("quest")
def quest(character: Creature, *words: str) -> None:
    """Quest di zona: `quest lista` (completate e in corso) e `quest info [quest]` (obiettivi e avanzamento).
    usage: quest [lista | info [quest]]
    """
    ch = _pc(character)
    if ch is None:
        return
    sub = words[0].lower() if words else "lista"
    if sub in ("assegna", "assign", "chiudi", "close"):
        _divine_admin(ch, sub in ("assegna", "assign"), words[1:])
    elif "dico".startswith(sub) and sub:
        _divine_text(ch)
    elif "gruppo".startswith(sub) and sub:
        _divine_group(ch)
    elif "lista".startswith(sub) or "list".startswith(sub):
        _quest_list(ch)
    elif "info".startswith(sub):
        _quest_info(ch, " ".join(words[1:]))
    else:
        ch.message(ch.t(f"{P}.quest.usage"))


def _divine(ch: Character) -> dict[str, Any] | None:
    """La quest divina in corso (`{"text", "by", "group": [nomi]}`), se c'e'."""
    return ch.quests.get("divine")


def _divine_text(ch: Character) -> None:
    """`quest dico`: cosa ti hanno chiesto gli Immortali."""
    found = _divine(ch)
    ch.message(ch.t(f"{P}.quest.divine.text", text=found["text"], by=found["by"]) if found else ch.t(f"{P}.quest.divine.none"))


def _divine_group(ch: Character) -> None:
    """`quest gruppo`: chi condivide con te la quest divina."""
    found = _divine(ch)
    ch.message(ch.t(f"{P}.quest.divine.group", names=", ".join(found["group"])) if found else ch.t(f"{P}.quest.divine.none"))


def _online(ch: Character, name: str) -> Character | None:
    """Il giocatore connesso con quel nome (minuscole e maiuscole non contano)."""
    pcs = (getattr(p, "character", None) for p in list(ch.srv.pcs.values()))  # type: ignore[attr-defined]
    return next((c for c in pcs if c is not None and c.name.lower() == name.lower()), None)


def _divine_admin(ch: Character, assign: bool, words: tuple[str, ...]) -> None:
    """Immortali: `quest assegna <giocatore> <testo>` da' una quest divina al giocatore e al suo gruppo presente;
    `quest chiudi <giocatore> [esperienza] [monete]` la chiude per tutti quelli che la condividono, con i premi a ognuno."""
    from pachimud.character.character import cap_counter  # in funzione: rompe un ciclo di import
    from pachimud.character.leveling import gain_exp
    from pachimud.character.saving import is_immortal
    from pachimud.common.helpers.numbers import is_uint
    from pachimud.fight.combat import group_members

    if not is_immortal(ch):
        ch.message(ch.t(f"{P}.quest.usage"))
        return
    target = _online(ch, words[0]) if words else None
    if target is None:
        ch.message(ch.t(f"{P}.quest.divine.nobody"))
    elif assign:
        text = " ".join(words[1:]).strip()
        if not text:
            ch.message(ch.t(f"{P}.quest.divine.usage"))
            return
        team = [target, *(m for m in group_members(target) if m is not target and isinstance(m, Character))] if target.grouped else [target]
        names = [m.name for m in team]
        for member in team:
            member.quests["divine"] = {"text": text, "by": ch.name, "group": names}
            member.dirty = True
            member.message(member.t(f"{P}.quest.divine.given", text=text, by=ch.name))
        ch.message(ch.t(f"{P}.quest.divine.assigned", names=", ".join(names)))
    elif (found := _divine(target)) is None:
        ch.message(ch.t(f"{P}.quest.divine.none_for", player=target.name))
    else:
        exp = int(words[1]) if len(words) > 1 and is_uint(words[1]) else 0
        gold = int(words[2]) if len(words) > 2 and is_uint(words[2]) else 0
        for name in found["group"]:
            member = _online(ch, name)
            if member is None or _divine(member) != found:  # chi e' uscito dal gioco la tiene finche' non rientra
                continue
            del member.quests["divine"]
            member.gold = cap_counter(member.gold + gold, "gold", member.name)
            member.dirty = True
            member.message(member.t(f"{P}.quest.divine.done", exp=exp, gold=gold))
            gain_exp(member, exp)
        ch.message(ch.t(f"{P}.quest.divine.closed", names=", ".join(found["group"])))


def _quest_list(ch: Character) -> None:
    """`quest lista`: le quest di zona completate e quelle in corso."""
    book = get_book(ch.srv).quests
    done, active = ch.quests.get("done", {}), ch.quests.get("active", {})
    lines = [ch.t(f"{P}.quest.done_header")]
    lines += [ch.t(f"{P}.quest.done_line", name=book[q].name if q in book else q, count=d["count"]) for q, d in done.items()] or [ch.t(f"{P}.quest.none")]
    if active:
        lines.append(ch.t(f"{P}.quest.active_header"))
        lines += [ch.t(f"{P}.quest.active_line", name=book[q].name if q in book else q) for q in active]
    ch.tell(*lines)


def _quest_info(ch: Character, wanted: str) -> None:
    """`quest info [quest]`: descrizione e obiettivi di una quest in corso (tutte se non si dice quale)."""
    book = get_book(ch.srv).quests
    found = [book[q] for q in ch.quests.get("active", {}) if q in book]
    if wanted:
        found = [q for q in found if q.id.lower() == wanted.lower() or q.name.lower().startswith(wanted.lower())]
    if not found:
        ch.message(ch.t(f"{P}.quest.no_active"))
        return
    lines: list[str] = []
    for q in found:
        lines += [ch.t(f"{P}.quest.title", name=q.name), *([q.description] if q.description else []), *_objective_line(ch, q)]
    ch.tell(*lines)


@command("mission")
def mission(character: Creature, *words: str) -> None:
    """Missioni degli assegnatari (da livello 6): `missione chiedo|completa|tempo|info|rifiuto|statistiche|lista|compro <premio>`.
    usage: mission chiedo|completa|tempo|info|rifiuto|statistiche|lista|compro <premio>
    """
    ch = _pc(character)
    if ch is None:
        return
    word = words[0].lower() if words else ""
    matches = [w for w in MISSION_WORDS if w == word] or [w for w in MISSION_WORDS if word and w.startswith(word)]
    if len(matches) != 1:
        ch.message(ch.t(f"{P}.mission.usage"))
        return
    missions.expire(ch)
    _MISSION[matches[0]](ch, *words[1:])


def _here(ch: Character, key: str = "no_giver") -> tuple[Any, Any] | None:
    """L'assegnatario nella stanza, oppure il messaggio `key` e `None`."""
    found = missions.giver_here(ch)
    if found is None:
        ch.message(ch.t(f"{P}.mission.{key}"))
    return found


def _ask(ch: Character, *_: str) -> None:
    """`missione chiedo`."""
    if (found := _here(ch)) is None:
        return
    mob, giver = found
    result = missions.ask(ch, mob, giver)
    if result != "asked":
        left = missions.minutes(missions.cooldown_left(ch, giver))
        ch.message(ch.t(f"{P}.mission.refused.{result}", level=giver.min_level, minutes=left))
        return
    current = missions.active(ch) or {}
    line, hint = missions.describe(ch, current)
    ch.tell(ch.t(f"{P}.mission.asked", giver=mob.short_description, minutes=giver.time_limit_minutes), line, *([hint] if hint else []))


def _complete(ch: Character, *_: str) -> None:
    """`missione completa`: davanti all'assegnatario che l'ha data."""
    if (found := _here(ch)) is None:
        return
    mob, giver = found
    current = missions.active(ch)
    if not current:
        ch.message(ch.t(f"{P}.mission.none"))
    elif current["giver"] != mob.vnum:
        ch.message(ch.t(f"{P}.mission.other_giver"))
    elif not missions.complete(ch, giver):
        ch.message(ch.t(f"{P}.mission.not_done"))


def _time(ch: Character, *_: str) -> None:
    """`missione tempo`: da quanto e' in missione e quanto resta, oppure quando potra' chiederne una."""
    current = missions.active(ch)
    if current:
        spent = missions.minutes(missions.now() - current["started"])
        ch.tell(ch.t(f"{P}.mission.time_spent", minutes=spent), ch.t(f"{P}.mission.time_left", minutes=missions.minutes(current["deadline"] - missions.now())))
        return
    givers = get_book(ch.srv).givers.values()
    left = max((missions.cooldown_left(ch, g) for g in givers), default=0)
    ch.message(ch.t(f"{P}.mission.time_wait", minutes=missions.minutes(left)) if left else ch.t(f"{P}.mission.time_free"))


def _info(ch: Character, *_: str) -> None:
    """`missione info`: la missione in corso."""
    current = missions.active(ch)
    if not current:
        ch.message(ch.t(f"{P}.mission.none"))
        return
    line, hint = missions.describe(ch, current)
    ch.tell(line, *([hint] if hint else []), ch.t(f"{P}.mission.how_to_refuse"))


def _refuse(ch: Character, *_: str) -> None:
    """`missione rifiuto`."""
    lost = missions.refuse(ch)
    ch.message(ch.t(f"{P}.mission.none") if lost is None else ch.t(f"{P}.mission.refused_by_you", points=lost))


def _stats(ch: Character, *_: str) -> None:
    """`missione statistiche`."""
    m = ch.missions
    ch.tell(ch.t(f"{P}.mission.stats_header"), ch.t(f"{P}.mission.stats_points", points=missions.points(ch), max=missions.MAX_POINTS),
            ch.t(f"{P}.mission.stats_done", done=m.get("done", 0), mob=m.get("done_mob", 0), object=m.get("done_object", 0)),
            ch.t(f"{P}.mission.stats_failed", failed=m.get("failed", 0), refused=m.get("refused", 0)))


def _list(ch: Character, *_: str) -> None:
    """`missione lista`: i premi acquistabili dall'assegnatario presente."""
    if (found := _here(ch)) is None:
        return
    mob, giver = found
    lines = [ch.t(f"{P}.mission.list_header", giver=mob.short_description)]
    lines += [ch.t(f"{P}.mission.list_line", price=r.price, name=r.name, id=r.id) for r in giver.rewards] or [ch.t(f"{P}.mission.list_empty")]
    ch.tell(*lines, ch.t(f"{P}.mission.list_footer"))


def _buy(ch: Character, *words: str) -> None:
    """`missione compro <premio>`."""
    if (found := _here(ch)) is None:
        return
    if not words:
        ch.message(ch.t(f"{P}.mission.buy_usage"))
        return
    result = missions.buy(ch, found[1], words[0])
    if result != "bought":
        ch.message(ch.t(f"{P}.mission.buy_{result}"))


_MISSION = {"chiedo": _ask, "completa": _complete, "tempo": _time, "info": _info, "rifiuto": _refuse, "statistiche": _stats, "lista": _list, "compro": _buy}


@async_command("legends")
async def legends(character: Creature, *_: str) -> None:
    """Elenca le Leggende: chi ha completato tutte le quest di zona e chi lo era e ora ha quest nuove da fare.
    usage: legends
    """
    ch = _pc(character)
    if ch is None:
        return

    need = get_book(ch.srv).legend_ids
    async with ch.srv.get_session() as session:  # type: ignore[attr-defined]
        rows = (await session.execute(select(PlayerCharacter.name, PlayerCharacter.quests))).all()
    saved = {name: quests or {} for name, quests in rows}
    for p in getattr(ch.srv, "pcs", {}).values():  # chi e' connesso ha lo stato piu' recente in memoria
        if getattr(p, "character", None) is not None:
            saved[p.character.name] = p.character.quests
    current, decayed = [], []
    for name in sorted(saved):
        quests = saved[name]
        is_now = bool(need) and need <= set(quests.get("done", {}))
        if is_now:
            current.append(name)
        elif quests.get("legend"):
            decayed.append(name)
    ch.tell(ch.t(f"{P}.legends.current"), *(current or [ch.t(f"{P}.legends.nobody")]), ch.t(f"{P}.legends.decayed"), *(decayed or [ch.t(f"{P}.legends.nobody")]))
