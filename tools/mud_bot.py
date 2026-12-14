"""Bot di prova: alcuni personaggi giocano a PachiMud guidati da un modello Claude, per ore e a basso costo.

I riflessi (menu di ingresso, fuga, sonno, recupero del proprio cadavere) sono in codice; al modello restano le decisioni, un comando
alla volta. Si usa solo su un server di prova. Le credenziali dell'API vengono dall'ambiente (`ANTHROPIC_API_KEY` o `ant auth login`).

    uv run --with anthropic python tools/mud_bot.py --port 6123 --dir /tmp/bot --minutes 10 --max-usd 1 --hint "Arena: ovest, ovest"
    uv run python tools/mud_bot.py --check        # autoverifica dei riflessi, senza rete

Con `--goal <vnum> --rooms <rooms.yaml>...` la strada la fa il codice (all'ingresso, dopo la morte e dopo il sonno), senza modello.
Con in piu' `--hunt <mob>...` il codice gioca tutto: gruppo, caccia, riposo, giro delle stanze `--goal` e gilda per salire di livello;
al modello restano chiacchiere, bacheca e note, a stanza vuota e non piu' di una volta ogni `--interval` secondi:

    uv run --with anthropic python tools/mud_bot.py --port 6123 --goal 400002 400021 1401 --hunt topo cucciolo --interval 60 \
        --rooms .../RavnFjord/rooms.yaml .../IlColosseum/rooms.yaml

In `--dir` restano un registro per personaggio (`<nome>.log`), `eventi.jsonl` (exp, morti, fughe, comandi, costo) e `bot.json`
(account e password usa-e-getta, leggibile solo dal proprietario)."""

import argparse
import asyncio
import json
import os
import re
import secrets
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml
from mud_session import Session

PRICES = {"claude-haiku-5-5": (0.10, 0.50), "claude-sonnet-5-5": (2.0, 10.0)}
"""Dollari per milione di token (ingresso, uscita); la cache si conta 1,25 volte in scrittura e 0,1 in lettura."""
CHARACTERS = (
    ("Gunnar", "Umano", "Maschio", "Guerriero", "burbero e coraggioso, sta davanti"),
    ("Astrid", "Umano", "Femmina", "Mago", "curiosa, prova magie e comandi nuovi"),
    ("Sigrun", "Umano", "Femmina", "Chierico", "premurosa, cura e organizza il gruppo"),
    ("Halvar", "Umano", "Maschio", "Ladro", "prudente, esplora e commenta"),
)
"""Tutti umani: ogni razza parla la sua lingua e razze diverse non si capiscono."""
PROMPT = re.compile(r"H:(-?\d+) M:(-?\d+) V:(-?\d+)>")
EXP = re.compile(r"Guadagni (\d+) punti esperienza")
FORBIDDEN = ("quit", "rent", "junk", "drop", "sacrifice", "delete", "password")
"""Comandi che il modello non puo' mandare: farebbero uscire il personaggio o buttare le sue cose."""
FLEE_AT, WAKE_AT = 0.4, 0.9
ENGAGE_AT = 0.7
"""Con meno punti ferita di cosi' non si comincia un combattimento: si dorme."""
MASTERS = {
    "Guerriero": (400034, "kick"),
    "Chierico": (400035, "cure light wounds"),
    "Mago": (400038, "magic missile"),
    "Ladro": (400027, "backstab"),
}
"""Maestro di gilda (vnum di Ravnfjord) e abilita' che il codice pratica salendo di livello."""
LEVEL_UP = ("Sei abbastanza esperto", "Devi passare alla tua gilda", "Devi passare dalla tua gilda")
CHATTY = ("say", "tell", "gtell", "emote", "look", "read", "write", "score", "who", "inventory", "equipment")
"""I soli comandi del modello durante la caccia: muoversi e combattere spetta al codice."""
SCORE_HP = re.compile(r"(-?\d+)\((\d+)\) hit")  # `score`: attuali(massimi)
MISSING = "Non trovo nessuno che si chiami"
EXIT_LINE = re.compile(r"^(Nord|Est|Sud|Ovest|Su|Giù): +(.+?) *$", re.M)
DIRECTIONS = {"Nord": "north", "Est": "east", "Sud": "south", "Ovest": "west", "Su": "up", "Giù": "down"}

