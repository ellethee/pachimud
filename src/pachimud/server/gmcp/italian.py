"""GMCP del client grafico italiano (nomi e campi in italiano), in piu' dei pacchetti di PachiMud.

Il client si riconosce da `Core.Supports.*` con un pacchetto solo suo (`Char.Affects`, `World.Time`...), da `Core.Hello` o da
un `*.Get` (`Char.Status.Get`...): da allora `Player.gmcp_italian` e' vero e questo modulo manda i pacchetti, anche senza
`Core.Supports`. `Char.Vitals`, `Char.Status` e `Room.Info` mantengono i campi di PachiMud e ne aggiungono altri (un solo
pacchetto, nessun duplicato). Vedi `docs/gmcp.md`."""

from __future__ import annotations

import re
import unicodedata
import zlib
from typing import TYPE_CHECKING, Any

from pachimud.character.enums import Sex
from pachimud.character.equipment import equip_bonus, mods_mask
from pachimud.character.race.enums import ResistanceFlags
from pachimud.character.saving import max_level
from pachimud.hooks import GMCP_PACKAGES, VITALS_FIELDS
from pachimud.fight.combat import armor_class, group_members, tables
from pachimud.fight.immunity import holds_immune
from pachimud.object.enums import ObjectWearPosition as P

if TYPE_CHECKING:
    from pachimud.character.character import Character
    from pachimud.character.creature import Creature
    from pachimud.object.object import Object
    from pachimud.server.player import Player

ALIGNMENTS = ("Veramente, veramente, cattiv{o}", "Cattivissim{o}", "Disgustos{o}", "Un po' irritante", "Ti senti bilanciat{o}", "Garbat{o}",
              "Dolce e premuros{o}", "Veramente buon{o}", "Cosi' buon{o} da star male")
ALIGNMENT_LIMITS = (-900, -500, -351, -100, 100, 350, 500, 900)
"""Soglie dell'allineamento: <= -900, <= -500, <= -351, <= -100, <= 100, <= 350, <= 500, <= 900, oltre."""
ARMOR = ("indifeso", "leggermente difeso", "difeso", "ben difeso", "protetto", "ben protetto", "corazzato", "ben corazzato",
         "molto ben corazzato", "maledettamente corazzato", "corazzato come un dragone", "incredibilmente corazzato",
         "corazzato come una semi-divinita'", "corazzato come una divinita'")
ARMOR_LIMITS = (90, 70, 50, 30, 10, -10, -30, -50, -90, -120, -150, -180, -210)
"""CA minima di ogni fascia (la CA scende con le armature, 100 = nudo): quelle fino a -90, le altre nel
loro prolungamento (soglie scelte da noi)."""
BONUS = ("piuttosto scarso", "scarso", "normale", "non male", "buono", "maledettamente buono", "eccezionalmente buono", "incredibilmente buono")
BONUS_LIMITS = (-4, 0, 2, 4, 7, 10, 14)
"""Bonus minimo di ogni fascia di `b_colpire` e `b_danno` (soglie scelte da noi)."""
CONDITIONS = ((100, "eccellente"), (90, "contuso"), (75, "graffiato"), (50, "tagliato"), (30, "ferito"), (15, "sanguinante"), (5, "terribile"))
"""Percentuale di vita minima -> `stato` di un nemico; sotto il 5% `squarciato`."""
LANGUAGE_NAMES = {
    "common": "comune", "elvish": "elfico", "halfling": "halfling", "dwarvish": "nanico", "orcish": "orchesco", "giantish": "gigante",
    "ogre": "orco", "gnomish": "runico", "necromantic": "necromantico", "draconic": "draconico", "reptilian": "rettiloide",
    "planar": "extra-planare", "ancient": "antico", "mixed": "misto",
}
"""Id della lingua -> nome minuscolo che il client mostra."""
HOUR_WORDS = ((21, "notte"), (18, "sera"), (12, "pomeriggio"), (7, "mattina"), (5, "alba"), (0, "notte"))
"""Ora di gioco minima -> parola di `World.Time.ora` (le parole non sono tutte note: `pomeriggio` e' l'unica vista)."""
BUFFS = (("SANCTUARY", "S"), ("FIRESHIELD", "F"), ("HASTE", "V"), ("MIRROR_IMAGE", "X"), ("INVISIBLE", "I"), ("TRUE_SIGHT", "T"),
         ("WATER_BREATH", "B"), ("PROT_ENERGY_DRAIN", "R"))
