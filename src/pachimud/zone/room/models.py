"""Tabella degli oggetti lasciati a terra nelle stanze `SAVE_ROOM`."""

from sqlalchemy.orm import Mapped, mapped_column

from pachimud.database.base import Base
from pachimud.database.sa_helpers import json_dict_list_column


class RoomObjects(Base):
    """Gli oggetti a terra di una stanza `SAVE_ROOM`, nel formato di `Object.to_json`."""

    __tablename__ = "room_objects"

    room_vnum: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    objects: Mapped[list[dict]] = json_dict_list_column(default=list, nullable=False)
