"""Caratterizzazione di `trigger.mpcommands.parse`: stesso input, stesso esito di prima della scomposizione (golden in `tests/data`)."""

from __future__ import annotations

import gzip
import json
from pathlib import Path

from pachimud.trigger.mpcommands import parse


def test_parse_uguale_al_golden() -> None:
    """Per ogni verbo MP e molte combinazioni di argomenti, l'errore e i riferimenti non cambiano."""
    with gzip.open(Path(__file__).parent / "data" / "mp_parse_golden.json.gz", "rt") as fh:
        cases = json.load(fh)
    assert len(cases) > 10000
    diffs = []
    for name, args, err, refs in cases:
        got_err, got_refs = parse(name, list(args))
        if (got_err, [list(r) for r in got_refs]) != (err, refs):
            diffs.append((name, args))
    assert not diffs, diffs[:5]
