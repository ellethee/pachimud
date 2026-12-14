"""Importing this package registers every ORM table on the shared registry.

SQLAlchemy resolves a `relationship()`'s string forward-ref (e.g.
`relationship(...)` on a field typed `Mapped[list["PlayerCharacter"]]`)
against its declarative registry the first time a mapper is configured, not
at class definition time. A module only ends up in that registry once it has
actually been imported somewhere in the running process — a
`TYPE_CHECKING`-only import never runs, so it doesn't count.

Every module below is imported here purely for that side effect, so anything
that imports `pachimud.database` (as `pachimud.server.pachimud_server` does)
is guaranteed to have the full model set registered before any query runs.
"""

from pachimud.account import models as _account_models  # noqa: F401
from pachimud.character import models as _character_models  # noqa: F401
from pachimud.messages import models as _message_models  # noqa: F401
from pachimud.zone.room import models as _room_models  # noqa: F401