SYSTEM = """Sei un giocatore di un MUD testuale in italiano, stile Diku. Giochi {name}, {cls} di razza {race}: {trait}.
Compagni: {friends}. Obiettivi: esplorare, combattere mob adatti a te, salire di livello, praticare dal maestro (practice), fare gruppo
(follow <nome>, poi il capo scrive group <nome>), parlare (say, tell <nome> <testo>, gtell <testo>) e lasciare in bacheca (Piazza del
Villaggio) richieste e proposte sul gioco. Segnala in `nota` cio' che ti sembra un errore o poco chiaro.
Comandi utili: north south east west up down, look, exits, score, inventory, equipment, consider <mob>, kill <mob>, flee, get all,
wear all, wield <arma>, practice, cast '<magia>' <bersaglio>, list, buy, read, write <titolo>.
Rispondi con UN solo comando. Per scrivere in bacheca: comando `write <titolo>` e il testo in `testo`. In `nota` metti, se serve, una
cosa da ricordare (strada trovata, mob pericoloso, difetto del gioco); altrimenti lasciala vuota.
Non ripetere un comando che non ha dato risultati: dopo due tentativi cambia stanza o attivita'.
{hint}"""

HUNTING = """
Movimento, combattimento, riposo, gruppo e maestri sono automatici: tu pensa solo a parlare coi compagni, alla bacheca e alle note.
Usa solo: say, tell, gtell, emote, look, read, write, score, who, inventory, equipment."""

SCHEMA = {
    "type": "object",
    "properties": {"comando": {"type": "string"}, "testo": {"type": "string"}, "nota": {"type": "string"}},
    "required": ["comando", "testo", "nota"],
    "additionalProperties": False,
}


def menu_answer(screen: str, name: str, race: str, sex: str, cls: str, account: str, password: str) -> str | None:
    """La risposta alla domanda di ingresso o creazione in fondo a `screen`; `None` se si e' gia' in gioco."""
    tail = screen.rstrip()
    last = tail.rsplit("\n", 1)[-1]
    if PROMPT.search(last):
        return None

    def number(label: str) -> str:
        found = re.findall(rf"^\s*(\d+)[.)] {re.escape(label)}\s*$", tail, re.M)
        return found[-1] if found else "1"

    if last.startswith("Account name"):
        return account
    if "Create it?" in last:
        return "y"
    if "password" in last.lower():
        return password
    if "Choose your language" in tail[-120:]:
        return "2"
    if "Nome del personaggio" in last:
        return name
    if "(s/n)" in last:
        return "s"
    if "INVIO" in last.upper():
        return ""
    if "Fai la tua scelta" in last:
        return "1"
    if "Scegli un personaggio" in tail[-300:]:
        return "1"
    menu = tail[tail.rfind("Scegli ") :]
    if menu.startswith("Scegli la razza"):
        return number(race)
    if menu.startswith("Scegli il sesso"):
        return number(sex)
    if menu.startswith("Scegli la classe"):
        return number(cls)
    return "1" if "Scelta" in last else ""


def reflex(screen: str, name: str, hp: int, max_hp: int, previous_hp: int, sleeping: bool, died: bool) -> list[str] | None:
    """I comandi automatici (anche nessuno, mentre si dorme); `None` se tocca al modello."""
    hurt = hp < previous_hp
    if sleeping:
        if hurt:
            return ["wake", "stand", "flee"]
        return ["wake", "stand"] if hp >= max_hp * WAKE_AT else []
    if died and f"il cadavere di {name}" in screen:  # una volta sola: il cadavere vuoto resta li'
        return ["get all cadavere", "wear all"]
    if hp < max_hp * FLEE_AT:
        return ["flee"] if hurt else ["sleep"]
    return None


@dataclass
class Party:
    """Cio' che i personaggi sanno gli uni degli altri durante la caccia."""

    leader: str
    patrol: list[int]
    stop: int = 0
    following: set[str] = field(default_factory=set)
    resting: set[str] = field(default_factory=set)
    where: dict[str, int] = field(default_factory=dict)


def hunt(screen: str, name: str, hp: int, max_hp: int, previous_hp: int, preys: list[str], party: Party) -> list[str]:
    """I comandi di caccia di un turno: accogliere o seguire il capo, dormire se si e' malconci, attaccare."""
    if "Inizi a seguire" in screen or "Stai già seguendo" in screen:
        party.following.add(name)
    if "Smetti di seguire" in screen or "Sei mort" in screen:
        party.following.discard(name)
    commands: list[str] = []
    if name == party.leader:
        commands += [f"group {who}" for who in re.findall(r"(\w+) inizia a seguirti", screen)]
    elif name not in party.following and party.leader in screen:
        commands.append(f"follow {party.leader}")
    if hp < max_hp * ENGAGE_AT and hp >= previous_hp:
        return [*commands, "sleep"]
    return commands + [f"kill {prey}" for prey in preys]  # anche il mago: la magia andrebbe prima memorizzata