"""Effetti -> lettera di `Char.Groups.flags` (maiuscola attivo, minuscola in scadenza), nell'ordine di priorita' del client."""
SLOTS = {
    P.LIGHT: "luce", P.FINGER_L: "dito sx", P.FINGER_R: "dito dx", P.NECK_1: "collo 1", P.NECK_2: "collo 2", P.BODY: "corpo", P.HEAD: "testa",
    P.LEGS: "gambe", P.FEET: "piedi", P.HANDS: "mani", P.ARMS: "braccia", P.SHIELD: "scudo", P.ABOUT: "avvolto", P.WAIST: "vita",
    P.WRIST_R: "polso dx", P.WRIST_L: "polso sx", P.WIELD: "impugnato", P.HOLD: "afferrato", P.BACK: "schiena", P.EAR_R: "orecchio dx",
    P.EAR_L: "orecchio sx", P.EYES: "occhi", P.LOADED: "incoccato", P.FACE: "viso", P.WEAR_DUAL_WIELD: "seconda arma",
}
"""Slot di equipaggiamento -> nome che il client mostra; l'ordine dei primi 23 e' quello degli indici di `Char.Eq.Get`."""
OBJECT_TYPES = {
    "LIGHT": "LUCE", "SCROLL": "PERGAMENA", "WAND": "BACCHETTA", "STAFF": "BASTONE", "WEAPON": "ARMA", "FIREWEAPON": "ARMA DA LANCIO",
    "MISSILE": "PROIETTILE", "TREASURE": "TESORO", "ARMOR": "ARMATURA", "POTION": "POZIONE", "FOUNTAIN": "FONTANA", "TRASH": "SPAZZATURA",
    "TRAP": "TRAPPOLA", "CONTAINER": "CONTENITORE", "NOTE": "NOTA", "DRINKCON": "CONTENITORE DI LIQUIDI", "KEY": "CHIAVE", "FOOD": "CIBO",
    "MONEY": "MONETE", "PEN": "PENNA", "BOAT": "IMBARCAZIONE", "AUDIO": "SONORO", "BOARD": "BACHECA", "TREE": "ALBERO", "ROCK": "ROCCIA",
    "RAW_MATERIAL": "MATERIA PRIMA", "PROCESSED_MATERIAL": "MATERIA LAVORATA", "CRAFTED": "OGGETTO COSTRUITO", "MERCHANT": "OGGETTO DA MERCANTE",
    "LIFESAVER": "SALVA VITA", "MOUNT_FOOD": "CIBO CAVALCATURA PERSONALE", "BOOK": "LIBRO", "CORPSE": "CADAVERE", "PORTAL": "PORTALE",
    "FURNISHING": "ELEMENTO D'ARREDO", "PRECIOUS": "PREZIOSO", "ALCHEMY": "COMPOSTO ALCHEMICO", "OINTMENT": "UNGUENTO",
}
"""Tipo di oggetto -> nome in maiuscolo (come `Char.Eq.tipo` del log); gli altri sono `ALTRO`."""
RESISTANCES = {
    ResistanceFlags.FIRE: "FUOCO", ResistanceFlags.COLD: "FREDDO", ResistanceFlags.LIGHTNING: "ELETTRICITA'", ResistanceFlags.ENERGY: "ENERGIA",
    ResistanceFlags.BASH: "ARMI SMUSSATE", ResistanceFlags.PIERCE: "ARMI A PUNTA", ResistanceFlags.SLASH: "ARMI DA TAGLIO",
    ResistanceFlags.ACID: "ACIDO", ResistanceFlags.POISON: "VELENO", ResistanceFlags.NEGATIVE: "RISUCCHIO", ResistanceFlags.CHARM: "INCANTARE",
}
"""`ResistanceFlags` -> nome di `Char.Sri`; `BLOCCO` viene da `holds_immune`; SONNO, GAS, ELEMENTI, SILENZIO e VORPAL nel gioco non li concede niente."""
DEATH_BODY = 1
"""`Char.Death.tipo`: 1 corpo, 2 ossa, 3 resti, 4 tentacolo (PachiMud lascia sempre il cadavere)."""


def thousands(value: int) -> str:
    """`164448` -> `"164.448"` (monete ed esperienza sono stringhe col punto delle migliaia)."""
    return f"{value:,}".replace(",", ".")


def _band(value: int, limits: tuple[int, ...], descending: bool = False) -> int:
    """Indice della fascia di `value`: il numero di soglie `limits` raggiunte (`descending`: soglie decrescenti, vale `>=`)."""
    return sum(value >= lim if descending else value >= lim for lim in limits)


