"""Lo stato delle quest di zona di un personaggio (`Character.quests`) e le regole per avviarle, farle avanzare e completarle.

Le funzioni lavorano sul dizionario del personaggio (che si salva da solo: `quests` e' fra le collezioni persistenti) e sul registro
`QuestBook`; i messaggi sono in `quest.*` dei cataloghi."""

from __future__ import annotations

import time
from typing import TYPE_CHECKING, Any, cast

from .registry import get_book
from .schema import LoaderQuest, QuestObjective
from pachimud import objectives

if TYPE_CHECKING:
    from pachimud.character.character import Character

NONE, ACTIVE, READY, DONE = "none", "active", "ready", "done"
"""Gli stati di una quest per un personaggio (condizione `quest:` dei trigger)."""
STATES = (NONE, ACTIVE, READY, DONE)


def _store(ch: "Character") -> dict[str, Any]:
    """Il dizionario delle quest del personaggio, con le chiavi che servono."""
    q = ch.quests
    q.setdefault("active", {})
    q.setdefault("done", {})
    return q


def _carried(ch: "Character", vnum: int) -> list[Any]:
    """Gli oggetti con quel vnum in inventario o addosso."""
    return [o for o in (*ch.inventory, *ch.equipped.values()) if o.vnum == vnum]


def _remove(ch: "Character", item: Any) -> None:
    """Toglie un oggetto dall'inventario o da dove e' indossato."""
    if item in ch.inventory:
        ch.inventory.remove(item)
        return
    for pos, worn in list(ch.equipped.items()):
        if worn is item:
            from pachimud.character.equipment import unequip  # in funzione: rompe un ciclo di import

            unequip(ch, pos)  # toglie anche i suoi `APPLY_*`


def objective_done(ch: "Character", quest: LoaderQuest, obj: QuestObjective) -> bool:
    """L'obiettivo e' raggiunto: i contatori di `kill`/`deliver` e le spunte di `visit`/`talk` stanno nello stato; `bring` guarda
    l'inventario in questo momento."""
    if obj.type == "bring":
        return len(_carried(ch, obj.object or -1)) >= obj.count
    entry = _store(ch)["active"].get(quest.id)
    return bool(entry) and entry["progress"].get(obj.id, 0) >= obj.count


def is_ready(ch: "Character", quest: LoaderQuest) -> bool:
    """Tutti gli obiettivi sono raggiunti."""
    return all(objective_done(ch, quest, o) for o in quest.objectives)


def state_of(ch: "Character", quest_id: str, quest: LoaderQuest | None = None) -> str:
    """`ready` (in corso con tutti gli obiettivi fatti), `active`, `done` (completata e non in corso) o `none`."""
    q = _store(ch)
    if quest_id in q["active"]:
        quest = quest or get_book(ch.srv).quests.get(quest_id)
        return READY if quest is not None and is_ready(ch, quest) else ACTIVE
    return DONE if quest_id in q["done"] else NONE


def start_error(ch: "Character", quest: LoaderQuest) -> str | None:
    """Perche' non si puo' avviare la quest (chiave `quest.start.<chiave>`) oppure `None`."""
    if quest.id in _store(ch)["active"]:
        return "already_active"
    req = quest.requires
    if ch.level < req.level:
        return "level"
    if req.classes and not ({c.lower() for c in req.classes} & {c.lower() for c in (*ch.levels, ch.class_id or "")}):
        return "class"
    if any(qid not in _store(ch)["done"] for qid in req.quests):
        return "quests"
    return None


def start(ch: "Character", quest: LoaderQuest) -> bool:
    """Avvia la quest (azzera il progresso se la si rigioca); `False` se i requisiti non ci sono o e' gia' in corso."""
    if start_error(ch, quest) is not None:
        return False
    _store(ch)["active"][quest.id] = {"progress": {}, "started": time.time()}
    ch.dirty = True
    ch.message(ch.t("quest.started", name=quest.name))
    if quest.auto_complete:
        _auto(ch, quest)
    return True


def abandon(ch: "Character", quest: LoaderQuest) -> bool:
    """Toglie la quest da quelle in corso (il progresso si perde)."""
    if _store(ch)["active"].pop(quest.id, None) is None:
        return False
    ch.dirty = True
    ch.message(ch.t("quest.abandoned", name=quest.name))
    return True


def advance(ch: "Character", quest: LoaderQuest, objective_id: str, amount: int = 1) -> bool:
    """Aggiunge `amount` al progresso di un obiettivo di una quest in corso (senza superare `count`); `False` se non c'e' o era gia' fatto."""
    entry = _store(ch)["active"].get(quest.id)
    obj = next((o for o in quest.objectives if o.id == objective_id), None)
    if entry is None or obj is None or obj.type == "bring":
        return False
    have = entry["progress"].get(obj.id, 0)
    if have >= obj.count:
        return False
    entry["progress"][obj.id] = min(obj.count, have + amount)
    ch.dirty = True
    text = obj.text or ch.t(f"quest.objective.{obj.type}", count=obj.count, mob=obj.mob, object=obj.object, room=obj.room)
    ch.message(ch.t("quest.progress", name=quest.name, text=text, done=entry["progress"][obj.id], total=obj.count))
    if is_ready(ch, quest):
        if quest.auto_complete:
            _auto(ch, quest)
        else:
            ch.message(ch.t("quest.ready", name=quest.name))
    return True


