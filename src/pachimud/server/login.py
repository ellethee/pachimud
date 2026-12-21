"""Login, selezione e creazione del personaggio, sul modello, localizzato.

Flusso: account (nome, password; se nuovo: conferma, password due volte, lingua) -> scelta del personaggio
(o creazione: nome, razza, sesso, classe) -> MOTD -> menu (gioca, descrizione, storia, password, cancella).
Ogni domanda riprova `limits.login_tries` volte prima di chiudere la connessione, come per la password.
Scrivere `<` a una domanda torna al passo precedente; `?` nella scelta di razza e classe mostra l'aiuto."""

import re
from collections.abc import Awaitable, Callable
from logging import getLogger
from typing import TYPE_CHECKING, Any

from sqlalchemy.exc import IntegrityError

from pachimud.account.models import Account, UserAlreadyExistsError
from pachimud.character.character import Character
from pachimud.character.creation import (
    class_allowed,
    class_options,
    forbidden_name,
    parse_priority,
    class_columns,
    race_limits_table,
    race_sort_key,
    short_names,
)
from pachimud.character.enums import Sex
from pachimud.character.models import PlayerCharacter
from pachimud.character.saving import max_level
from pachimud.server.security import minutes_left
from pachimud.server.metrics import METRICS
from pachimud.common.helpers.numbers import is_uint
from pachimud.config.balance import balance

if TYPE_CHECKING:
    from .player import Player

log = getLogger(__name__)

BACK = "<"
"""Risposta che torna al passo precedente."""


class Back(Exception):
    """L'utente ha scritto `<`: chi ha fatto la domanda torna al passo precedente."""