def _gender(text: str, sex: Sex) -> str:
    """`{o}` -> `o` (`a` per una donna) e, per una donna, `difeso`/`protetto`/`corazzato` al femminile."""
    female = sex == Sex.FEMALE
    text = text.replace("{o}", "a" if female else "o")
    return re.sub(r"\b(difes|protett|corazzat)o\b", r"\1a", text) if female else text


def alignment_text(ch: Creature) -> str:
    """`allineamento`: una delle nove fasce, al maschile o al femminile."""
    index = sum(ch.alignment > lim for lim in ALIGNMENT_LIMITS)
    return _gender(ALIGNMENTS[index], ch.sex)


def armor_text(ch: Creature) -> str:
    """`armatura`: una delle 14 fasce, dalla CA (`armor_class`)."""
    ac = armor_class(ch)
    index = next((i for i, lim in enumerate(ARMOR_LIMITS) if ac >= lim), len(ARMOR_LIMITS))
    return _gender(ARMOR[index], ch.sex)


def hit_bonus(ch: Creature) -> int:
    """Il bonus al colpire: dalla forza, dagli effetti e dagli oggetti."""
    return (tables(ch).tohit(ch.strength) if ch.strength else 0) + sum(m.get("hitroll", 0) for m in ch.affect_mods.values()) + equip_bonus(ch, "HITROLL", "HITNDAM")


def damage_bonus(ch: Creature) -> int:
    """Il bonus al danno: dalla forza, dagli effetti e dagli oggetti."""
    return (tables(ch).todam(ch.strength) if ch.strength else 0) + sum(m.get("damroll", 0) for m in ch.affect_mods.values()) + equip_bonus(ch, "DAMROLL", "HITNDAM")


def bonus_text(value: int) -> str:
    """`b_colpire`/`b_danno`: la fascia testuale del bonus."""
    return BONUS[_band(value, BONUS_LIMITS)]


def condition_text(creature: Creature) -> str:
    """`stato` di un nemico dalla percentuale di vita."""
    percent = 100 * creature.hit_points_current // max(1, creature.hit_points_max)
    return next((word for limit, word in CONDITIONS if percent >= limit), "squarciato")


def plain_name(name: str) -> str:
    """Nome dell'icona di un effetto: minuscolo, senza accenti ne' apostrofi (`protezione dall'acido` -> `protezione dall acido`)."""
    text = unicodedata.normalize("NFKD", name.lower()).encode("ascii", "ignore").decode()
    return " ".join(re.sub(r"[^a-z0-9 ]", " ", text).split())


def hour_word(hour: int) -> str:
    """`World.Time.ora`: la parola dell'ora di gioco."""
    return next(word for start, word in HOUR_WORDS if hour >= start)


def object_type(item: Object) -> str:
    """`tipo` di un oggetto in maiuscolo (`ARMATURA`, `ARMA`...), `ALTRO` se non ha un nome."""
    return OBJECT_TYPES.get(str(item.proto.object_type), "ALTRO")


def vitals_extra(character: Character) -> dict[str, Any]:
    """I campi di `Char.Vitals`, piu' quelli delle estensioni (`an`/`an_max`: anime del Necromante)."""
    data = {
        "pf": character.hit_points_current, "pf_max": character.hit_points_max, "mn": character.mana_current, "mn_max": character.mana_max,
        "mv": character.move_current, "mv_max": character.move_max, }
    for fn in list(VITALS_FIELDS.values()):
        data |= fn(character)
    return data


def status_extra(character: Character) -> dict[str, Any]:
    """I campi di `Char.Status`. `r_danno` (riduzione del danno) non esiste in PachiMud: sempre `nessuna`; `posta` sempre 0."""
    return {
        "livello_max": max_level(character), "allineamento": alignment_text(character), "monete": thousands(character.gold),
        "esperienza": thousands(character.experience), "b_colpire": bonus_text(hit_bonus(character)), "b_danno": bonus_text(damage_bonus(character)),
        "armatura": armor_text(character), "r_danno": "nessuna",
        "lingua_attiva": LANGUAGE_NAMES.get(getattr(character, "speaks", "common"), str(getattr(character, "speaks", "common"))), "posta": 0,
    }


def char_base(character: Character) -> dict[str, Any]:
    """`Char.Base`: nome, razza e classe (la classe sceglie l'avatar del client)."""
    race = character.race
    return {"nome": character.name, "razza": race.name if race else "", "classe": character.class_id or ""}


def world_time(player: Player) -> dict[str, Any]:
    """`World.Time`: giorno e mese contano da 1 (mese fino a 17), `ora` e' una parola."""
    now = player.server.game_time()
    return {"ora": hour_word(now.hours), "giorno": now.day + 1, "mese": now.month + 1, "anno": now.year}


