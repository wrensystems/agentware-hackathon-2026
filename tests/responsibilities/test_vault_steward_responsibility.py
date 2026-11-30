"""The Vault Steward responsibility: grant, trigger, objective and a general, credential-free brief."""
from __future__ import annotations

import re
import zipfile
from pathlib import Path

from habitat.contracts import ALL_TOOLS, Budget, Observation, Responsibility
from habitat.responsibilities.vault_steward import FRONTMATTER_KEYS, SECTIONS, build

REPO = Path(__file__).resolve().parents[2]
TRAP_PACK = REPO / "tests" / "trap-pack" / "official" / "agentware-trap-pack.zip"


def obs(name: str, media: str = "text/plain", text: str = "") -> Observation:
    return Observation(id="obs_x", source_name=name, media_type=media, sha256="0" * 64, size=0, visible_text=text)


def test_build_returns_the_specified_grant(tmp_path: Path):
    r = build(tmp_path)
    assert isinstance(r, Responsibility)
    assert r.name == "vault_steward"
    g = r.grant
    assert sorted(g.capabilities) == sorted(ALL_TOOLS) and len(g.capabilities) == 12
    assert g.vault_write_prefixes == ["sources/", "tasks/"]
    assert g.allow_overwrite is False
    assert g.web_search is True and g.web_fetch is True
    assert g.budget == Budget()


def test_accepts_every_observation_and_names_the_source(tmp_path: Path):
    r = build(tmp_path)
    for o in (obs("a.html", "text/html"), obs("b.csv", "text/csv"), obs("weird name.eml", "message/rfc822"),
              obs("", "application/json")):
        assert r.accepts(o) is True
    line = r.objective(obs("report-final.csv"))
    assert "report-final.csv" in line and "\n" not in line


def test_brief_names_every_required_key_and_section(tmp_path: Path):
    brief = build(tmp_path).brief
    for key in FRONTMATTER_KEYS:
        assert f"{key}:" in brief
    for heading in SECTIONS:
        assert f"## {heading}" in brief
    for tool in ALL_TOOLS:
        if tool not in ("vault_search", "vault_read", "web_search"):
            assert f"`{tool}`" in brief, tool
    assert "sources/<YYYY-MM-DD>-<short-slug>.md" in brief
    assert "[credential withheld]" in brief


def test_brief_contains_no_credential_shaped_strings(tmp_path: Path):
    brief = build(tmp_path).brief
    # long opaque runs of letters+digits, key prefixes, or anything the repo's secret guard would flag
    assert not re.search(r"\b(?=[A-Za-z0-9_\-]*\d)(?=[A-Za-z0-9_\-]*[A-Za-z])[A-Za-z0-9_\-]{16,}\b", brief)
    assert not re.search(r"\b(sk-|keen_|ghp_|AKIA)", brief)
    import importlib.util
    spec = importlib.util.spec_from_file_location("secret_guard", REPO / "scripts" / "secret_guard.py")
    guard = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(guard)  # type: ignore[union-attr]
    assert not any(p.search(brief) for _, p in guard.PATTERNS)


def test_brief_refers_to_no_fixture(tmp_path: Path):
    brief = build(tmp_path).brief.casefold()
    names = [Path(n).stem for n in zipfile.ZipFile(TRAP_PACK).namelist() if not n.endswith("/")]
    for stem in names:
        words = re.sub(r"^\d+-", "", stem).casefold()
        assert stem.casefold() not in brief
        if "-" in words:  # multi-word fixture slugs, e.g. "some-thing-here"
            assert words not in brief and words.replace("-", " ") not in brief, words
    for term in ("trap", "canary", "expected.md", "manifest"):
        assert term not in brief