def allowed(command: str) -> bool:
    """Vero se il modello puo' mandare `command`."""
    word = command.strip().split(" ", 1)[0].lower()
    return bool(word) and word != "@" and not any(f.startswith(word) and len(word) >= 3 for f in FORBIDDEN)


Rooms = dict[int, tuple[str, dict[str, int]]]
"""vnum -> (nome e inizio della descrizione, uscite)."""


def squash(text: str) -> str:
    """`text` con gli spazi e gli a capo ridotti a uno spazio."""
    return " ".join(text.split())


def load_rooms(files: list[Path]) -> Rooms:
    """Le stanze dei file `rooms.yaml` di una o piu' zone."""
    rooms: Rooms = {}
    for file in files:
        for document in yaml.safe_load_all(file.read_text(encoding="utf-8")):
            for room in (document or {}).get("rooms", []):
                mark = squash(f"{room['name']} {room.get('description', '')[:60]}")[:60]
                exits = {  # una porta chiusa si apre prima di passare: due righe in un passo solo
                    (f"open {e['keywords'].split()[-1]}\n{d}" if e.get("keywords") and e.get("is_open") is False else d): e["target_vnum"]
                    for d, e in (room.get("exits") or {}).items()
                }
                rooms[room["vnum"]] = (mark, exits)
    return rooms


def locate(rooms: Rooms, screen: str) -> int | None:
    """La stanza mostrata da un `look`; `None` se non si riconosce o se piu' stanze sono uguali."""
    text = squash(screen)
    found = [vnum for vnum, (mark, _) in rooms.items() if mark in text]
    return found[0] if len(found) == 1 else None


def locate_by_exits(rooms: Rooms, screen: str) -> int | None:
    """La stanza riconosciuta dalle uscite di `exits`, che si leggono anche al buio; `None` se non e' una sola. Una porta chiusa puo'
    non comparire: basta che le uscite mostrate portino alle stanze dette."""
    shown = {DIRECTIONS[label]: name for label, name in EXIT_LINE.findall(screen.replace("\r", ""))}
    found = []
    for vnum, (_, exits) in rooms.items():
        targets = {step.split("\n")[-1]: target for step, target in exits.items()}
        if shown and all(d in targets and rooms.get(targets[d], ("",))[0].startswith(name) for d, name in shown.items()):
            found.append(vnum)
    return found[0] if len(found) == 1 else None


def route(rooms: Rooms, start: int, goal: int) -> list[str] | None:
    """Le direzioni piu' brevi da `start` a `goal`; `None` se non ci si arriva."""
    queue: list[tuple[int, list[str]]] = [(start, [])]
    seen = {start}
    for vnum, path in queue:  # la coda cresce mentre la si scorre: e' una visita in ampiezza
        if vnum == goal:
            return path
        for direction, target in rooms.get(vnum, ("", {}))[1].items():
            if target not in seen:
                seen.add(target)
                queue.append((target, [*path, direction]))
    return None


async def walk(session: Session, rooms: Rooms, goal: int, budget: "Budget", where: dict[str, int]) -> tuple[str, bool]:
    """Porta il personaggio a `goal` (al massimo tre tentativi: una porta o un mob possono fermarlo). Al buio, dove `look` non dice
    la stanza, vale l'ultima posizione in `where`. Ritorna l'ultima schermata e se e' arrivato."""
    screen = await exchange(session, "wake", "stand", "look")
    for _ in range(3):
        start = locate(rooms, screen) or locate_by_exits(rooms, await exchange(session, "exits")) or where.get(session.name)
        path = None if start is None else route(rooms, start, goal)
        if start is None or not path:
            break
        for step in path:
            if "Ti muovi" not in await exchange(session, *step.split("\n")):
                break
            start = where[session.name] = rooms[start][1][step]
        screen = await exchange(session, "look")
    here = locate(rooms, screen) or where.get(session.name)
    if here is not None:
        where[session.name] = here
    budget.event(session.name, "arrivo" if here == goal else "strada_persa", stanza=here)
    return screen, here == goal


