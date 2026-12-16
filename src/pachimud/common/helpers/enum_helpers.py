from enum import Enum, IntFlag
from typing import TypeVar

IntFlagType = TypeVar("IntFlagType", bound=IntFlag)
EnumType = TypeVar("EnumType", bound=Enum)


def get_orred_flag(enum_item: type[IntFlagType], strings: list[str] | None) -> IntFlagType:
    """OR dei flag di `enum_item` nominati in `strings`; nomi ignoti e `None` non aggiungono nulla."""
    result: IntFlagType = enum_item(0)
    if strings is None:
        return result
    for string in strings:
        result |= getattr(enum_item, string.upper(), enum_item(0))
    return result


def validate_enum_name(enum_cls: type[EnumType], value: str) -> str:
    """Verifica che `value` sia il nome (case-insensitive) di un membro di `enum_cls`, e lo
    restituisce normalizzato in maiuscolo. Pensato per i `field_validator` dei loader YAML,
    cosi' un typo nel nome di un enum (es. `sector_type: CTIY`) viene segnalato al caricamento
    del file invece che silenziosamente al momento dell'import su DB."""
    name = value.strip().upper()
    if name not in enum_cls.__members__:
        valid = ", ".join(enum_cls.__members__)
        raise ValueError(f"valore non valido {value!r} per {enum_cls.__name__}, atteso uno tra: {valid}")
    return name
