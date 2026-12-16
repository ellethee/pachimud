"""Caricamento delle estensioni: `percorso:modulo`, `definitions_path` (cartella, lista, funzione) e ricarica a caldo."""

import os
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from pachimud.command.registry import COMMANDS
from pachimud.config.paths import PACKAGED_DEFINITIONS
from pachimud.extensions import definitions_paths, load_extensions, reload_extensions
from pachimud.registries import isolated


@pytest.fixture
def clean(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Registri, `sys.path` e moduli `extt_*` ripuliti a fine test."""
    monkeypatch.setattr(sys, "path", list(sys.path))
    with isolated():
        yield
    for name in [n for n in sys.modules if n.startswith("extt_")]:
        del sys.modules[name]


def test_definitions_path_as_folder_list_or_function(tmp_path: Path, clean: None) -> None:
    for name in ("a", "b", "c"):
        (tmp_path / f"d_{name}").mkdir()
    (tmp_path / "extt_a.py").write_text("from pathlib import Path\ndefinitions_path = Path(__file__).parent / 'd_a'\n")
    (tmp_path / "extt_b.py").write_text("definitions_path = lambda: [__file__.rsplit('/', 1)[0] + '/d_b', __file__.rsplit('/', 1)[0] + '/manca']\n")
    (tmp_path / "extt_c.py").write_text("import os\ndefinitions_path = os.path.join(os.path.dirname(__file__), 'd_c')\n")
    (tmp_path / "extt_d.py").write_text("x = 1\n")  # nessun contenuto: nessuna cartella
    found = definitions_paths([f"{tmp_path}:extt_{n}" for n in "abcd"])
    assert [p.name for p in found] == ["d_a", "d_b", "d_c"]


def test_a_broken_extension_is_skipped_by_discovery_but_fails_loading(tmp_path: Path, clean: None) -> None:
    (tmp_path / "extt_rotto.py").write_text("raise RuntimeError('boom')\n")
    assert definitions_paths([f"{tmp_path}:extt_rotto"]) == []
    with pytest.raises(RuntimeError, match="boom"):
        load_extensions([f"{tmp_path}:extt_rotto"])


def test_hot_reload_picks_up_changed_code_and_is_all_or_nothing(tmp_path: Path, clean: None) -> None:
    from pachimud.command.registry import execute_command

    mod = tmp_path / "extt_hot.py"
    template = (
        "from pachimud.api import command\n\n@command('extt_hot')\ndef hot(character) -> None:\n    character.said.append({!r})\n"
    )

    class Who:
        said: list[str]

        def __init__(self) -> None:
            self.said, self.is_mob = [], False

    def run() -> list[str]:
        who = Who()
        execute_command(who, "extt_hot")  # type: ignore[arg-type]
        return who.said

    mod.write_text(template.format("v1"))
    spec = [f"{tmp_path}:extt_hot"]
    load_extensions(spec)
    assert run() == ["v1"]
    mod.write_text(template.format("v2"))
    os.utime(mod, (mod.stat().st_mtime + 10, mod.stat().st_mtime + 10))  # stessa dimensione e stesso secondo: senza, il .pyc vecchio vale
    reload_extensions(spec)
    assert run() == ["v2"]
    assert sum(1 for f in COMMANDS.values() if f.name == "extt_hot") == 1
    mod.write_text("def oops(:\n")
    with pytest.raises(SyntaxError):
        reload_extensions(spec)
    assert run() == ["v2"]  # tutto o niente: il comando di prima c'e' ancora


def test_content_reload_kind_extensions(tmp_path: Path, clean: None) -> None:
    """`reload_content(srv, "extensions")` reimporta i moduli di `cfg.extensions`."""
    from fakes import NS as SimpleNamespace

    from pachimud.content.reload import ReloadError, reload_content

    mod = tmp_path / "extt_rc.py"
    mod.write_text("calls = []\n")
    spec = f"{tmp_path}:extt_rc"
    srv: Any = SimpleNamespace(cfg=SimpleNamespace(extensions=[spec], definition_roots=[PACKAGED_DEFINITIONS]))  # le cartelle servono a riapplicare `definitions/commands`
    assert reload_content(srv, "extensions") == {"extensions": [spec]}
    first = sys.modules["extt_rc"]
    assert reload_content(srv, "extensions") and sys.modules["extt_rc"] is not first
    mod.write_text("def oops(:\n")
    os.utime(mod, (mod.stat().st_mtime + 20, mod.stat().st_mtime + 20))
    with pytest.raises(ReloadError):
        reload_content(srv, "extensions")