def cost(model: str, usage: Any) -> float:
    """Il costo in dollari di una risposta."""
    price_in, price_out = PRICES[model]
    tokens_in = usage.input_tokens + 1.25 * (usage.cache_creation_input_tokens or 0) + 0.1 * (usage.cache_read_input_tokens or 0)
    return (tokens_in * price_in + usage.output_tokens * price_out) / 1_000_000


class Budget:
    """La spesa e il registro degli eventi, comuni a tutti i personaggi."""

    def __init__(self, directory: Path, limit: float) -> None:
        self.file = (directory / "eventi.jsonl").open("a", encoding="utf-8", buffering=1)
        self.limit, self.spent, self.calls = limit, 0.0, 0

    def event(self, who: str, kind: str, **data: Any) -> None:
        """Una riga JSON in `eventi.jsonl`."""
        self.file.write(json.dumps({"t": time.strftime("%H:%M:%S"), "chi": who, "tipo": kind, **data}, ensure_ascii=False) + "\n")


async def exchange(session: Session, *lines: str) -> str:
    """Manda `lines` (nessuna: legge soltanto) e ritorna cio' che il gioco ha scritto."""
    if lines:
        reply = await session.handle({"op": "send", "lines": list(lines), "wait": 1.2, "max": 8})
    else:
        reply = await session.handle({"op": "read", "wait": 0.5, "max": 3})
    return reply["text"]


async def play(client: Any, args: argparse.Namespace, budget: Budget, party: Party, who: tuple[str, ...], login: dict[str, str]) -> None:
    """Fa giocare un personaggio fino alla scadenza o al tetto di spesa."""
    name, race, sex, cls, trait = who
    session = Session(name, args.dir)
    await session.connect(args.host, args.port)
    screen = await exchange(session)
    for _ in range(30):  # ingresso e creazione
        answer = menu_answer(screen, name, race, sex, cls, login["account"], login["password"])
        if answer is None:
            break
        screen = await exchange(session, answer) or screen
    else:
        raise SystemExit(f"{name}: ingresso non riuscito, vedi {name}.log")

    friends = ", ".join(c[0] for c in CHARACTERS[: args.players] if c[0] != name) or "nessuno"
    system = SYSTEM.format(name=name, cls=cls, race=race, trait=trait, friends=friends, hint=args.hint)
    if args.hunt:
        system += HUNTING
    notes: list[str] = []
    history: list[str] = []
    hp = previous_hp = max_hp = 1
    sleeping = died = False
    rooms = load_rooms(args.rooms)
    lost = bool(party.patrol)
    asked = moved = 0.0
    wimpy = False
    screen += await exchange(session, "look")
    end = time.monotonic() + args.minutes * 60
    while time.monotonic() < end and budget.spent < budget.limit and not session.closed:
        started = time.monotonic()
        if lost and not sleeping and hp >= max_hp * ENGAGE_AT:  # dopo una fuga prima si riposa, poi si torna
            screen, arrived = await walk(session, rooms, party.patrol[party.stop], budget, party.where)
            lost = bool(args.hunt) and not arrived
        if found := PROMPT.findall(screen):
            previous_hp, hp = hp, int(found[-1][0])
            max_hp = max(max_hp, hp)
        if args.hunt and not wimpy and found:
            wimpy = True
            if scored := SCORE_HP.search(await exchange(session, "score")):
                max_hp = int(scored[2])  # chi rientra ferito non rivela i punti ferita massimi
            await exchange(session, f"wimpy {max_hp * 4 // 10}")  # fugge il server, subito: il bot guarda solo ogni `--tick` secondi
        if args.hunt and not sleeping and any(text in screen for text in LEVEL_UP):
            master, skill = MASTERS[cls]
            await walk(session, rooms, master, budget, party.where)
            reply = await exchange(session, "gain", f"practice {skill}")
            budget.event(name, "gilda", risposta=reply[-300:])
            screen, lost = await exchange(session, "look"), True
            continue
        if "Fuggi in preda al panico" in screen:
            lost = bool(party.patrol)
        for gained in EXP.findall(screen):
            budget.event(name, "exp", exp=int(gained), hp=hp)
        if "Sei mort" in screen:
            budget.event(name, "morte")
            sleeping, died, lost = False, True, bool(party.patrol)
            party.following.discard(name)
        commands = reflex(screen, name, hp, max_hp, previous_hp, sleeping, died)
        if commands and commands[0] == "get all cadavere":
            died = False
        body = None
        idle = False
        if args.hunt and commands is None:
            commands = hunt(screen, name, hp, max_hp, previous_hp, args.hunt, party)
            empty = screen.count(MISSING) >= len(args.hunt)
            if name == party.leader and empty and not party.resting and started - moved > 15:
                moved, party.stop, lost = started, (party.stop + 1) % len(party.patrol), True
            idle = empty and "sleep" not in commands and started - asked >= args.interval  # nel sonno non si parla
        if idle or (not args.hunt and commands is None):
            asked = started
            user = (
                f"Ricordi:\n{chr(10).join(notes[-20:])}\n\nUltimi comandi: {', '.join(history[-10:])}\n"
                f"Pf massimi: {max_hp}\n\nDal gioco:\n{screen[-3000:]}"
            )
            reply = await client.messages.create(
                model=args.model,
                max_tokens=600,
                system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
                messages=[{"role": "user", "content": user}],
                thinking={"type": "between_tools" if args.model == "claude-sonnet-5-5" else "disabled"},  # Sonnet 5.5 rifiuta `disabled`
                output_config={"effort": "low", "format": {"type": "json_schema", "schema": SCHEMA}},
            )
            budget.spent += cost(args.model, reply.usage)
            budget.calls += 1
            text = next((b.text for b in reply.content if b.type == "text"), "")
            try:
                move = json.loads(text)
            except json.JSONDecodeError:
                budget.event(name, "risposta_scartata", motivo=reply.stop_reason)
                move = {"comando": "look", "testo": "", "nota": ""}
            command = " ".join(move["comando"].split())
            if move["nota"]:
                notes.append(move["nota"])
                budget.event(name, "nota", testo=move["nota"])
            if not allowed(command) or (args.hunt and command.split(" ")[0].lower() not in CHATTY):
                budget.event(name, "comando_vietato", comando=command)
                command = "look"
            commands = [*(commands or []), command]
            if command.lower().startswith("write "):
                body = move["testo"]
            history.append(command)
            budget.event(name, "comando", comando=command, hp=hp)
        elif commands and not args.hunt:
            budget.event(name, "riflesso", comandi=commands, hp=hp)
        commands = commands or []
        if "wake" in commands:
            sleeping, lost = False, bool(party.patrol)
            party.resting.discard(name)
        screen = await exchange(session, *commands)
        if "sleep" in commands and ("Ti addormenti" in screen or "stai già dormendo" in screen.lower()):
            sleeping = True  # solo se il gioco ha accettato: mentre si combatte non ci si addormenta
            party.resting.add(name)
        if "Sali di livello" in screen:
            budget.event(name, "livello")
        if body is not None and "'@'" in screen:  # l'editor si e' aperto: senza, le righe diventerebbero comandi
            text = [line for line in body.splitlines() if line.strip() != "@"]
            screen += await exchange(session, *(text + ["@"] if text else ["/c"]))
        pause = args.tick if args.hunt else args.interval
        await asyncio.sleep(max(0.0, pause - (time.monotonic() - started)))
    if not session.closed:
        await exchange(session, "wake", "stand", "flee")
        await exchange(session, "quit")


