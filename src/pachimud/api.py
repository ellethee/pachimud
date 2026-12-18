"""API pubblica per le estensioni (handler di magia, spec_proc, comandi): importare da qui, non dai moduli interni.

Questi nomi restano stabili anche se il codice del motore si riorganizza; tutto il resto (`pachimud.skill.effects._tell`,
`pachimud.fight.combat` oltre `damage`...) puo' cambiare senza preavviso.

    from pachimud.api import damage, saves_spell, spell_handler, tell

    @spell_handler("risonanza")
    def risonanza(skill, caster, target, level):
        tell(skill, "drain", target, target=target.name)
        damage(caster, target, level, skill)

Registrazione: `spell_handler`, `object_handler`, `mob_special`, `object_special`, `room_special`, `command`,
`trigger_condition`, `trigger_action`, `mob_field` (campo YAML in piu' dei mob, in `Mob.ext`), `on_event` (`startup`, `second`, `hour`, `week`... e di gioco: `kill(killer, victim)`, `death(victim, killer)`, `login(character)`); `zone_file` (file YAML di zona in piu', es. `invasion*.yaml`; il suo `check=` riceve un `Report` e segnala con `ERROR`/`WARNING` e `yaml_line`), `gmcp_package` (pacchetto GMCP in piu'), `object_field` (campo YAML in piu' degli oggetti, in `proto.ext`), `model_module` (modulo con i modelli/tabelle proprie dell'estensione) + `character_deleter` (pulizia alla cancellazione di un personaggio), `character_state` + `CharacterExt` (stato persistente per personaggio in una tabella `ext_<nome>`, usato come `ch.ext[nome]`), `take_refusal` (un'estensione rifiuta `take`), `area_info` (un'estensione risponde a `area info` per certe stanze), `zone_loader` (legge i file di zona dell'estensione), `room_view` (righe in piu' nella descrizione di una stanza), `aggression_spare` (un mob aggressivo risparmia un bersaglio), `pvp_allowed`/`death_rule`/`death_save`/`quit_blocker`/`spell_blocker`/`prompt_token`/`vitals_field` (regole su PKILL, morte, uscita, magie, lettere del prompt e campi GMCP, `hooks.py`); `game_settings` (i numeri di gioco dell'estensione, in `definitions/tables/<nome>.yaml`); helper `online_characters`/`find_online` (i personaggi collegati, uno per nome), `clan_of`/`members_online` (il clan di un personaggio e i suoi membri connessi), `send_to_room` (sposta fuori dal combattimento), `find_item`/`find_character` (oggetto nell'inventario o a terra, personaggio per nome: i comandi degli Immortali), `group_mates`, costante `IMPLEMENTOR`; helper `responsible` (chi risponde di un'uccisione) e `vanish` (un mob esce dal gioco senza cadavere). soffi, handler dei negozi e intercettatori (`breath_weapon`, `breath_warning`, `shop_handler`, `command_interceptor`). Togliere una registrazione: `unregister_*`; nei test `isolated_registries()`."""

from __future__ import annotations

from logging import getLogger

from pachimud.character.saving import saves_spell
from pachimud.character.saving import IMPLEMENTOR
from pachimud.command.wiz import _find_char as find_character
from pachimud.command.registry import (async_command, command, command_interceptor, requires_level, unregister_command,
                                        unregister_command_interceptor)
from pachimud.fight.breath import breath_resistance, breath_warning, breath_weapon, unregister_breath_weapon
from pachimud.shop.handlers import shop_handler, unregister_shop_handler
from pachimud.common.helpers.dice import roll
from pachimud.common.helpers.target import find_item, get_character_target
from pachimud.character.ext_state import ext_of
from pachimud.database.ext_state import CharacterExt
from pachimud.fight.combat import damage, update_pos
from pachimud.fight.responsible import responsible, vanish
from pachimud.common.helpers.online import clan_of, find_online, members_online, online_characters, send_to_room
from pachimud.content.report import ERROR, WARNING, Issue, Report, yaml_line
from pachimud.config.tables import settings as game_settings
from pachimud.hooks import aggression_spare, character_deleter, character_state, model_module, area_info, death_rule, death_save, prompt_token, pvp_allowed, quit_blocker, spell_blocker, room_view, take_refusal, vitals_field, zone_file, zone_loader
from pachimud.hooks import gmcp_package as _gmcp_package
from pachimud.mob.schema.extra_fields import mob_field, unregister_mob_field
from pachimud.object.schema.extra_fields import object_field, unregister_object_field
from pachimud.registries import isolated as isolated_registries
from pachimud.skill.effects import apply_affect, revert_affect
from pachimud.skill.handlers import object_handler, spell_handler, unregister_object_handler, unregister_spell_handler
from pachimud.spec import mob_special, object_special, room_special
from pachimud.spec.registry import unregister as unregister_special
from pachimud.weather.events import subscribe as on_event
from pachimud.trigger.registry import trigger_action, trigger_condition, unregister_trigger_action, unregister_trigger_condition
from pachimud.skill.effects import _group_mates as group_mates
from pachimud.skill.effects import _tell
from pachimud.skill.effects import _room
from pachimud.server.gmcp import italian_routes as routes