class Login:
    """Una sessione di login su `player`; `run()` ritorna il personaggio che entra in gioco, o `None` se si esce."""

    def __init__(self, player: "Player") -> None:
        self.p = player

    # --- domande ---------------------------------------------------------------------------------------------

    def t(self, key: str, **args: Any) -> str:
        """Testo del catalogo per la chiave, nella lingua del giocatore."""
        return self.p.t(key, **args)

    def say(self, key: str, **args: Any) -> None:
        """Invia al giocatore il testo della chiave, nella sua lingua."""
        self.p.tell(self.t(key, **args))

    def name_of(self, kind: str, obj: Any) -> str:
        """Nome di una razza o classe nella lingua del giocatore, se il catalogo lo traduce; altrimenti quello dei dati."""
        key = f"{kind}.{obj.race_id if kind == 'race' else obj.class_id}.name"
        text = self.t(key)
        return obj.name.title() if text == key else text

    def description_of(self, kind: str, obj: Any) -> str:
        """Descrizione di razza o classe nella lingua del giocatore, o quella dei dati se non tradotta."""
        key = f"{kind}.{obj.race_id if kind == 'race' else obj.class_id}.description"
        text = self.t(key)
        return obj.description if text == key else text

    async def ask(self, key: str, secret: bool = False, back: bool = True, **args: Any) -> str | None:
        """Fa una domanda; `None` se il client si e' disconnesso, `Back` se scrive `<` (e `back`)."""
        answer = await self.p.ask(self.t(key, **args), secret=secret)
        if back and answer == BACK:
            raise Back
        return answer

    async def ask_yes_no(self, key: str, **args: Any) -> bool | None:
        """`True`/`False`, o `None` se si disconnette o sbaglia `limits.login_tries` volte."""
        for _ in range(balance.limits.login_tries):
            if (answer := await self.ask(key, **args)) is None:
                return None
            answer = answer.lower()
            if answer in ("y", self.t("common.affirmative").lower()):
                return True
            if answer in ("n", self.t("common.negative").lower()):
                return False
            self.say("login.yes_or_no")
        self.say("login.too_many_tries")
        return None

    async def ask_valid(
        self, key: str, valid: Callable[[str], Awaitable[str | None]], secret: bool = False, **args: Any
    ) -> str | None:
        """Ripete `key` finche' `valid(risposta)` non ritorna `None` (= ok) o un messaggio d'errore da mostrare."""
        for _ in range(balance.limits.login_tries):
            if (answer := await self.ask(key, secret=secret, **args)) is None:
                return None
            if (error := await valid(answer)) is None:
                return answer
            self.p.tell(error)
        self.say("login.too_many_tries")
        return None

    async def choose(self, key: str, options: list[str], helps: list[str] | None = None) -> int | None:
        """Elenco numerato di `options`; ritorna l'indice scelto (accetta il numero o il nome).

        Con `helps` (un testo per opzione), `?` li mostra."""
        listing = [f"{i}. {name}" for i, name in enumerate(options, start=1)]
        for _ in range(balance.limits.login_tries):
            self.p.tell(self.t(key), *listing)
            if (answer := await self.ask("login.choice_prompt_help" if helps else "login.choice_prompt")) is None:
                return None
            lowered = [o.lower() for o in options]
            if helps and answer == "?":
                self.p.tell(*(f"{name}: {text}" for name, text in zip(options, helps)))
            elif is_uint(answer) and 1 <= int(answer) <= len(options):
                return int(answer) - 1
            elif answer.lower() in lowered:
                return lowered.index(answer.lower())
            else:
                self.say("login.choice_invalid")
        self.say("login.too_many_tries")
        return None

    # --- account ---------------------------------------------------------------------------------------------

    async def new_password(self, key: str = "login.new_password") -> str | None:
        """Chiede una password nuova due volte."""

        async def valid(value: str) -> str | None:
            return None if len(value) >= balance.limits.password_min else self.t("login.password_short", minimum=balance.limits.password_min)

        for _ in range(balance.limits.login_tries):
            if (first := await self.ask_valid(key, valid, secret=True)) is None:
                return None
            if (second := await self.ask("login.password_again", secret=True)) is None:
                return None
            if first == second:
                return first
            self.say("login.password_mismatch")
        self.say("login.too_many_tries")
        return None

    async def check_password(self, account: Account, key: str = "login.password") -> bool:
        """Chiede la password dell'account `limits.login_tries` volte. Troppi errori (`security`) bloccano l'IP e l'account per un po'."""
        security, ip = self.p.server.security, self.p.ip
        if self.refused(account.username):
            return False
        for _ in range(balance.limits.login_tries):
            if (password := await self.ask(key, secret=True)) is None:
                return False
            if self.refused(account.username):  # bloccato mentre questa connessione aspettava al prompt
                return False
            if await account.check_password(password):
                security.login_ok(ip, account.username)
                return True
            METRICS.login_failures += 1
            if lock := security.login_failed(ip, account.username):
                self.say("login.locked", minutes=minutes_left(lock))
                return False
            self.say("login.password_invalid")
        self.say("login.too_many_tries")
        return False

    def refused(self, account: str | None = None) -> bool:
        """`True` (dicendolo) se questo IP o l'account sono bloccati per i troppi tentativi di login falliti."""
        if lock := self.p.server.security.locked(self.p.ip, account):
            self.say("login.locked", minutes=minutes_left(lock))
            return True
        return False

    async def create_account(self, name: str) -> Account | None:
        """Conferma, password, lingua; `Back` torna al nome. Un IP crea al massimo `max_accounts_per_ip_hour` account all'ora."""
        security = self.p.server.security
        if not security.can_create_account(self.p.ip):
            self.say("login.too_many_accounts")
            return None
        if not await self.ask_yes_no("login.create_confirm", name=name):
            raise Back
        if (password := await self.new_password()) is None:
            return None
        languages = self.p.server.i18n.languages
        language = None
        if len(languages) > 1:
            if (index := await self.choose("login.language_prompt", languages)) is None:
                return None
            language = languages[index]
        try:
            account = await Account.create(name, password)
        except UserAlreadyExistsError:
            self.say("login.account_exists")
            raise Back from None
        security.account_created(self.p.ip)
        self.p.set_account(account)
        if language:
            await self.p.set_language(language)  # lo salva sull'account e vale da subito
        return account

    async def authenticate(self) -> Account | None:
        """Nome dell'account; password se esiste, altrimenti creazione. Ritorna l'account o `None`."""

        async def valid(value: str) -> str | None:
            limits = balance.limits
            if re.fullmatch(rf"[A-Za-z][A-Za-z0-9_]{{{limits.account_name_min - 1},{limits.account_name_max - 1}}}", value):
                return None
            return self.t("login.account_invalid", min=limits.account_name_min, max=limits.account_name_max)

        for _ in range(balance.limits.login_tries):
            try:
                if (name := await self.ask_valid("login.account_name", valid)) is None:
                    return None
                if account := await Account.get_by_username(name):
                    if account.is_banned:
                        self.say("login.account_banned")
                        return None
                    if not await self.check_password(account):
                        return None
                elif (account := await self.create_account(name)) is None:
                    return None
            except Back:
                continue  # riparte dal nome
            self.p.set_account(account)
            await account.touch_login()
            METRICS.logins += 1
            self.say("login.success")
            return account
        self.say("login.too_many_tries")
        return None

    # --- personaggio -----------------------------------------------------------------------------------------

    def locked(self, character: Character | None = None) -> bool:
        """Il gioco e' chiuso. Chiude fuori i personaggi sotto `balance.levels.low_immortal` livelli (e ogni creazione:
        `character` vuoto) con il messaggio dell'immortale o quello di serie."""
        server = self.p.server
        if not server.wizlock or (character is not None and max_level(character) > balance.levels.max_mortal):
            return False
        self.p.tell(server.wizlock_message or self.t("login.wizlock"))
        return True

    async def create_character(self, account: Account) -> Character | None:
        """Nome, conferma, razza, sesso, classe. `<` torna al passo prima; al primo passo solleva `Back`."""
        server = self.p.server
        if self.locked():  # nessun personaggio nuovo
            return None
        races = sorted(
            (r for r in server.race_manager.races.values() if not r.mob_only),
            key=race_sort_key,
        )
        sexes = [Sex.MALE, Sex.FEMALE]
        picked: dict[str, Any] = {}
        reserved: set[str] = server.creating_names  # i nomi (minuscoli) delle creazioni in corso su tutte le connessioni

        async def valid(value: str) -> str | None:
            limits = balance.limits
            if not re.fullmatch(rf"[A-Za-z]{{{limits.character_name_min},{limits.character_name_max}}}", value):
                return self.t("character.name_invalid", min=limits.character_name_min, max=limits.character_name_max)
            if forbidden_name(value):
                return self.t("character.name_forbidden")
            if await PlayerCharacter.name_taken(value) or value.lower() in reserved:
                return self.t("character.name_exists")
            return None

        def release() -> None:
            reserved.discard(picked.pop("name", "").lower())

        async def step_name() -> bool:
            release()  # un nome riscritto libera quello di prima
            if (raw := await self.ask_valid("character.name_prompt", valid)) is None:
                return False
            picked["name"] = raw.capitalize()
            reserved.add(raw.lower())  # nessun `await` tra il controllo di `valid` e qui: due creazioni non prenotano lo stesso nome
            return True

        async def step_confirm() -> bool:
            sure = await self.ask_yes_no("character.name_confirm", name=picked["name"])
            if sure is False:
                raise Back  # non e' il nome giusto: si riscrive
            return bool(sure)

        async def step_race() -> bool:
            columns = class_columns(server.class_manager.classes)
            self.p.tell(  # i limiti di livello di ogni razza
                self.t("character.race_limits"),
                *race_limits_table([(self.name_of("race", r), r) for r in races], columns),
                ", ".join(f"{c.abbreviation.lower()}={self.name_of('class', c)}" for c in columns),
            )
            i = await self.choose(
                "character.race_prompt",
                [self.name_of("race", r) for r in races],
                [self.description_of("race", r) for r in races],
            )
            picked["race"] = None if i is None else races[i]
            return i is not None

        async def step_sex() -> bool:
            i = await self.choose("character.sex_prompt", [self.t(f"character.sex_{s.name.lower()}") for s in sexes])
            picked["sex"] = None if i is None else sexes[i]
            return i is not None

        async def step_class() -> bool:
            options = class_options(picked["race"], server.class_manager.classes)
            labels = [" / ".join(self.name_of("class", c) for c in combo) for combo in options]
            helps = [" / ".join(self.description_of("class", c) for c in combo) for combo in options]
            i = await self.choose("character.class_prompt", labels, helps)
            picked["classes"] = None if i is None else list(options[i])
            return i is not None

        async def step_variant() -> bool:
            """Una classe scelta con una `variant` (il mago) puo' diventare quella alternativa
            (lo stregone, che non e' mai in elenco)."""
            classes = picked["classes"]
            for base in [c for c in classes if c.variant]:
                variant = server.class_manager.classes.get(base.variant)
                if variant is None or not class_allowed(picked["race"], variant.class_id):
                    continue
                answer = await self.ask_yes_no(
                    "character.variant_prompt", base=self.name_of("class", base), variant=self.name_of("class", variant)
                )
                if answer is None:
                    return False
                if answer:
                    classes = [variant if c is base else c for c in classes]
            picked["classes"] = classes
            return True

        async def step_attrs() -> bool:
            """Con `choose_attrs_priority` il giocatore ordina i punteggi (invio = quello della classe); altrimenti vale
            quello della classe."""
            default = picked["classes"][0].attrs_priority
            picked["attrs_priority"] = default
            if not server.cfg.choose_attrs_priority:
                return True

            async def valid(value: str) -> str | None:
                return None if not value.strip() or parse_priority(value) else self.t("character.attrs_invalid")

            if (raw := await self.ask_valid("character.attrs_prompt", valid, default=short_names(default))) is None:
                return False
            picked["attrs_priority"] = parse_priority(raw) or default
            return True

        async def run(steps: list[Callable[[], Awaitable[bool]]]) -> bool:
            """I passi in ordine; `<` torna a quello prima (dal primo solleva `Back`). `False` se il giocatore se ne va."""
            index = 0
            while index < len(steps):
                try:
                    if not await steps[index]():
                        return False
                    index += 1
                except Back:
                    if index == 0:
                        raise
                    index -= 1
            return True

        self.say("character.creating")
        try:
            if not await run([step_name, step_confirm, step_race, step_sex, step_class, step_variant, step_attrs]):
                return None
            while True:
                self.say("character.creating_now")
                character = Character.create(
                    name=picked["name"], account=account, race=picked["race"], player_classes=picked["classes"], sex=picked["sex"],
                    player=self.p, attrs_priority=picked.get("attrs_priority"),
                )
                try:
                    await character.save_to_db()
                    return character
                except IntegrityError:
                    if not await PlayerCharacter.name_taken(picked["name"]):  # altro vincolo (schema vecchio, colonna obbligatoria): non e' il nome
                        log.exception("creazione di %s: il database rifiuta la riga (schema da aggiornare con `pachimud db upgrade`?)", picked["name"])
                        self.say("character.create_failed")
                        return None
                    log.warning("creazione: il nome %s e' gia' nel database, si richiede", picked["name"])  # un altro processo l'ha preso: si sceglie di nuovo
                    self.say("character.name_exists")
                    if not await run([step_name, step_confirm]):
                        return None
        finally:
            release()  # creato (ora e' nel database) o abbandonato: il nome non e' piu' prenotato

    def _in_world(self, name: str) -> Character | None:
        """Il personaggio `name` se e' gia' in gioco (ci si ricollega, vedi `Player.take_over_by`) o link dead (ancora nel
        mondo, vedi `PachiMudServer.make_linkdead`)."""
        if live := self.p.server.get_player_by_character(name):
            return live.character
        dead = self.p.server.linkdead.get(name)
        return dead[0] if dead else None

    async def current(self, account: Account, name: str) -> Character | None:
        """Il personaggio `name` com'e' adesso: quello in gioco o link dead, altrimenti riletto dal database (`None` se non c'e' piu').
        Un'istanza tenuta da prima (il menu) e' vecchia: entrarci o salvarla riporterebbe indietro oggetti e monete."""
        if existing := self._in_world(name):
            return existing
        character = await Character.load_from_db_and_create(PlayerCharacter.name == name, PlayerCharacter.account_id == account.id)
        # durante il caricamento un altro menu puo' averlo fatto entrare: due istanze, una zombie mai salvata
        return self._in_world(name) or character

    async def select_character(self, account: Account) -> Character | None:
        """Sceglie un personaggio dell'account o ne crea uno nuovo. `Back` (da `<`) torna al login dell'account."""
        account = await Account.get_by_username(account.username) or account  # elenco aggiornato
        names = [c.name for c in account.characters]
        for _ in range(balance.limits.login_tries):
            if not names:
                self.say("login.no_characters")
                return await self.create_character(account)  # senza personaggi `Back` torna al login
            self.p.tell(
                self.t("login.select_character"),
                *(f"{i}. {n}" for i, n in enumerate(names, start=1)),
                self.t("login.new_character_entry"),
                self.t("login.exit_entry"),
            )
            if (answer := await self.ask("login.select_prompt")) is None:
                return None
            if answer == "0":
                return None
            if answer.lower() == "n":
                try:
                    return await self.create_character(account)
                except Back:
                    continue  # dalla creazione si torna all'elenco
            if is_uint(answer) and 1 <= int(answer) <= len(names):
                name = names[int(answer) - 1]
            elif answer.lower() in (n.lower() for n in names):
                name = next(n for n in names if n.lower() == answer.lower())
            else:
                self.say("login.choice_invalid")
                continue
            if character := await self.current(account, name):
                return character
            self.say("login.load_failed")
        self.say("login.too_many_tries")
        return None

    # --- menu ------------------------------------------------------------------------------------------------

    async def read_description(self, account: Account, character: Character) -> None:
        """Righe di testo fino a una riga con solo `@`, al massimo `limits.description_max` caratteri."""
        if character.description:
            self.p.tell(self.t("login.description_old"), character.description)
        self.say("login.description_prompt", limit=balance.limits.description_max)
        lines: list[str] = []
        while True:
            if (line := await self.p.ask("", secret=False, strip=False)) is None:
                return
            if line.strip() == "@":
                break
            lines.append(line)
            if sum(len(x) + 1 for x in lines) >= balance.limits.description_max:
                self.say("login.description_full")
                break
        if fresh := await self.current(account, character.name):  # mentre si scriveva puo' aver giocato altrove
            fresh.description = "\n".join(lines)[:balance.limits.description_max]
            await fresh.save_to_db()

    async def change_password(self, account: Account) -> None:
        """Chiede la password attuale e, se e' giusta, la nuova; poi la salva e lo comunica."""
        if not await self.check_password(account, "login.password_current"):
            return
        if (new := await self.new_password()) is not None:
            await account.set_password(new)
            self.say("login.password_changed")

    async def delete_character(self, account: Account, character: Character) -> bool:
        """Cancella il personaggio dopo conferma; ritorna `True` se e' stato cancellato."""
        deleting, key = self.p.server.deleting_names, character.name.lower()
        if self.p.server.has_character(character.name):
            self.say("login.delete_playing", character=character.name)
            return False
        if key in deleting:
            self.say("login.delete_pending", character=character.name)
            return False
        deleting.add(key)  # nessun `await` dal controllo: finche' si aspetta la conferma nessuna connessione lo fa entrare in gioco
        try:
            if not await self.ask_yes_no("login.delete_confirm", character=character.name):
                return False
            await PlayerCharacter.delete_by_name(character.name, account)
        finally:
            deleting.discard(key)
        self.say("login.deleted", character=character.name)
        return True

    async def menu(self, account: Account, character: Character) -> str:
        """Menu principale; ritorna `"play"`, `"deleted"`, `"back"` (altro personaggio) o `"quit"`."""
        for _ in range(balance.limits.login_tries * 3):
            self.p.tell(self.t("login.menu", character=character.name))
            try:
                choice = await self.ask("login.menu_prompt")
            except Back:
                return "back"
            if choice is None:
                return "quit"
            match choice.lower():
                case "0":
                    return "quit"
                case "1":
                    if character.name.lower() not in self.p.server.deleting_names:
                        return "play"
                    self.say("login.delete_pending", character=character.name)  # un'altra connessione aspetta la conferma
                case "2":
                    await self.read_description(account, character)
                case "3":
                    await self.ask("login.press_enter_after", back=False, text=self.t("login.story"))
                case "4":
                    await self.change_password(account)
                case "c":
                    if await self.delete_character(account, character):
                        return "deleted"
                case _:
                    self.say("login.menu_invalid")
        return "quit"

    async def run(self) -> Character | None:
        """Ciclo di login: autentica, sceglie personaggio e menu; ritorna il personaggio da giocare o None."""
        while True:
            if (account := await self.authenticate()) is None:
                return None
            while True:
                try:
                    character = await self.select_character(account)
                except Back:
                    break  # `<` all'elenco: di nuovo il login
                if character is None or self.locked(character):
                    return None
                await self.ask("login.press_enter_after", back=False, text=self.t("login.motd"))
                match await self.menu(account, character):
                    case "play":
                        if (fresh := await self.current(account, character.name)) is None or self.locked(fresh):
                            return None
                        return fresh
                    case "quit":
                        return None