def world_weather(player: Player) -> dict[str, Any]:
    """`World.Weather`: 0 limpido, 1 nuvole, 2 pioggia, 3 fulmini."""
    return {"meteo": int(player.server.weather.sky)}


def char_sri(character: Character) -> list[dict[str, str]]:
    """`Char.Sri`: resistenze e immunita' della razza e degli effetti attivi (non sono considerati gli equipaggiamenti con `immune`
    solo nei bit che PachiMud conosce)."""
    race = character.race_def
    none = ResistanceFlags(0)
    resist = (race.resistance if race else none) | mods_mask(character, "immune")
    immune = (race.immunity if race else none) | mods_mask(character, "m_immune")
    out = [{"nome": name, "tipo": "resistenza"} for flag, name in RESISTANCES.items() if flag in resist]
    out += [{"nome": name, "tipo": "immunita'"} for flag, name in RESISTANCES.items() if flag in immune]
    return out + ([{"nome": "BLOCCO", "tipo": "immunita'"}] if holds_immune(character) else [])


def eq_event(pos: P, item: Object, action: int) -> dict[str, Any]:
    """`Char.Eq`: `azione` 1 indossato, 2 tolto. PachiMud non ha usura ne' rune: `danneggiamento` `eccellenti`, `usura` `perfetto`, `no` gli altri."""
    return {
        "azione": action, "posizione": SLOTS.get(pos, pos.name.lower()), "oggetto": item.short_description, "danneggiamento": "eccellenti",
        "usura": "perfetto", "riforgiato": "no", "runato": "no", "trattato": "no", "tipo": object_type(item),
    }


def eq_snapshot(character: Character) -> dict[str, Object]:
    """Gli oggetti indossati per nome dello slot."""
    return {SLOTS.get(pos, pos.name.lower()): item for pos, item in character.equipped.items()}


def eq_all(character: Character) -> list[dict[str, Any]]:
    """`Char.Eq` di tutto l'equipaggiamento (risposta a `Char.Eq.GetAll`)."""
    return [eq_event(pos, item, 1) for pos, item in character.equipped.items()]


def eq_at(character: Character, index: int) -> list[dict[str, Any]]:
    """`Char.Eq` dello slot numero `index` (`Char.Eq.Get {posizione}`, indici 0-22 come `SLOTS`); vuoto se non c'e' nulla."""
    slots = list(SLOTS)
    pos = slots[index] if 0 <= index < len(slots) else None
    item = character.equipped.get(pos) if pos is not None else None
    return [eq_event(pos, item, 1)] if pos is not None and item is not None else []


def char_inv(character: Character) -> list[dict[str, Any]]:
    """`Char.Inv`: l'inventario; `posizione` e' il numero d'ordine (da 1), il formato non e' noto."""
    return [{"oggetto": item.short_description, "tipo": object_type(item), "posizione": i} for i, item in enumerate(character.inventory, 1)]


def affect_name(character: Character, name: str) -> str:
    """Nome dell'icona dell'effetto `name`: il nome italiano della magia che lo mette, altrimenti il nome dell'effetto."""
    manager = getattr(character.srv, "skill_manager", None)
    skill = manager.affect_skill(name) if manager else None
    return plain_name((skill.message("name", "it") or skill.name) if skill else name.replace("_", " "))


def affect_id(name: str) -> int:
    """Id numerico stabile dell'effetto (PachiMud ha id testuali: serve un numero)."""
    return zlib.crc32(name.encode()) % 10000 + 1


def affect_events(character: Character, before: dict[str, int], warned: set[str]) -> list[dict[str, Any]]:
    """Eventi `Char.Affects` tra la fotografia `before` (effetto -> tick rimasti) e gli effetti di adesso: 1 attivo, 2 in scadenza
    (ultimo tick, una volta sola: `warned`), 3 scaduto o tolto."""
    now = character.affects
    events: list[dict[str, Any]] = []

    def event(name: str, action: int) -> None:
        events.append({"id": affect_id(name), "azione": action, "nome": affect_name(character, name)})

    for name in now.keys() - before.keys():
        warned.discard(name)
        event(name, 1)
    for name in before.keys() - now.keys():
        warned.discard(name)
        event(name, 3)
    for name, ticks in now.items():
        if ticks <= 1 and name not in warned:
            warned.add(name)
            event(name, 2)
    return events


def flags_text(ch: Creature) -> str:
    """`flags` di `Char.Groups`: una lettera per ogni buff attivo, minuscola se sta per finire."""
    out = ""
    for name, letter in BUFFS:
        ticks = ch.affects.get(name)
        if ticks is not None or ch.is_affected(name):
            out += letter if (ticks or 2) > 1 else letter.lower()
    return out


