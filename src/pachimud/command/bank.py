"""Banca (`bank`): `deposit`, `withdraw` e `balance` nelle stanze con il flag `BANK`.

Si possono tenere in banca al massimo 40000 monete per livello (fino al 39); chi ha una classe con `poverty_below` (i monaci, sotto il 40) non puo' avere
ricchezze personali."""

import logging
from collections.abc import Awaitable, Callable, Mapping
from typing import Any

from pachimud.common.helpers.local_text import text_for
from pachimud.common.helpers.online import online_characters
from pachimud.character.character import MAX_COUNTER, Character
from pachimud.character.classes.abilities import classes_of
from pachimud.character.creature import Creature
from pachimud.character import banking

from pachimud.shop import keeper

from .registry import async_command, command
from pachimud.common.helpers.numbers import is_int, is_uint
from sqlalchemy import func, select, update
from pachimud.character.models import PlayerCharacter
from pachimud.server.instance import get_server
from pachimud import objectives
from pachimud.fight.combat import group_members
from pachimud.common.helpers.target import get_character_target
from pachimud.trigger import engine

GROUP = "bank"
GROUP_DESCRIPTION = "Banca"
PER_LEVEL = 40000
"""Monete per livello che la banca custodisce (`GetMaxLevel(ch)*40000`)."""
UNLIMITED_FROM = 40
"""Dal livello 40 non c'e' piu' un tetto."""
BOX_PRICE = 2_000_000
"""Costo della cassetta di sicurezza."""
BOX_SLOTS = 2
"""Oggetti che custodisce la cassetta base. shortcut: le estensioni (rune, obiettivi) non esistono ancora."""
P = f"commands.{GROUP}"
log = logging.getLogger(__name__)


def _in_bank(ch: Creature) -> bool:
    """La stanza e' una banca (flag `BANK`); altrimenti "non puoi farlo qui"."""
    if "BANK" in {f.upper() for f in getattr(ch.room, "flags", ())}:
        return True
    ch.message(ch.t(f"{P}.errors.not_here"))
    return False


def bank_cap(levels: dict[str, int], default_level: int = 1) -> int | None:
    """Il tetto in banca di chi ha questi livelli per classe, o `None` se non ne ha (livello 40 in su)."""
    top = max(levels.values(), default=default_level)
    return None if top >= UNLIMITED_FROM else top * PER_LEVEL


def cannot_hold_wealth(levels: dict[str, int], classes: Mapping[str, Any]) -> bool:
    """Chi ha una classe con `poverty_below` (i voti del monaco: 40) non puo' avere ricchezze personali finche' il suo livello piu' alto
    e' sotto quel valore; `classes` sono le definizioni delle classi per id."""
    top = max(levels.values(), default=0)
    return any((c := classes.get(cid)) is not None and c.poverty_below is not None and top < c.poverty_below for cid in levels)


def _limit(ch: Creature) -> int | None:
    """Il tetto in banca per `ch`, o `None` se non ne ha."""
    return bank_cap(ch.levels, ch.level)


def _refuse_monk(ch: Creature) -> bool:
    if cannot_hold_wealth(ch.levels, classes_of(ch)):
        ch.message(ch.t(f"{P}.errors.monk"))
        return True
    return False


def _amount(words: tuple[str, ...]) -> int:
    """`atoi` della prima parola: 0 se non e' un numero."""
    first = words[0] if words else ""
    return int(first) if is_int(first) else 0


async def _save(ch: Character) -> None:
    await ch.save_instance()  # subito: il saldo non si perde con un crash


def _refund_excess(ch: Character) -> None:
    """Il saldo oltre il tetto torna in tasca (`GET_BANK > level*40000`)."""
    if (cap := _limit(ch)) is not None and ch.bank_gold > cap:
        ch.message(ch.t(f"{P}.errors.cap_lowered"))
        back = min(ch.bank_gold - cap, MAX_COUNTER - ch.gold)  # la borsa ha il tetto a 32 bit: quello che non ci sta resta in banca
        ch.gold += back
        ch.bank_gold -= back


def _is_amount(words: tuple[str, ...]) -> bool:
    """Il primo argomento e' un numero (monete); altrimenti e' il nome di un oggetto per la cassetta di sicurezza."""
    return bool(words) and is_int(words[0])


