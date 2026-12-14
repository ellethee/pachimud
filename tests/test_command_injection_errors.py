"""Un comando con un tipo importato solo sotto TYPE_CHECKING da' un errore chiaro all'import, col nome del comando e del modulo."""

import textwrap
from pathlib import Path

import pytest

from pachimud.command.registry import COMMANDS



def test_command_with_unresolvable_annotation_names_command_and_module(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "ext_bad_cmd.py").write_text(textwrap.dedent('''
        from __future__ import annotations
        from typing import TYPE_CHECKING
        from pachimud.command.registry import command
        if TYPE_CHECKING:
            from pachimud.character.character import Character

        @command("rotto_ext")
        def rotto(character: Character) -> None: ...
    '''))
    monkeypatch.syspath_prepend(str(tmp_path))
    with pytest.raises(NameError, match=r"comando 'commands\..*\.rotto_ext'.*ext_bad_cmd.*TYPE_CHECKING"):
        __import__("ext_bad_cmd")
    assert "rotto_ext" not in COMMANDS
