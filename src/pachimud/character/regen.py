from pachimud.config.balance import balance
from pachimud.zone.room.flag_helpers import room_has_flag
from pachimud.zone.room.room import Room

from .character import Character
from .creature import Creature
from .enums import Position
from pachimud.character.light import burn
from pachimud.skill.memorize import tick_memorize
from pachimud.skill.followers import decharm
from pachimud.fight.combat import update_pos
from pachimud.skill.effects import revert_affect

from .saving import is_immortal, is_immortal_mob


def poison_damage(creature: Creature) -> int:
    """Il danno di un tick di veleno: con `slow poison` un quarto, almeno 1."""
    return max(1, balance.character.poison_damage // 4) if creature.is_affected("SLOW_POISON") else balance.character.poison_damage
def _regen_percent(position: Position) -> int:
    """Il moltiplicatore percentuale della rigenerazione in `position` (`balance.character.regen_percent`; 100 se non e' elencata)."""
    return balance.character.regen_percent.get(position.name, 100)


def _regen(current: int, maximum: int, percent: int) -> int:
    """Ritorna `current` aumentato di ~10% del massimo scalato da `percent`, senza superare `maximum`."""
    return min(maximum, current + max(1, maximum // 10 * percent // 100))


def _lower_condition(value: int) -> int:
    """Abbassa di 1 una condizione (fame/sete); `-1` (mai cambia) e 0 restano invariati."""
    return value - 1 if value > 0 else value


def bleed(creature: Creature) -> bool:
    """Chi e' moribondo o incapace perde 1 punto ferita a tick e a -11 muore: ritorna se e' morto."""
    if creature.position in (Position.MORTALLY_WOUNDED, Position.INCAPACITATED):
        creature.hit_points_current -= 1
        update_pos(creature)
        if creature.is_dead:
            creature.die()
            return True
    return False


def tick_affects(creature: Creature) -> list[str]:
    """Scala di un tick gli effetti temporanei di `creature` e toglie quelli scaduti; ritorna i nomi dei scaduti."""
    expired = []
    for name in list(creature.affects):
        creature.affects[name] -= 1
        if creature.affects[name] <= 0:
            del creature.affects[name]
            revert_affect(creature, name)  # ridona la CA e i punteggi che l'effetto aveva cambiato
            expired.append(name)
    if "PARALYSIS" in expired:
        update_pos(creature)  # chi era paralizzato si rialza (resta stordito solo se ferito)
    return expired


def _tick_effects(character: Character) -> list[str]:
    """Un tick degli effetti di `character`: la meditazione interrotta finisce, quelli scaduti se ne vanno (il fascino
    libera il seguace). Ritorna le chiavi dei messaggi `wear_off` (scaduti ora) ed `expiring` (scadono al prossimo tick)."""
    messages: list[str] = []
    manager = getattr(character.srv, "skill_manager", None)
    seated = character.position in (Position.RESTING, Position.SITTING)
    if character.is_affected("MEDITATE") and (character.fighting is not None or not seated):
        # Alzarsi, dormire, fuggire e combattere interrompono: la meditazione finisce ora, col suo messaggio.
        # i comandi (`stand`, `sleep`, `flee`, `set_fighting`) la interrompono subito con `interrupt_study`: qui la rete di sicurezza
        character.affects["MEDITATE"] = 1
    expired_now = tick_affects(character)
    if "CHARM" in expired_now:
        decharm(character)
    for name in expired_now:  # effetti temporanei: scadono dopo i loro tick
        if manager and (spell := manager.affect_skill(name)) and spell.message("wear_off") is not None:
            messages.append(f"skill:{spell.skill_id}.wear_off")
    for name, left in character.affects.items():  # pre-avviso: l'effetto scade al prossimo tick
        if left == 1 and manager and (spell := manager.affect_skill(name)) and spell.message("expiring") is not None:
            messages.append(f"skill:{spell.skill_id}.expiring")
    return messages


def _regain(character: Character, room: Room | None, percent: int) -> None:
    """Rigenera PF, mana e movimento di `character` di un tick; `percent` e' gia' scalato dalla posizione (e dal veleno)."""
    hp_percent = percent * (room.heal_rate if room else 100) // 100
    mana_percent = percent * (room.mana_rate if room else 100) // 100
    if character.hit_points_current < character.hit_points_max:
        character.hit_points_current = _regen(character.hit_points_current, character.hit_points_max, hp_percent)
        update_pos(character)
    if character.mana_current < character.mana_max:
        character.mana_current = _regen(character.mana_current, character.mana_max, mana_percent)
    if character.is_affected("MEDITATE"):  # +3 al recupero di mana
        character.mana_current = min(character.mana_max, character.mana_current + 3)
    if character.move_current < character.move_max:
        character.move_current = _regen(character.move_current, character.move_max, percent)


def tick_character(character: Character, room: Room | None = None) -> list[str]:
    """Applica un tick a `character`: veleno, fame/sete, rigenerazione HP/mana. Ritorna le chiavi di traduzione dei messaggi per il giocatore."""
    messages: list[str] = []
    if character.is_dead:
        return messages

    messages.extend(_tick_effects(character))

    for attr, text in (("hunger", "tick.hungry"), ("thirst", "tick.thirsty")):
        before = getattr(character, attr)
        after = before if character.is_affected("MIND_OVER_BODY") else _lower_condition(before)  # `APPLY_MOD_HUNGER/THIRST`
        if after != before:
            setattr(character, attr, after)
            if after == 0:
                messages.append(text)

    if burn(character):
        messages.append("tick.light_out")
    messages.extend(tick_memorize(character))

    percent = _regen_percent(character.position)
    if character.poison_ticks > 0:
        character.poison_ticks -= 1
        messages.append("tick.poison_burn")
        ended = character.poison_ticks == 0
        if ended:
            character.strength += character.poison_strength  # prima del danno: se uccide, la forza e' gia' restituita
            character.poison_strength = 0
        if not is_immortal(character) and character.take_damage(poison_damage(character)):
            return messages  # morto di veleno: `die()` ha gia' avvisato
        percent //= 4
        if ended:
            messages.append("tick.poison_gone")

    if bleed(character):
        return messages
    if room_has_flag(room, "NO_REGAIN"):  # niente recupero di PF, mana e movimento
        return messages
    _regain(character, room, percent)
    return messages


def tick_mob(mob: Creature) -> None:
    """Un tick per un mob: scadono gli effetti (chi dormiva per magia si sveglia), il veleno fa danno e alla fine
    restituisce la forza."""
    if mob.is_dead:
        return
    expired = tick_affects(mob)
    if "CHARM" in expired:  # scaduto il fascino, il seguace lascia il padrone e scappa
        decharm(mob)
    if "SLEEP" in expired and mob.is_sleeping:
        mob.is_awake = True
    if "POISON" in mob.affects or "POISON" in expired:
        if not is_immortal_mob(mob):
            mob.take_damage(poison_damage(mob))
        if "POISON" in expired and not mob.is_dead:
            mob.strength += mob.poison_strength
            mob.poison_strength = 0
    if mob.mana_current < mob.mana_max:  # recupero del mana dei mob: un punto per livello; serve ai soffi, che lo portano sotto zero
        mob.mana_current = min(mob.mana_max, mob.mana_current + max(1, mob.level))
    if not bleed(mob) and mob.hit_points_current < mob.hit_points_max and mob.position > Position.INCAPACITATED:
        mob.hit_points_current = _regen(mob.hit_points_current, mob.hit_points_max, _regen_percent(mob.position))
        update_pos(mob)
    if mob.move_current < mob.move_max:  # anche i mob recuperano il movimento, che ogni passo (vagare) consuma
        mob.move_current = _regen(mob.move_current, mob.move_max, _regen_percent(mob.position))