async def _box_move(ch: Character, word: str, *, putting: bool) -> None:
    """`deposit`/`withdraw` di un oggetto: dall'inventario alla cassetta di sicurezza o viceversa."""
    box = ch.safe_box
    source = ch.inventory if putting else box
    if box is None:
        ch.message(ch.t(f"{P}.errors.no_safebox"))
    elif putting and len(box) >= BOX_SLOTS:
        ch.message(ch.t(f"{P}.errors.box_full", slots=BOX_SLOTS))
    elif (item := keeper.find_item(source or [], word, ch)) is None:
        ch.message(ch.t(f"{P}.errors.no_item"))
    elif putting and item.no_drop:
        ch.message(ch.t(f"{P}.errors.cannot_part", object=item.short_description))
    else:
        (ch.inventory if putting else box).remove(item)
        (box if putting else ch.inventory).append(item)
        ch.message(ch.t(f"{P}.safebox.{'put' if putting else 'taken'}", object=item.short_description))
    await _save(ch)


@async_command("deposit")
async def deposit(character: Character, *words: str) -> None:
    """Versa monete in banca, o un oggetto nella cassetta di sicurezza. usage: deposit <monete|oggetto>"""
    ch, money = character, _amount(words)
    if not isinstance(ch, Character) or not _in_bank(ch):
        return
    if words and not _is_amount(words):
        await _box_move(ch, words[0], putting=True)
        return
    _refund_excess(ch)
    cap = _limit(ch)
    if _refuse_monk(ch):
        pass
    elif money > ch.gold:
        ch.message(ch.t(f"{P}.errors.not_enough"))
    elif money <= 0:
        ch.message(ch.t(f"{P}.errors.go_away"))
    elif cap is not None and money + ch.bank_gold > cap:
        ch.message(ch.t(f"{P}.errors.regulations", cap=PER_LEVEL))
    elif money + ch.bank_gold > MAX_COUNTER:  # oltre la colonna a 32 bit il di piu' sparirebbe
        ch.message(ch.t(f"{P}.errors.bank_full"))
    else:
        ch.gold -= money
        ch.bank_gold += money
        ch.tell(ch.t(f"{P}.deposit.thanks"), ch.t(f"{P}.balance.show", balance=ch.bank_gold))
    await _save(ch)


@async_command("withdraw")
async def withdraw(character: Character, *words: str) -> None:
    """Ritira monete dalla banca, o un oggetto dalla cassetta di sicurezza. usage: withdraw <monete|oggetto>"""
    ch, money = character, _amount(words)
    if not isinstance(ch, Character) or not _in_bank(ch):
        return
    if words and not _is_amount(words):
        await _box_move(ch, words[0], putting=False)
        return
    _refund_excess(ch)
    if _refuse_monk(ch):
        pass
    elif money > ch.bank_gold:
        ch.message(ch.t(f"{P}.errors.not_enough_bank"))
    elif money <= 0:
        ch.message(ch.t(f"{P}.errors.go_away"))
    elif money + ch.gold > MAX_COUNTER:  # oltre la colonna a 32 bit il di piu' sparirebbe
        ch.message(ch.t(f"{P}.errors.purse_full"))
    else:
        ch.gold += money
        ch.bank_gold -= money
        ch.tell(ch.t(f"{P}.withdraw.thanks"), ch.t(f"{P}.balance.show", balance=ch.bank_gold))
    await _save(ch)


@async_command("balance")
async def balance(character: Character, *_: str) -> None:
    """Dice quanto hai in banca."""
    ch = character
    if not isinstance(ch, Character) or not _in_bank(ch):
        return
    _refund_excess(ch)
    ch.message(ch.t(f"{P}.balance.show", balance=ch.bank_gold))
    await _save(ch)


def _online(ch: Character, name: str) -> Character | None:
    """Il personaggio `name` (senza badare alle maiuscole) se e' nel mondo: connesso o link dead."""
    srv, wanted = ch.srv, name.lower()
    found = online_characters(srv)
    found += [c for c, _ in srv.linkdead.values()]
    return next((c for c in found if c.name.lower() == wanted), None)


