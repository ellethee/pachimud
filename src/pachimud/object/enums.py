from enum import IntEnum, auto

# Dizionario di lookup per la forza (da 1 a 25)
# Valori puramente indicativi basati sul bilanciamento ROM/Diku standard
TABELLA_FORZA_CARRY = {
    1: 3,
    2: 5,
    3: 7,
    4: 10,
    5: 15,
    6: 20,
    7: 25,
    8: 30,
    9: 35,
    10: 40,
    11: 45,
    12: 50,
    13: 55,
    14: 60,
    15: 65,
    16: 70,
    17: 80,
    18: 100,
    19: 130,
    20: 160,
    21: 200,
    22: 250,
    23: 310,
    24: 380,
    25: 450,
}


class ObjectType(IntEnum):
    """Il tipo di un oggetto, con gli stessi numeri e lo stesso ordine (`ITEM_*`).

    Il significato dei quattro valori dipende dal tipo ; in PachiMud i valori
    hanno un nome nei prototipi di `item/schema/loader_object.py`, uno per tipo:

    - `LIGHT`: `hours` = value[2] (0 spenta, negativo eterna).
    - `SCROLL`, `POTION`: `level` = value[0], `spells` = value[1..3].
    - `WAND`, `STAFF`: `level` = value[0], `max_charges` = value[1], `charges` = value[2], `spell` = value[3].
    - `WEAPON`: `dice_count` = value[1], `die_size` = value[2], `weapon_type` = value[3]
      (2/3 taglio, 6/7 contundente, 11 perforante); value[0] non e' usato, non c'e' bonus.
    - `ARMOR`: `armor_class` = value[0] (positivo migliora la CA, negativo = maledetta).
    - `CONTAINER`: `max_weight` = value[0], `container_flags` = value[1], `key_vnum` = value[2].
    - `DRINKCON`: `capacity` = value[0], `units` = value[1], `liquid` = value[2], `poisoned` = value[3].
    - `FIREWEAPON`: `strength` = value[0], `range_bonus` = value[2], `ammo_type` = value[3]. `MISSILE`: `break_chance` = value[0],
      `dice_count` = value[1], `die_size` = value[2], `ammo_type` = value[3].
    - `FOOD`: `hours` = value[0], `poisoned` = value[3]. `MONEY`: `gold` = value[0].
    - `KEY`: `key_type` = value[0]. `AUDIO`: `frequency` = value[0] (multiplo di 15, 0 mai).
    - `PORTAL`: `duration` = value[0] (ore-mud, -1 = non scompare), `destination` = value[1] (vnum della stanza); `enter` lo usa.
    - `BOOK`: `language` = value[0]. `CORPSE`: `souls` = value[0]. `OINTMENT`: come una bacchetta (`level`, `max_uses`, `uses`,
      `spell`), `ALCHEMY`: `applies_to`, `duration`, `effect`; solo dichiarati, senza comportamento.
    - `LIFESAVER`, `FURNISHING`, `PRECIOUS`, `RAW_MATERIAL`, `PROCESSED_MATERIAL`, `CRAFTED`, `MERCHANT`, `MOUNT_FOOD`: tipi di
      altri dichiarati, senza valori e senza comportamento.
    - Gli altri tipi non hanno valori e restano generici finche' non servono.

    `affects` (fino a 5 coppie `APPLY_*` -> modificatore) vale per ogni tipo."""

    LIGHT = auto()
    SCROLL = auto()
    WAND = auto()
    STAFF = auto()
    WEAPON = auto()
    FIREWEAPON = auto()
    MISSILE = auto()
    TREASURE = auto()
    ARMOR = auto()
    POTION = auto()
    WORN = auto()
    OTHER = auto()
    TRASH = auto()
    TRAP = auto()
    CONTAINER = auto()
    NOTE = auto()
    DRINKCON = auto()
    KEY = auto()
    FOOD = auto()
    MONEY = auto()
    PEN = auto()
    BOAT = auto()
    AUDIO = auto()
    BOARD = auto()
    TREE = auto()
    ROCK = auto()
    FOUNTAIN = auto()
    # Altri tipi, in coda per non cambiare i numeri esistenti
    LIFESAVER = auto()
    BOOK = auto()
    CORPSE = auto()
    PORTAL = auto()
    FURNISHING = auto()
    PRECIOUS = auto()
    RAW_MATERIAL = auto()
    PROCESSED_MATERIAL = auto()
    CRAFTED = auto()
    MERCHANT = auto()
    MOUNT_FOOD = auto()
    ALCHEMY = auto()
    OINTMENT = auto()


class ObjectWearPosition(IntEnum):
    """Positions where an object can be worn."""

    LIGHT = auto()  # Luce (Torcia/Lanterna tenuta in mano)
    FINGER_L = auto()  # Anello Dito Sinistro
    FINGER_R = auto()  # Anello Dito Destro
    NECK_1 = auto()  # Collo 1 (Collane/Amuleti)
    NECK_2 = auto()  # Collo 2
    BODY = auto()  # Corpo (Armatura principale/Corazza)
    HEAD = auto()  # Testa (Elmo/Cappello)
    LEGS = auto()  # Gambe (Schieri/Pantaloni)
    FEET = auto()  # Piedi (Stivali)
    HANDS = auto()  # Mani (Guanti)
    ARMS = auto()  # Braccia (Maniche/Copribraccia)
    SHIELD = auto()  # Scudo (Indossato sul braccio secondario)
    ABOUT = auto()  # Attorno al Corpo (Mantello)
    WAIST = auto()  # Vita (Cintura)
    WRIST_L = auto()  # Polso Sinistro (Bracciali)
    WRIST_R = auto()  # Polso Destro
    WIELD = auto()  # Impugnato (Arma Primaria)
    HOLD = auto()  # Tenuto (Oggetti magici/Pergamene/Reliquie)
    EYES = auto()  # Occhi (Occhiali, Bende, Maschere)
    FACE = auto()  # Viso (Maschere, Trucco)
    EAR_L = auto()  # Orecchio Sinistro (Orecchini)
    EAR_R = auto()  # Orecchio Destro (Orecchini)
    BACK = auto()  # Schiena (Zaini, Distinto dal mantello WEAR_ABOUT)
    WEAR_DUAL_WIELD = auto()  # Indossato per il doppio impugnamento (Arma secondaria)
    LOADED = auto()  # Proiettile incoccato nell'arma da lancio
