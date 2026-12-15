"""Formattazione, pulizia ed equalizzazione dei file YAML dei cataloghi (`<locales>/<lingua>/**/*.yaml`).

Si usa ruamel.yaml in modalita' round-trip, cosi' commenti e stile dei testi restano com'erano."""

import ast
import re
from pathlib import Path
from typing import Any

from ruamel.yaml import YAML
from ruamel.yaml.comments import CommentedMap
from io import StringIO

from pachimud.server.colors import is_color_tag

TODO = "TODO"
_PLACEHOLDER = re.compile(r"\{(\w+)\}")
_KEY = re.compile(r"[a-z][a-z0-9_]*(\.[a-z0-9_]+)+")
_PREFIX = re.compile(r"[a-z][a-z0-9_]*(\.[a-z0-9_]+)*\.")


def _yaml() -> YAML:
    """Istanza ruamel con lo stile dei file del progetto (mappe a 2, liste con il trattino rientrato di 2)."""
    y = YAML(typ="rt")
    y.preserve_quotes = True
    y.indent(mapping=2, sequence=4, offset=2)
    y.width = 1_000_000  # niente a-capo automatici nei testi lunghi
    return y


def _dump(data: Any) -> str:
    """Testo YAML di `data` come lo scriverebbe il formatter."""

    out = StringIO()
    _yaml().dump(data, out)
    return out.getvalue()


def format_file(path: Path, write: bool = True) -> bool:
    """Riformatta `path`; ritorna True se il testo cambia (con `write=False` non scrive)."""
    old = path.read_text(encoding="utf-8")
    data = _yaml().load(old)
    if data is None:
        return False
    new = _dump(data)
    if new == old:
        return False
    if write:
        path.write_text(new, encoding="utf-8")
    return True


def yaml_files(root: Path) -> list[Path]:
    """Tutti i `.yaml` sotto `root` (o `root` stesso se e' un file)."""
    return [root] if root.is_file() else sorted(root.rglob("*.yaml"))


def keys_in_code(src: Path, roots: set[str]) -> tuple[set[str], set[str]]:
    """Chiavi di traduzione citate nel codice: `(letterali, prefissi)`.

    Letterale = stringa tipo `commands.stats.score.x` il cui primo pezzo e' una radice dei cataloghi; prefisso =
    stringa che finisce con un punto (`"commands.stats.alignment."`, anche dentro una f-string), cioe' chiavi
    composte a runtime: tutte quelle che iniziano cosi' vanno considerate usate."""
    keys: set[str] = set()
    prefixes: set[str] = set()
    for path in src.rglob("*.py"):
        if "migrations" in path.parts:  # nomi di tabelle e colonne (`room.id`), non chiavi di traduzione
            continue
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.JoinedStr):  # `f"a.b.obj_evil{plural}"`: il pezzo prima di `{...}` e' un prefisso
                for part, nxt in zip(node.values, node.values[1:]):
                    if isinstance(part, ast.Constant) and isinstance(part.value, str) and isinstance(nxt, ast.FormattedValue):
                        if part.value.split(".")[0] in roots and re.fullmatch(r"[a-z][a-z0-9_.]*", part.value):
                            prefixes.add(part.value)
            if not (isinstance(node, ast.Constant) and isinstance(node.value, str)):
                continue
            text = node.value
            if text.split(".")[0] not in roots:
                continue
            if _KEY.fullmatch(text) and not text.endswith("_"):
                keys.add(text)
            elif _PREFIX.fullmatch(text) or _KEY.fullmatch(text):  # `"a.b."` o `"a.sex_"` seguiti da `{...}`
                prefixes.add(text)
    return keys, prefixes


def load_lang(lang_dir: Path) -> dict[Path, CommentedMap]:
    """File YAML di una lingua con il loro contenuto (i file vuoti sono mappe vuote)."""
    y = _yaml()
    return {p: y.load(p.read_text(encoding="utf-8")) or CommentedMap() for p in sorted(lang_dir.rglob("*.yaml"))}


def _prefix(lang_dir: Path, path: Path) -> tuple[str, ...]:
    """Parti della cartella (relative alla lingua) del file: sono il prefisso delle sue chiavi."""
    return path.parent.relative_to(lang_dir).parts


