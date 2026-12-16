"""Small SQLAlchemy column-construction helpers shared across models.

These exist because plain type inference does not give us what the
schema needs on its own:

- SQLAlchemy's own `Enum` type is fundamentally a *string* type: it
  computes its `VARCHAR` length from `len()` of each member's value,
  so it flat out cannot back an `IntEnum` (crashes on construction).
  There is no "native int enum" column type in SQLAlchemy — storing
  an `IntEnum` as a real `SMALLINT` needs a small `TypeDecorator`.
- A field typed as a plain `list`/`dict` gets no column type at all
  without an explicit `JSON` column.

`int_enum_column` wraps that `TypeDecorator` once so every int-enum
column in the schema is a genuine `SMALLINT` (small storage, fast
indexing) while still reading back as a real enum member in Python
(`isinstance(row.sex, Sex)`, `row.sex.name`, ...), not a bare int.
"""

from enum import IntEnum
from typing import Any, TypeVar

from datetime import datetime, timezone

import sqlalchemy as sa
from sqlalchemy.engine import Dialect
from sqlalchemy.orm import MappedColumn, mapped_column

E = TypeVar("E", bound=IntEnum)


def _int_enum_type(enum_cls: type[E]) -> sa.types.TypeDecorator:
    """Build a `TypeDecorator` storing `enum_cls` as a `SMALLINT`.

    Writes `int(member)`, reads back `enum_cls(value)` — so the column
    is a plain, indexable integer on disk, but a real `enum_cls`
    instance in Python once loaded.
    """

    class _IntEnumType(sa.types.TypeDecorator):
        impl = sa.SmallInteger
        cache_ok = True

        def process_bind_param(self, value: E | int | None, dialect: Any) -> int | None:
            """Scrive il membro dell'enum nel DB come intero (o `None`)."""
            return None if value is None else int(value)

        def process_result_value(self, value: int | None, dialect: Any) -> E | None:
            """Legge l'intero dal DB e ritorna il membro dell'enum (o `None`)."""
            return None if value is None else enum_cls(value)

    return _IntEnumType()


def int_enum_column(enum_cls: type[E], /, **column_kwargs: Any) -> MappedColumn:
    """Build a `Column` for an `IntEnum`, stored as a real `SMALLINT`."""
    return mapped_column(_int_enum_type(enum_cls), **column_kwargs)


def json_str_list_column(**column_kwargs: Any) -> MappedColumn:
    """Build a `Column` for a `list[str]` stored as JSON.

    Used for flag sets (room/mob flags, object extra/wear flags).
    Flags are read/interpreted in application code after a record is
    loaded, not filtered on in SQL, so a JSON column is a pragmatic
    choice here over a fully normalized flag-per-row join table; JSON
    is natively supported by both SQLite and PostgreSQL, so this
    stays portable if the project later moves to PostgreSQL.
    """
    return mapped_column(sa.JSON, **column_kwargs)


def json_int_dict_column(**column_kwargs: Any) -> MappedColumn:
    """Build a `Column` for a `dict[str, int]` stored as JSON.

    Used for per-character skill success percentages
    (`PlayerCharacter.skill_percentages`). Same pragmatic reasoning as
    `json_str_list_column`: read/interpreted in application code after
    a record is loaded, not filtered on in SQL, so a JSON column beats
    a fully normalized per-skill join table here, and stays portable
    to PostgreSQL later.
    """
    return mapped_column(sa.JSON, **column_kwargs)


def json_dict_list_column(**column_kwargs: Any) -> MappedColumn:
    """Build a `Column` for a `list[dict]` stored as JSON.

    Used for `PlayerCharacter.inventory`, the character's carried and worn objects: saved and
    loaded whole with the character (like ROM's player file), never queried in SQL.
    """
    return mapped_column(sa.JSON, **column_kwargs)


class UTCDateTime(sa.types.TypeDecorator):
    """Istante con fuso, sempre in UTC: `TIMESTAMP WITH TIME ZONE` in PostgreSQL, UTC senza fuso in SQLite.

    Si scrive solo con `datetime` con fuso (uno senza e' preso per UTC) e si legge sempre con fuso UTC, uguale su entrambi
    i database (asyncpg rifiuta un `datetime` con fuso per una colonna senza)."""

    impl = sa.DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        """Converte in UTC; SQLite non ha fuso: vi si scrive il valore UTC senza."""
        if value is None:
            return None
        value = value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)
        return value.replace(tzinfo=None) if dialect.name == "sqlite" else value

    def process_result_value(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        """Restituisce sempre un istante con fuso UTC."""
        return None if value is None else value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)