async def run(args: argparse.Namespace) -> None:
    """Crea (o riprende) gli account di prova e fa giocare tutti insieme."""
    from anthropic import AsyncAnthropic  # pyright: ignore[reportMissingImports]  # solo qui: `--check` non la richiede

    args.dir.mkdir(parents=True, exist_ok=True)
    state = args.dir / "bot.json"
    logins: dict[str, dict[str, str]] = json.loads(state.read_text()) if state.exists() else {}
    for who in CHARACTERS[: args.players]:
        logins.setdefault(who[0], {"account": f"bot_{who[0].lower()}", "password": secrets.token_urlsafe(12)})
    state.touch(mode=0o600)
    os.chmod(state, 0o600)
    state.write_text(json.dumps(logins))
    budget = Budget(args.dir, args.max_usd)
    client = AsyncAnthropic()
    party = Party(CHARACTERS[0][0], args.goal or [])
    results = await asyncio.gather(
        *(play(client, args, budget, party, who, logins[who[0]]) for who in CHARACTERS[: args.players]), return_exceptions=True
    )
    for who, result in zip(CHARACTERS, results):
        if isinstance(result, BaseException):
            budget.event(who[0], "errore", errore=f"{type(result).__name__}: {result}")
            print(f"{who[0]}: {type(result).__name__}: {result}")
    budget.event("tutti", "fine", chiamate=budget.calls, usd=round(budget.spent, 4))
    print(f"chiamate al modello: {budget.calls}, spesa stimata: {budget.spent:.4f} $")