def _auto(ch: "Character", quest: LoaderQuest) -> None:
    """Completa una quest `auto_complete` se ha gli obiettivi fatti."""
    if is_ready(ch, quest):
        complete(ch, quest)


def complete(ch: "Character", quest: LoaderQuest) -> bool:
    """Completa la quest se e' in corso e gli obiettivi ci sono: toglie gli oggetti `consume`, da' i premi (solo la prima volta, salvo
    `repeat_rewards`) e la segna fatta; `False` se non e' pronta."""
    q = _store(ch)
    if quest.id not in q["active"] or not is_ready(ch, quest):
        return False
    for obj in quest.objectives:
        if obj.type == "bring" and obj.consume:
            for item in _carried(ch, obj.object or -1)[: obj.count]:
                _remove(ch, item)
    first = quest.id not in q["done"]
    del q["active"][quest.id]
    done = q["done"].setdefault(quest.id, {"count": 0, "last": 0})
    done["count"] += 1
    done["last"] = time.time()
    ch.dirty = True
    ch.message(ch.t("quest.completed", name=quest.name))
    if quest.complete_message:
        ch.message(quest.complete_message)
    if first or quest.repeat_rewards:
        _reward(ch, quest)
    if first and max(ch.levels.values(), default=ch.level) >= 6:  # AVVENTURIERO: quest di zona dal livello 6, solo la prima volta

        objectives.add(ch, "zone_quests")
    if refresh_legend(ch):
        ch.message(ch.t("quest.legend"))
    return True


def _reward(ch: "Character", quest: LoaderQuest) -> None:
    """Esperienza (con le regole di `gain_exp`), monete e oggetti della quest."""
    from pachimud.character.leveling import gain_exp  # in funzione: rompe un ciclo di import

    r = quest.rewards
    if r.experience:
        ch.message(ch.t("quest.reward.exp", exp=r.experience))
        gain_exp(ch, r.experience)
    if r.gold:
        ch.gold += r.gold
        ch.message(ch.t("quest.reward.gold", gold=r.gold))
    for vnum in r.objects:
        try:
            item = cast(Any, ch.srv).object_manager.get_new_instance(vnum)
        except ValueError:
            continue
        ch.inventory.append(item)
        ch.message(ch.t("quest.reward.object", object=item.short_description))


def is_legend(ch: "Character", done_ids: set[str] | None = None) -> bool:
    """Ha completato tutte le quest con `legend` (e ce n'e' almeno una)."""
    need = get_book(ch.srv).legend_ids
    return bool(need) and need <= (done_ids if done_ids is not None else set(_store(ch)["done"]))


def refresh_legend(ch: "Character") -> bool:
    """Se e' una Leggenda che non lo era mai stata segna `legend` (resta anche se poi decade); ritorna vero se e' appena diventata tale."""
    q = _store(ch)
    if is_legend(ch) and not q.get("legend"):
        q["legend"] = True
        ch.dirty = True

        objectives.once(ch, "legend")  # LEGGENDA
        return True
    return False


def on_kill(killer: Any, victim: Any) -> None:
    """Un mob e' stato ucciso: avanzano gli obiettivi `kill` di chi l'ha ucciso e dei compagni di gruppo presenti in stanza."""
    from pachimud.character.character import Character  # in funzione: rompe un ciclo di import
    from pachimud.fight.combat import group_members  # in funzione: rompe un ciclo di import

    vnum = getattr(victim, "vnum", None)
    if vnum is None:
        return
    members = group_members(killer) if killer.grouped else [killer]
    for who in {id(m): m for m in (killer, *members)}.values():
        if isinstance(who, Character) and who.quests.get("active"):
            _progress(who, "kill", mob=vnum)


def on_enter(ch: Any, room: Any) -> None:
    """Un giocatore e' entrato in una stanza: avanzano gli obiettivi `visit` di quella stanza."""
    from pachimud.character.character import Character  # in funzione: rompe un ciclo di import

    if isinstance(ch, Character) and ch.quests.get("active"):
        _progress(ch, "visit", room=room.vnum)


def _progress(ch: "Character", kind: str, **match: int) -> None:
    """Fa avanzare di uno gli obiettivi di tipo `kind` delle quest in corso che combaciano con `match` (`mob=`, `room=`)."""
    book = get_book(ch.srv)
    for qid in list(_store(ch)["active"]):
        if (quest := book.quests.get(qid)) is None:
            continue
        for obj in quest.objectives:
            if obj.type == kind and all(getattr(obj, k) == v for k, v in match.items()):
                advance(ch, quest, obj.id)


def is_target(viewer: Any, mob: Any) -> bool:
    """`mob` e' un bersaglio di `viewer`: la vittima della sua missione in corso (un mob generato solo se e' il suo) o un mob di un obiettivo
    `kill`/`talk`/`deliver` ancora da fare di una quest in corso."""
    if not isinstance(getattr(viewer, "quests", None), dict) or not getattr(mob, "is_mob", False):
        return False
    mission = (getattr(viewer, "missions", None) or {}).get("active")
    if mission and mission.get("kind") == "mob" and mission.get("target") == mob.vnum and not mission.get("killed"):
        if not mission.get("generated") or mob.ext.get("mission_owner") == viewer.name:
            return True
    active = viewer.quests.get("active", {})
    book = get_book(viewer.srv).quests if active else {}
    for qid in active:
        quest = book.get(qid)
        if quest and any(o.mob == mob.vnum and o.type in ("kill", "talk", "deliver") and not objective_done(viewer, quest, o)
                         for o in quest.objectives):
            return True
    return False