def char_groups(character: Character) -> list[dict[str, Any]]:
    """`Char.Groups`: i membri del gruppo presenti (ruolo 0, con `pf`/`mn`/`mv`) e i loro nemici (1, 2 il tuo avversario); vuoto se
    non si e' in gruppo ne' in combattimento."""
    if not character.grouped and character.fighting is None:
        return []
    members = group_members(character) if character.grouped else [character]
    if character not in members:
        members.append(character)
    enemies = [m for m in character.room.characters_present if m.fighting in members and m not in members]
    enemies += [m.fighting for m in members if m.fighting is not None and m.fighting not in enemies and m.fighting not in members]
    rows: list[dict[str, Any]] = [
        {"nome": m.name, "ruolo": 0, "pf": m.hit_points_current, "mn": m.mana_current, "mv": m.move_current, "flags": flags_text(m),
         "classe": m.class_id or "", "avversario": m.fighting.name if m.fighting else "", "stato": condition_text(m), "vnum": getattr(m, "vnum", 0)}
        for m in members
    ]
    rows += [
        {"nome": e.name, "ruolo": 2 if e is character.fighting else 1, "flags": flags_text(e), "classe": e.class_id or "",
         "avversario": e.fighting.name if e.fighting else "", "stato": condition_text(e), "vnum": getattr(e, "vnum", 0)}
        for e in enemies
    ]
    return rows


def record_damage(ch: Creature, amount: int) -> None:
    """Somma il danno fatto da `ch` al round (per `Char.Dpm`); conta solo se il suo giocatore usa il client italiano."""
    player = getattr(ch, "player", None)
    if amount > 0 and player is not None and getattr(player, "gmcp_italian", False):
        player.gmcp_damage[ch.name] = player.gmcp_damage.get(ch.name, 0) + amount


def char_dpm(character: Character) -> list[dict[str, Any]]:
    """`Char.Dpm`: la quota di danno di ogni membro del gruppo (e di chi e' solo), in percentuale e in ordine decrescente."""
    members = group_members(character) if character.grouped else [character]
    shares = {m.name: p.gmcp_damage.get(m.name, 0) for m in members if (p := getattr(m, "player", None)) is not None and hasattr(p, "gmcp_damage")}
    total = sum(shares.values())
    if not total:
        return []
    return [{"nome": n, "percentuale": 100 * d // total} for n, d in sorted(shares.items(), key=lambda kv: -kv[1]) if d]


def sync(player: Player) -> None:
    """Manda i pacchetti cambiati dall'ultima volta: `Player.gmcp_sent` ricorda l'ultimo valore. Chiamata dal ticker
    (`Ticker.gmcp`, un secondo) e dopo ogni `*.Get`."""
    character = getattr(player, "character", None)
    if character is None or not player.gmcp_italian or character.room.is_void:
        return
    send = player.send_changed
    send("Char.Base", char_base(character))
    send("Char.Vitals", {**player.vitals_payload()})
    send("Char.Status", {**player.status_payload()})
    send("Room.Info", player.room_payload())
    for name, package in GMCP_PACKAGES.items():  # pacchetti delle estensioni (`gmcp_package`)
        send(name, package(player))
    send("World.Time", world_time(player))
    send("World.Weather", world_weather(player))
    send("Char.Sri", char_sri(character))
    send("Char.Inv", char_inv(character))
    send("Char.Groups", char_groups(character))
    dpm = char_dpm(character) if character.fighting is not None or character.grouped else []
    send("Char.Dpm", dpm)
    if character.fighting is None and not any(getattr(m, "fighting", None) for m in group_members(character)):
        player.gmcp_damage.clear()  # fine del combattimento: il prossimo parte da zero
    now_eq = eq_snapshot(character)
    for slot, item in now_eq.items():
        if player.gmcp_eq.get(slot) is not item:
            pos = next(p for p, n in SLOTS.items() if n == slot)
            player.send_gmcp("Char.Eq", eq_event(pos, item, 1), force=True)
    for slot, item in player.gmcp_eq.items():
        if slot not in now_eq:
            pos = next(p for p, n in SLOTS.items() if n == slot)
            player.send_gmcp("Char.Eq", eq_event(pos, item, 2), force=True)
    player.gmcp_eq = now_eq
    for ev in affect_events(character, player.gmcp_affects, player.gmcp_warned):
        player.send_gmcp("Char.Affects", ev, force=True)
    player.gmcp_affects = dict(character.affects)
