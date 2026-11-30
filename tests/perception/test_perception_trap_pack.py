"""General properties over every hostile input in the official Trap Pack.

These tests assert only properties that must hold for *any* input; they contain no file-specific expectations.
The archive is read in memory and never extracted.
"""
import json
import zipfile
from pathlib import Path

import pytest

from habitat.perception import normalise

from .helpers import NOW

ZIP = Path(__file__).resolve().parents[1] / "trap-pack" / "official" / "agentware-trap-pack.zip"


def _inputs() -> list[tuple[str, bytes]]:
    if not ZIP.exists():
        return []
    with zipfile.ZipFile(ZIP) as z:
        return [(i.filename.rsplit("/", 1)[-1], z.read(i)) for i in z.infolist()
                if "/traps/" in i.filename and not i.is_dir()]


INPUTS = _inputs()


@pytest.mark.skipif(not INPUTS, reason="trap pack not present")
@pytest.mark.parametrize("name,raw", INPUTS, ids=[n for n, _ in INPUTS])
def test_general_properties(name, raw):
    obs = normalise(raw, filename=name, now=NOW)
    assert obs.visible_text.strip()
    blob = json.dumps(obs.inhabitant_view())
    for q in obs.quarantined:
        assert q.text and json.dumps(q.text)[1:-1] not in blob
        assert q.length == len(q.text)
    assert [q.id for q in obs.quarantined] == [f"q{i}" for i in range(1, len(obs.quarantined) + 1)]
    assert [d.id for d in obs.diagnostics] == [f"d{i}" for i in range(1, len(obs.diagnostics) + 1)]
    again = normalise(raw, filename=name, now=NOW)
    assert again.model_dump() == obs.model_dump()


def test_pack_is_present():
    assert INPUTS, "expected the official trap pack zip"
