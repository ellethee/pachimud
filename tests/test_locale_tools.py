from pathlib import Path

from pachimud.i18n.helpers import catalog_tools as ct


def _tree(tmp_path: Path) -> tuple[Path, Path]:
    """`locales/{it,en}` con un file di gruppo e `src/` con un modulo che cita delle chiavi."""
    loc, src = tmp_path / "locales", tmp_path / "src"
    for lang in ("it", "en"):
        (loc / lang / "commands").mkdir(parents=True)
    (loc / "it/commands/stats.yaml").write_text("# nota\nstats:\n  vitals: ciao\n  old: x\n", encoding="utf-8")
    (loc / "it/login.yaml").write_text("login:\n  name: Nome\n", encoding="utf-8")
    (loc / "en/login.yaml").write_text("login:\n  name: Name\n", encoding="utf-8")
    src.mkdir()
    (src / "m.py").write_text(
        'a = t("commands.stats.vitals")\nb = t("commands.newgroup.cmd.ok")\nc = t(f"login.kind_{x}")\n', encoding="utf-8"
    )
    return loc, src


def test_keys_in_code_literals_and_prefixes(tmp_path: Path) -> None:
    _, src = _tree(tmp_path)
    keys, prefixes = ct.keys_in_code(src, {"commands", "login"})
    assert keys == {"commands.stats.vitals", "commands.newgroup.cmd.ok"}
    assert prefixes == {"login.kind_"}


def test_add_key_uses_existing_file_or_creates_one_by_convention(tmp_path: Path) -> None:
    loc, _ = _tree(tmp_path)
    it = loc / "it"
    docs = ct.load_lang(it)
    assert ct.add_key(it, docs, "commands.stats.score.x", ct.TODO) == it / "commands/stats.yaml"
    assert ct.add_key(it, docs, "commands.newgroup.cmd.ok", ct.TODO) == it / "commands/newgroup.yaml"
    assert ct.add_key(it, docs, "linkdead.lost", ct.TODO) == it / "linkdead.yaml"
    assert ct.add_key(it, docs, "login.name.sub", ct.TODO) is None  # conflitto con una foglia
    ct.save(docs)
    assert ct.flat_keys(it, ct.load_lang(it)).keys() >= {"commands.newgroup.cmd.ok", "linkdead.lost"}
    assert "# nota" in (it / "commands/stats.yaml").read_text(encoding="utf-8")  # i commenti restano


def test_remove_key_prunes_empty_parents_and_empty_files(tmp_path: Path) -> None:
    loc, _ = _tree(tmp_path)
    it = loc / "it"
    docs = ct.load_lang(it)
    files = ct.flat_keys(it, docs)
    ct.remove_key(it, docs, "login.name", files["login.name"])
    ct.remove_key(it, docs, "commands.stats.old", files["commands.stats.old"])
    ct.save(docs)
    assert not (it / "login.yaml").exists()
    assert ct.flat_keys(it, ct.load_lang(it)) == {"commands.stats.vitals": it / "commands/stats.yaml"}


def test_format_is_idempotent_and_keeps_content(tmp_path: Path) -> None:
    f = tmp_path / "a.yaml"
    f.write_text("# c\nx:\n    - 1\n    -   2\ny:   'un testo'\n", encoding="utf-8")
    assert ct.format_file(f) is True
    assert "# c" in f.read_text(encoding="utf-8") and "'un testo'" in f.read_text(encoding="utf-8")
    assert ct.format_file(f) is False