def flat_keys(lang_dir: Path, docs: dict[Path, CommentedMap]) -> dict[str, Path]:
    """`{chiave completa: file}` di tutte le foglie."""
    found: dict[str, Path] = {}

    def walk(node: Any, prefix: str, path: Path) -> None:
        for k, v in node.items():
            if isinstance(v, dict):
                walk(v, f"{prefix}{k}.", path)
            else:
                found[f"{prefix}{k}"] = path

    for path, doc in docs.items():
        pre = _prefix(lang_dir, path)
        walk(doc, ".".join(pre) + "." if pre else "", path)
    return found


def _place(lang_dir: Path, docs: dict[Path, CommentedMap], key: str) -> tuple[Path, int]:
    """File dove mettere `key` e numero di pezzi di chiave dati dalla cartella.

    Prima un file la cui cartella e il cui primo livello coincidono con l'inizio della chiave (il piu' specifico);
    altrimenti un file nuovo `<cartella piu' profonda esistente>/<pezzo successivo>.yaml`, come `commands/stats.yaml`."""
    parts = key.split(".")
    best: tuple[Path, int] | None = None
    dirs: set[tuple[str, ...]] = {()}
    for path, doc in docs.items():
        pre = _prefix(lang_dir, path)
        dirs |= {pre[:i] for i in range(len(pre) + 1)}
        n = len(pre)
        if tuple(parts[:n]) == pre and len(parts) > n + 1 and parts[n] in doc and (best is None or n > best[1]):
            best = (path, n)
    if best:
        return best
    n = max(len(d) for d in dirs if tuple(parts[: len(d)]) == d and len(parts) > len(d) + 1)
    return lang_dir.joinpath(*parts[:n], f"{parts[n]}.yaml"), n


def add_key(lang_dir: Path, docs: dict[Path, CommentedMap], key: str, value: str) -> Path | None:
    """Aggiunge `key: value` nel file giusto (creandolo in `docs` se serve); None se la chiave confligge con una esistente."""
    path, n = _place(lang_dir, docs, key)
    node = docs.setdefault(path, CommentedMap())
    parts = key.split(".")[n:]
    for p in parts[:-1]:
        node = node.setdefault(p, CommentedMap())
        if not isinstance(node, dict):
            return None
    if parts[-1] in node:
        return None
    node[parts[-1]] = value
    return path


def remove_key(lang_dir: Path, docs: dict[Path, CommentedMap], key: str, path: Path) -> None:
    """Toglie `key` da `docs[path]` e le mappe rimaste vuote."""
    parts = key.split(".")[len(_prefix(lang_dir, path)) :]
    chain = [docs[path]]
    for p in parts[:-1]:
        chain.append(chain[-1][p])
    del chain[-1][parts[-1]]
    for i in range(len(parts) - 1, 0, -1):
        if not chain[i]:
            del chain[i - 1][parts[i - 1]]


def save(docs: dict[Path, CommentedMap], delete_empty: bool = True) -> None:
    """Scrive i file; quelli rimasti vuoti vengono cancellati."""
    for path, doc in docs.items():
        if not doc and delete_empty:
            path.unlink(missing_ok=True)
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(_dump(doc), encoding="utf-8")


def placeholders(text: str) -> set[str]:
    """Nomi dei segnaposto di `text` (le graffe raddoppiate sono letterali); le desinenze di genere (`sexend`,
    `target_sexend`...) non contano: una lingua puo' non averne bisogno."""
    names = _PLACEHOLDER.findall(text.replace("{{", "").replace("}}", ""))
    return {n for n in names if not n.endswith("sexend") and not is_color_tag(n)}


def diff_catalogs(catalogs: dict[str, dict[str, str]], default: str) -> list[tuple[str, str, str]]:
    """Le differenze di ogni lingua dalla predefinita: `(tipo, lingua, chiave)` con tipo `missing`, `extra` o `placeholder`."""
    base = catalogs.get(default, {})
    found: list[tuple[str, str, str]] = []
    for lang in sorted(catalogs):
        if lang == default:
            continue
        cat = catalogs[lang]
        found += [("missing", lang, key) for key in sorted(base.keys() - cat.keys())]
        found += [("extra", lang, key) for key in sorted(cat.keys() - base.keys())]
        found += [("placeholder", lang, key) for key in sorted(base.keys() & cat.keys()) if placeholders(base[key]) != placeholders(cat[key])]
    return found