async def _deliver(ch: Character, name: str, amount: int) -> tuple[str, int, bool] | str:
    """Mette `amount` monete sul conto di `name`, connesso o no. Ritorna `(nome, monete arrivate, stesso profilo)` oppure la chiave di
    errore (`no_such_player`, `self`, `receiver`) senza aver toccato nulla. Il costo si decide qui perche' dipende dal profilo."""

    def check(owner: str, account: int, levels: dict[str, int], balance: int, classes: Mapping[str, Any]) -> tuple[int, bool] | str:
        """`(arrivo, stesso profilo)` o l'errore se il conto del beneficiario non puo' riceverlo."""
        if owner.lower() == ch.name.lower():
            return "self"
        same = account == ch.account_id
        net = amount - banking.transfer_fee(amount, same)
        cap = bank_cap(levels)
        cap = MAX_COUNTER if cap is None else min(cap, MAX_COUNTER)  # anche senza tetto di livello: il conto offline si scrive sulla riga
        if cannot_hold_wealth(levels, classes) or balance + net > cap:
            return "receiver"
        return net, same

    async def settle(credit_it: Callable[[], Awaitable[None]]) -> None:
        """Addebita e salva chi paga PRIMA, poi accredita; se l'accredito fallisce rimborsa (un guasto del DB non crea mai monete)."""
        ch.bank_gold -= amount
        try:
            await _save(ch)
        except Exception:
            ch.bank_gold += amount
            raise
        try:
            await credit_it()
        except Exception:
            ch.bank_gold += amount
            try:
                await _save(ch)
            except Exception:
                log.exception("credit: rimborso di %s non salvato", ch.name)
            raise

    async def credit_online(target: Character, net: int) -> None:
        target.bank_gold += net
        try:
            await _save(target)
        except Exception:
            target.bank_gold -= net
            raise
        target.message(target.t(f"{P}.credit.received", player=ch.name, amount=net))

    if (target := _online(ch, name)) is not None:
        outcome = check(target.name, target.account_id, target.levels, target.bank_gold, classes_of(target))
        if isinstance(outcome, str):
            return outcome
        net = outcome[0]
        # mentre si salva chi paga il beneficiario puo' uscire: si ricerca al momento di accreditare
        found_name = target.name
    else:
        async with get_server().get_session() as session:
            row = (await session.execute(select(PlayerCharacter).where(func.lower(PlayerCharacter.name) == name.lower()))).scalar_one_or_none()
        if row is None:
            return "no_such_player"
        outcome = check(row.name, row.account_id, row.class_levels, row.bank_gold, get_server().class_manager.classes)
        if isinstance(outcome, str):
            return outcome
        net = outcome[0]
        found_name = row.name

    async def credit_it() -> None:
        if (now := _online(ch, found_name)) is not None:  # entrato (o rientrato) nel frattempo: l'istanza viva, non la riga
            await credit_online(now, net)
            return
        async with get_server().get_session() as session:
            await session.execute(update(PlayerCharacter).where(PlayerCharacter.name == found_name)
                                  .values(bank_gold=PlayerCharacter.bank_gold + net))
            await session.commit()

    await settle(credit_it)
    return found_name, net, outcome[1]


@async_command("credit")
async def credit(character: Character, *words: str) -> None:
    """Accredita monete dal tuo conto a quello di un altro personaggio (`accredito`), con un costo trattenuto dalla somma.
    usage: credit <monete> <beneficiario>
    """
    ch, amount = character, _amount(words)
    if not isinstance(ch, Character) or not _in_bank(ch):
        return
    _refund_excess(ch)
    if len(words) < 2 or amount <= 0:
        ch.message(ch.t(f"{P}.credit.usage"))
    elif _refuse_monk(ch):
        pass
    elif amount > ch.bank_gold:
        ch.message(ch.t(f"{P}.errors.not_enough_bank"))
    elif banking.transfers_left(ch.transfer_day, ch.transfer_count) <= 0:
        ch.message(ch.t(f"{P}.credit.daily_limit", limit=banking.DAILY_TRANSFERS))
    else:
        outcome = await _deliver(ch, words[1], amount)
        if isinstance(outcome, str):
            ch.message(ch.t(f"{P}.credit.errors.{outcome}"))
        else:
            name, net, same = outcome
            if ch.transfer_day != (day := banking.today()):
                ch.transfer_day, ch.transfer_count = day, 0
            ch.transfer_count += 1

            objectives.add(ch, "bank_credits")  # BANCARIO
            ch.tell(ch.t(f"{P}.credit.ok"), ch.t(f"{P}.credit.taken", amount=amount), ch.t(f"{P}.credit.sent", player=name, amount=net),
                    ch.t(f"{P}.credit.fee", fee=amount - net), ch.t(f"{P}.balance.show", balance=ch.bank_gold))
    await _save(ch)


