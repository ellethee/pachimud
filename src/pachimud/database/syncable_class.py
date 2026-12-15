import dataclasses
from logging import getLogger
from typing import Any, Callable, ClassVar, Self, TypeVar

import sqlalchemy as sa
from sqlalchemy import inspect, select
from sqlalchemy.orm.strategy_options import _AbstractLoad
from sqlalchemy.sql._typing import _ColumnExpressionArgument

from pachimud.database.base import Base
from pachimud.server.instance import get_server

log = getLogger(__name__)
BaseType = TypeVar("BaseType", bound="Base")
Undefined = object()


@dataclasses.dataclass
class Syncable:
    """Base class for domain dataclasses that load themselves from an ORM row.

    A subclass sets `db_model` (a `ClassVar`) to the SQLAlchemy model it
    mirrors. Two more `ClassVar`s are optional:

    - `field_converters`: a `{field_name: callable}` map for any field
      whose on-disk representation differs from the domain type (e.g. a
      string column that needs to become an `IntEnum`). Applied to the
      raw ORM value before it's handed to the dataclass constructor.
    - `eager_load`: `selectinload(...)`-style loader options for
      relationship attributes the subclass wants populated. Anything
      *not* listed here is left at whatever default the dataclass field
      declares (typically `None` or an empty list) rather than
      triggered as a lazy load — a lazy load on an async session
      outside a greenlet raises `MissingGreenlet`, so this class never
      attempts one.

    This does **not** recursively materialize a nested domain object
    graph: a relationship field (e.g. `Character.current_room`) is
    filled with the *ORM* row if eager-loaded, or left at its default
    if not — never automatically converted into another `Syncable`.
    That's a separate, not yet designed piece.
    """

    id: int = 0
    db_model: ClassVar[type[Base]]

    field_converters: ClassVar[dict[str, Any]] = {}
    field_unconverters: ClassVar[dict[str, Any]] = {}
    eager_load: ClassVar[tuple[_AbstractLoad, ...]] = ()

    @classmethod
    def _from_row(cls, row: Any) -> Self:
        """Build an instance of `cls` from a loaded `db_model` row.

        Only column/relationship names that exist on the row's mapped
        class *and* are actually loaded (per `sqlalchemy.inspect`) are
        copied — anything unloaded (typically a relationship missing
        from `eager_load`) is skipped, leaving the dataclass field at
        its own default instead of forcing a lazy load.
        """
        unloaded = sa.inspect(row).unloaded
        kwargs: dict[str, Any] = {}
        for f in dataclasses.fields(cls):
            if f.name in unloaded or not hasattr(type(row), f.name):
                continue
            value = getattr(row, f.name)
            converter = cls.field_converters.get(f.name)
            kwargs[f.name] = converter(value) if converter else value
            log.debug("Setting field %s to value %s", f.name, kwargs[f.name])
        return cls(**kwargs)

    def _to_row(self, row: Any) -> bool:
        for f in inspect(self.db_model).columns.values():
            if f.name == "id" or not hasattr(type(row), f.name):
                continue
            converter = type(self).field_unconverters.get(f.name)
            value = getattr(self, f.name, Undefined)
            if value is Undefined and converter is None:
                raise AttributeError(
                    f"{type(self).__name__} instance has no `{f.name}` attribute and no converter is defined."
                )
            setattr(row, f.name, converter(self, row, value) if converter else value)

        return True

    @classmethod
    async def load_from_db_and_create(
        cls,
        *whereclause: _ColumnExpressionArgument[bool],
        post_hook: Callable | None = None,
    ) -> Self | None:
        """Load the first `db_model` row matching `filters` and wrap it as `cls`."""

        if cls.db_model is None:
            raise TypeError(
                f"{cls.__name__} must set `db_model` to use load_from_db_and_create()."
            )

        server = get_server()
        async with server.get_session() as session:
            statement = select(cls.db_model).where(*whereclause)
            for option in cls.eager_load:
                statement = statement.options(option)
            result = await session.execute(statement)
            row = result.scalar_one_or_none()
            if row is None:
                return None
            instance = cls._from_row(row)
            if post_hook:
                await post_hook(row, instance)
            return instance

    async def fetch_row(self, session: Any) -> Any:
        """La riga di `self` in `session` (nuova, non ancora aggiunta, se manca)."""

        if self.db_model is None:
            raise TypeError(
                f"{type(self).__name__} must set `db_model` to use save_to_db()."
            )
        if not hasattr(self, "id"):
            raise AttributeError(
                f"{type(self).__name__} instance has no `id` attribute."
            )
        row = await session.get(self.db_model, self.id)
        return self.db_model() if row is None else row

    def fill_row(self, session: Any, row: Any) -> None:
        """Copia `self` in `row` e la aggiunge a `session`: sincrona, cosi' piu' oggetti si possono fotografare senza che il gioco
        cambi nel mezzo (`Character.save_to_db` con i personaggi legati da un passaggio di mano)."""
        self._to_row(row)
        session.add(row)

    async def write_row(self, session: Any, on_copied: Callable[[], None] | None = None) -> Any:
        """Scrive `self` nella sua riga dentro `session` (la crea se manca) e ne ritorna la riga, con `id` assegnato; non conferma:
        chi chiama decide la transazione (`save_to_db`, o `Character.save_to_db` con gli stati delle estensioni).
        `on_copied` (sincrona) gira subito dopo la copia in `row`, senza `await` in mezzo: li' si fotografa cio' che deve essere dello
        stesso istante della riga (gli stati delle estensioni)."""

        row = await self.fetch_row(session)
        self.fill_row(session, row)
        if on_copied is not None:
            on_copied()
        await session.flush()
        return row

    async def save_to_db(self) -> bool:
        """Salva `self` nella sua riga, in una transazione."""

        async with get_server().get_session() as session:
            row = await self.write_row(session)
            await session.commit()
        self.id = row.id  # type: ignore
        return True
