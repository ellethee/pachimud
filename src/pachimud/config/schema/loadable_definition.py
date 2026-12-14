from typing import Self

from pydantic import BaseModel

from pachimud.config.loader import load_yaml
from pachimud.server import get_server


class LoadableDefinition(BaseModel):
    _def_path: str

    @classmethod
    def load_definition(cls, extra_path: str = "") -> Self:

        base_path = get_server().cfg.definition_path
        return load_yaml(f"{base_path}/{cls._def_path}{extra_path}", cls)