from pachimud.character.character import Character
from pachimud.character.creature import Creature
from pachimud.mob.mob import Mob
from pachimud.object.object import Object
from pachimud.skill.schema.loader_skill import LoaderSkill
from pachimud.zone.room.room import Room

log = getLogger(__name__)


def gmcp_package(name: str):  # noqa: ANN201
    """Decoratore: `fn(player) -> dict` da' i dati del pacchetto GMCP `name` per il client italiano (inviato solo se cambia); registra anche la richiesta `<name>.Get`."""

    routes.gmcp_router.route(f"{name}.Get", routes.schemas.GMCPBaseModel)(routes._get)
    return _gmcp_package(name)


_WARNED: set[tuple[str, str]] = set()
"""Coppie (skill, chiave) gia' segnalate come assenti: un avviso solo, non uno a ogni lancio."""

__all__ = [
    "ERROR", "WARNING", "Issue", "Report", "yaml_line", "find_online", "online_characters", "clan_of", "members_online", "send_to_room", "IMPLEMENTOR", "CharacterExt", "character_state", "model_module", "character_deleter", "ext_of", "aggression_spare", "area_info", "apply_affect", "async_command", "gmcp_package", "object_field", "room_view", "take_refusal", "unregister_object_field", "zone_file", "zone_loader", "command", "death_rule", "death_save", "damage", "echo_room", "find_character", "find_item", "get_character_target", "group_mates", "game_settings", "heal", "isolated_registries", "mob_field", "mob_special", "on_event", "prompt_token", "pvp_allowed", "quit_blocker", "spell_blocker", "unregister_mob_field", "object_handler",
    "object_special", "responsible", "requires_level", "revert_affect", "roll", "room_special", "saves_spell", "spell_handler", "tell", "trigger_action",
    "trigger_condition", "unregister_command", "breath_weapon", "breath_warning", "command_interceptor", "shop_handler", "unregister_breath_weapon", "breath_resistance",
    "unregister_command_interceptor", "unregister_shop_handler", "unregister_object_handler", "unregister_special", "unregister_spell_handler",
    "unregister_trigger_action", "unregister_trigger_condition", "vanish", "vitals_field",
    # tipi, per annotare handler, comandi e spec_proc senza importare dai moduli interni
    "Character", "Creature", "LoaderSkill", "Mob", "Object", "Room",
]


def tell(skill: LoaderSkill, key: str, who: Creature, **params: str) -> None:
    """Manda a `who` il testo `key` della magia (`messages:` del suo YAML, chiave `skill:<id>.<key>`), nella sua lingua.
    `params` riempie i segnaposto (`{target}`...). Se la skill non ha quel testo non manda nulla e scrive un avviso nel log
    (una volta sola per skill e chiave): l'handler chiede un messaggio che il YAML non ha. `validate` fa lo stesso controllo
    sulle chiamate scritte con una chiave fissa (`handler-message-missing`)."""

    _warn_missing(skill, key)
    _tell(skill, key, who, **params)


def echo_room(skill: LoaderSkill, key: str, caster: Creature, target: Creature) -> None:
    """Il testo `key` della magia per chi e' nella stanza, escluso chi lancia e il bersaglio (segnaposto `{player}`, `{target}`);
    avvisa nel log, una volta, se la skill non ha quel testo."""

    _warn_missing(skill, key)
    _room(skill, key, caster, target)


def heal(target: Creature, amount: int) -> int:
    """Ridona fino a `amount` punti ferita (senza superare il massimo), aggiorna la posizione e ritorna quanti ne ha ridati."""
    gained = max(0, min(amount, target.hit_points_max - target.hit_points_current))
    target.hit_points_current += gained
    update_pos(target)
    return gained


def _warn_missing(skill: LoaderSkill, key: str) -> None:
    """Un avviso nel log, una volta per skill e chiave, se `skill` non ha il messaggio `key`."""
    if skill.message(key) is None and (skill.skill_id, key) not in _WARNED:
        _WARNED.add((skill.skill_id, key))
        log.warning("Skill '%s': l'handler usa il messaggio '%s' ma 'messages:' non lo ha (skill:%s.%s)", skill.skill_id, key, skill.skill_id, key)