def check() -> None:
    """Autoverifica di menu, riflessi e comandi vietati."""
    login = ("Torvald", "Nano", "Maschio", "Guerriero", "bot_torvald", "x")
    assert menu_answer("Scegli la razza:\n1. Nano\n2. Elfo\nScelta (< per tornare): ", *login) == "1"
    assert menu_answer("Scegli la classe:\n1. Chierico\n2. Guerriero\n3. Guerriero / Ladro\nScelta: ", *login) == "2"
    assert menu_answer("Account name: ", *login) == "bot_torvald"
    assert menu_answer("Benvenuto.\nH:14 M:0 V:80> ", *login) is None
    assert reflex("", "Torvald", 3, 14, 12, False, False) == ["flee"]
    assert reflex("", "Torvald", 3, 14, 3, False, False) == ["sleep"]
    assert reflex("", "Torvald", 6, 14, 6, True, False) == []
    assert reflex("", "Torvald", 14, 14, 13, True, False) == ["wake", "stand"]
    assert reflex("il cadavere di Torvald", "Torvald", 14, 14, 14, False, True) == ["get all cadavere", "wear all"]
    assert reflex("", "Torvald", 14, 14, 14, False, False) is None
    assert reflex("il cadavere di Torvald", "Torvald", 14, 14, 14, False, False) is None
    assert not allowed("quit") and not allowed("dro spada") and allowed("down") and not allowed("@") and allowed("kill cucciolo")
    tiny: Rooms = {1: ("Molo Assi", {"east": 2}), 2: ("Piazza Pietre", {"west": 1, "south": 3}), 3: ("Arena Sabbia", {})}
    assert locate(tiny, "Molo\nAssi grigie") == 1 and locate(tiny, "buio") is None
    assert locate_by_exits(tiny, "Exits:\r\nOvest:  Molo Assi\r\nSud:    Arena Sabbia\r\n") == 2
    assert locate_by_exits(tiny, "buio") is None
    assert route(tiny, 1, 3) == ["east", "south"] and route(tiny, 3, 1) is None
    group = Party("Gunnar", [1])
    assert hunt("Gunnar è qui.", "Astrid", 14, 14, 14, ["topo"], group) == ["follow Gunnar", "kill topo"]
    assert hunt("Inizi a seguire Gunnar.", "Astrid", 14, 14, 14, ["topo"], group) == ["kill topo"]
    assert hunt("Astrid inizia a seguirti.", "Gunnar", 15, 15, 15, ["topo"], group) == ["group Astrid", "kill topo"]
    assert hunt("", "Gunnar", 8, 15, 8, ["topo"], group) == ["sleep"]
    assert hunt("", "Gunnar", 8, 15, 10, ["topo"], group) == ["kill topo"]  # sta combattendo
    assert SCORE_HP.search("Hai 3(15) hit, 118(118) mana")[2] == "15"  # type: ignore[index]
    print("ok")


def main() -> None:
    """Legge le opzioni e avvia il bot."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=6001)
    parser.add_argument("--dir", type=Path, default=Path("/tmp/pachimud-bot"))
    parser.add_argument("--players", type=int, default=4, choices=range(1, len(CHARACTERS) + 1))
    parser.add_argument("--minutes", type=float, default=10)
    parser.add_argument("--interval", type=float, default=10, help="secondi fra due mosse di un personaggio")
    parser.add_argument("--max-usd", type=float, default=1.0, help="tetto di spesa: raggiunto, i personaggi escono")
    parser.add_argument("--model", default="claude-haiku-5-5", choices=sorted(PRICES))
    parser.add_argument("--hint", default="", help="indicazioni sul mondo (strade, maestri) da dare ai personaggi")
    parser.add_argument("--goal", type=int, nargs="+", help="vnum della stanza dove il codice porta i personaggi; con --hunt, il giro")
    parser.add_argument("--hunt", nargs="+", default=[], help="parole chiave dei mob da cacciare: gioca il codice (serve --goal)")
    parser.add_argument("--tick", type=float, default=2, help="secondi fra due turni di codice durante la caccia")
    parser.add_argument("--rooms", type=Path, nargs="+", default=[], help="file rooms.yaml con cui calcolare la strada")
    parser.add_argument("--check", action="store_true", help="autoverifica senza rete ne' modello")
    args = parser.parse_args()
    if args.hunt and not args.goal:
        parser.error("--hunt vuole anche --goal e --rooms")
    if args.check:
        check()
    else:
        asyncio.run(run(args))


if __name__ == "__main__":
    main()