@async_command("safebox")
async def safebox(character: Character, *words: str) -> None:
    """Mostra la tua cassetta di sicurezza (`cassetta`), o la compra con `cassetta acquista`.
    usage: safebox [acquista]
    """
    ch = character
    if not isinstance(ch, Character) or not _in_bank(ch):
        return
    if words and words[0].lower() in ("acquista", "buy"):
        if ch.safe_box is not None:
            ch.message(ch.t(f"{P}.errors.box_owned"))
        elif ch.gold < BOX_PRICE:
            ch.message(ch.t(f"{P}.errors.box_no_money", price=BOX_PRICE))
        else:
            ch.gold -= BOX_PRICE
            ch.safe_box = []
            if max(ch.levels.values(), default=ch.level) >= 21:  # SVIZZERO: cassetta di sicurezza con livello >= 21

                objectives.add(ch, "safeboxes")
            ch.message(ch.t(f"{P}.safebox.bought", price=BOX_PRICE, slots=BOX_SLOTS))
    elif ch.safe_box is None:
        ch.message(ch.t(f"{P}.safebox.none", price=BOX_PRICE))
    else:
        items = [f"  {text_for(ch, o.short_description)}" for o in ch.safe_box] or [ch.t(f"{P}.safebox.empty")]
        ch.tell(ch.t(f"{P}.safebox.header", used=len(ch.safe_box), slots=BOX_SLOTS), *items)
    await _save(ch)


@async_command("statement")
async def statement(character: Character, *_: str) -> None:
    """Il quadro bancario completo (`rendiconto`): saldo, tetto, accrediti di oggi e cassetta di sicurezza.
    usage: statement
    """
    ch = character
    if not isinstance(ch, Character) or not _in_bank(ch):
        return
    _refund_excess(ch)
    cap = _limit(ch)
    used = banking.DAILY_TRANSFERS - banking.transfers_left(ch.transfer_day, ch.transfer_count)
    lines = [ch.t(f"{P}.statement.header"), ch.t(f"{P}.balance.show", balance=ch.bank_gold),
             ch.t(f"{P}.statement.cap", cap=cap) if cap is not None else ch.t(f"{P}.statement.no_cap"),
             ch.t(f"{P}.statement.transfers", used=used, limit=banking.DAILY_TRANSFERS)]
    if ch.safe_box is None:
        lines.append(ch.t(f"{P}.safebox.none", price=BOX_PRICE))
    else:
        lines += [ch.t(f"{P}.safebox.header", used=len(ch.safe_box), slots=BOX_SLOTS),
                  *([f"  {text_for(ch, o.short_description)}" for o in ch.safe_box] or [ch.t(f"{P}.safebox.empty")])]
    ch.tell(*lines)
    await _save(ch)


def _payee(ch: Creature, word: str) -> Creature | None:
    """Il compagno di gruppo o il seguace di `ch` chiamato `word` (o `ch` stesso se `word` e' il suo nome)."""

    wanted = word.lower()
    return next((c for c in (ch, *group_members(ch), *ch.followers) if c.name.lower().startswith(wanted)), None)


@command("pay")
def pay(character: Creature, *words: str) -> None:
    """Paga monete a un mob (`pago`), per conto proprio o di un compagno di gruppo, di un seguace o di tutto il gruppo.
    usage: pay <mob> <monete> [personaggio|seguace|gruppo]
    """

    ch = character
    amount = int(words[1]) if len(words) > 1 and is_uint(words[1]) else 0
    if len(words) < 2 or amount <= 0:
        ch.message(ch.t(f"{P}.pay.usage"))
        return
    mob = get_character_target(ch, words[0])
    behalf = words[2] if len(words) > 2 else ""
    payee = None if behalf.lower() in ("", "gruppo", "group") else _payee(ch, behalf)
    if mob is None or not mob.is_mob:
        ch.message(ch.t(f"{P}.pay.no_mob"))
    elif behalf and payee is None and behalf.lower() not in ("gruppo", "group"):
        ch.message(ch.t(f"{P}.pay.no_payee", who=behalf))
    elif ch.gold < amount:
        ch.message(ch.t(f"{P}.errors.not_enough"))
    else:
        ch.gold -= amount
        mob.gold += amount
        if behalf.lower() in ("gruppo", "group"):
            names = ", ".join(m.name for m in group_members(ch)) or ch.name
            ch.message(ch.t(f"{P}.pay.group", mob=mob.name, amount=amount, who=names))
        elif payee is not None and payee is not ch:
            ch.message(ch.t(f"{P}.pay.for", mob=mob.name, amount=amount, who=payee.name))
        else:
            ch.message(ch.t(f"{P}.pay.self", mob=mob.name, amount=amount))
        if mob.is_awake:

            engine.fire(mob, "bribe", ch, str(amount))  # come `give monete`: i mob che vendono un passaggio rispondono al trigger
