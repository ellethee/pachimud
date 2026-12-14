# /* Skills include spells as a particular case. */

class BaseSkill:
    def __init__(self):
        self.name = None  # Name of skill
        self.skill_level: dict[str, int] = {}  # Level needed, by class id
        self.rating: dict[str, int] = {}  # How hard it is to learn, by class id
        self.spell_fun = None  # Spell pointer (for spells)
        self.target = 0  # Legal targets
        self.minimum_position = 0  # Position for caster / user
        self.pgsn = None  # Pointer to associated gsn
        self.slot = 0  # Slot for #OBJECT loading
        self.min_mana = 0  # Minimum mana used
        self.beats = 0  # Waiting time after use
        self.noun_damage = None  # Damage message
        self.msg_off = None  # Wear off message
        self.msg_obj = None  # Wear off message for objects
