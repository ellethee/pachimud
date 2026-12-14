"""Comandi dichiarati in YAML, senza Python: `type:` in una voce di `definitions/commands/*.yaml` (nucleo, estensioni, contenuti).

- `toggle`: accende o spegne un flag con due messaggi (`on`, `off`). Il flag e' una preferenza del personaggio (`brief`, `nogossip`)
  o, con `scope: server`, un attributo del server (`nokill`). `refuse_args`: con un argomento non fa nulla e mostra quel messaggio.
- `move`: un passo in una direzione (`north`...).
- `position`: sit, stand, rest, sleep: porta il personaggio nella posizione, con i messaggi `already`, `to_me`, `to_room` (e `fighting`,
  facoltativo); in piedi in combattimento o in sella non si puo'.
- `text`: mostra un testo lungo di `texts/<nome>.<lingua>.txt` nella lingua del giocatore.
- `skill`: esegue l'azione (`action:`) della skill `skill` contro la creatura nominata o chi combatte con il giocatore (`skill/actions.py`).

Alias, livello, posizione minima, `waits` e `group` sono i campi comuni (`command/definitions.py`); i messaggi sono chiavi dei cataloghi
di traduzione (it + en), quindi un'estensione porta con se' anche i suoi `locales/`. Un comando con logica propria resta in Python."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from pachimud.character.creature import Creature
from pachimud.character.enums import Position
from pachimud.common.helpers.texts import read_text
from pachimud.skill.memorize import interrupt_study

from .args import MaybeCritter
from .registry import CommandWithInfos, command

Runner = Callable[..., None]


def _toggle(name: str, spec: dict[str, Any]) -> Runner:
    """`toggle`: inverte il flag e dice com'e' ora; sul server (`scope: server`) il flag e' un attributo di `character.srv`."""
    flag, messages, refuse = spec["flag"], spec["messages"], spec.get("refuse_args")
    on_server = spec.get("scope") == "server"

    def run(character: Creature, *words: str) -> None:
        if on_server:
            on = not getattr(character.srv, flag, False)
            setattr(character.srv, flag, on)
        else:
            prefs = getattr(character, "preferences", None)
            if prefs is None:  # un mob non ha preferenze
                return
            if refuse and words:
                character.message(character.t(refuse))
                return
            on = flag not in prefs
            character.preferences = [*prefs, flag] if on else [p for p in prefs if p != flag]  # type: ignore[attr-defined]  # riassegnata: il dirty tracking non vede le mutazioni
        character.message(character.t(messages["on" if on else "off"]))

    return run


def _move(name: str, spec: dict[str, Any]) -> Runner:
    """`move`: `movement.move` nella direzione (cercata a ogni uso: i test e le estensioni possono sostituirla)."""
    direction = spec["direction"]

    def run(character: Creature, *_: str) -> None:
        from . import movement  # in funzione: importarlo qui metterebbe `movement` per primo nell'ordine di registrazione

        movement.move(character, direction)

    return run


def _position(name: str, spec: dict[str, Any]) -> Runner:
    """`position`: se il personaggio e' gia' li' lo dice, altrimenti cambia posizione e avvisa lui e la stanza."""
    target, messages = Position[spec["position"]], spec["messages"]

    def run(character: Creature, *_: str) -> None:
        if character.position == target:
            character.message(character.t(messages["already"]))
            return
        if character.position == Position.FIGHTING:  # vale per sleep, rest, sit e stand
            character.message(character.t(messages.get("fighting", "errors.not_while_fighting")))
            return
        if character.position == Position.MOUNTED:
            character.message(character.t("errors.not_while_mounted"))
            return
        if target in (Position.STANDING, Position.SLEEPING):
            interrupt_study(character)  # alzarsi e dormire interrompono studio e meditazione
        character.position = target
        character.qrm(to_me=messages["to_me"], to_room=messages["to_room"])

    return run


def _text(name: str, spec: dict[str, Any]) -> Runner:
    """`text`: il testo `texts/<nome>.<lingua>.txt` (poi nella lingua predefinita, poi senza lingua), a uno strato piu' in fondo se c'e'."""
    text = spec.get("text") or name

    def run(character: Creature, *_: str) -> None:
        cfg = getattr(character.srv, "cfg", None)
        roots = list(cfg.definition_roots) if cfg else []
        lang = character.player.language if character.player else None
        character.tell(read_text(roots, text, lang, getattr(cfg, "default_language", "en")) or "")

    return run


def _skill(name: str, spec: dict[str, Any]) -> Runner:
    """`skill`: l'azione della skill, con il bersaglio risolto come i comandi Python (`MaybeCritter`: una parola sconosciuta lo dice)."""
    skill_id = spec["skill"]

    def run(character: Creature, target: MaybeCritter = None, *_: str) -> None:
        from pachimud.skill.actions import perform  # in funzione: importa i moduli dei comandi, che qui si stanno ancora registrando

        perform(character, skill_id, target)

    return run


BUILDERS: dict[str, Callable[[str, dict[str, Any]], Runner]] = {"toggle": _toggle, "move": _move, "position": _position, "text": _text, "skill": _skill}
"""Tipo -> funzione che costruisce il comando da `(nome, campi)`."""


def declare(name: str, spec: dict[str, Any]) -> CommandWithInfos:
    """Registra il comando `name` di tipo `spec["type"]`. Gruppo e descrizione sono i valori di partenza: alias, livello e posizione minima
    li applica `layers` come per ogni comando, cosi' un altro strato li puo' cambiare."""
    run = BUILDERS[spec["type"]](name, spec)
    description = spec.get("description") or ""
    run.__name__, run.__doc__ = f"{spec['type']}_{name}", description
    return command(name, description=description, group=spec.get("group") or "declared", group_description=spec.get("group_description") or "")(run)
