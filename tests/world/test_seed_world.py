"""The synthetic sandbox: both profiles seed a git vault and typed owner context, idempotently."""
from __future__ import annotations

import re
import subprocess
from pathlib import Path
from typing import Sequence

import pytest

from habitat.contracts import MemoryRecord, MemoryService
from habitat.world import PROFILES, WorldSeedError, load_profile_records, seed_world


class FakeMemory:
    """In-test stand-in for the MemoryService Protocol (only add/query are used by the seeder)."""

    def __init__(self) -> None:
        self.records: dict[str, MemoryRecord] = {}
        self.adds = 0

    def add(self, record: MemoryRecord) -> MemoryRecord:
        self.adds += 1
        self.records[record.id] = record
        return record

    def get(self, record_id: str) -> MemoryRecord:
        return self.records[record_id]

    def query(self, *, kinds: Sequence[str] | None = None, subject_prefix: str | None = None,
              text: str | None = None, status: Sequence[str] = ("active",), limit: int = 50) -> list[MemoryRecord]:
        out = [r for r in self.records.values()
               if (kinds is None or r.kind in kinds)
               and (subject_prefix is None or r.subject.startswith(subject_prefix))
               and r.status in status]
        return out[:limit]

    def orientation(self, *a, **k):  # pragma: no cover - not used
        return []

    def propose(self, **k):  # pragma: no cover - not used
        raise NotImplementedError

    def revise(self, *a, **k):  # pragma: no cover - not used
        raise NotImplementedError


def git(vault: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(vault), *args], capture_output=True, text=True, check=True).stdout


def commit_count(vault: Path) -> int:
    return int(git(vault, "rev-list", "--count", "HEAD").strip())


@pytest.fixture(autouse=True)
def empty_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Run git with no user configuration at all."""
    fake_home = tmp_path / "empty-home"
    fake_home.mkdir()
    for var in ("HOME", "USERPROFILE", "XDG_CONFIG_HOME"):
        monkeypatch.setenv(var, str(fake_home))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    for var in ("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL", "EMAIL"):
        monkeypatch.delenv(var, raising=False)


def test_fake_memory_satisfies_protocol():
    assert isinstance(FakeMemory(), MemoryService)


@pytest.mark.parametrize("profile", PROFILES)
def test_profile_seeds_a_git_vault_and_typed_records(tmp_path: Path, profile: str):
    home, mem = tmp_path / "home", FakeMemory()
    seed_world(home, mem, profile=profile)
    vault = home / "vault"

    assert (home / "inbox").is_dir() and not any((home / "inbox").iterdir())
    assert (vault / "sources" / ".gitkeep").is_file() and (vault / "tasks" / ".gitkeep").is_file()
    assert commit_count(vault) == 1
    assert git(vault, "status", "--porcelain").strip() == ""
    tracked = git(vault, "ls-files").split()
    assert "sources/.gitkeep" in tracked and "tasks/.gitkeep" in tracked

    readme = (vault / "README.md").read_text(encoding="utf-8").lower()
    assert "synthetic sandbox" in readme and "fictional" in readme

    notes = [p for p in vault.glob("*.md") if p.name != "README.md"]
    assert 12 <= len(notes) <= 16
    names = {p.stem for p in notes}
    for p in notes:
        text = p.read_text(encoding="utf-8")
        assert text.startswith("---\n") and "\ntitle:" in text, p.name
        body = text.split("---", 2)[2]
        words = len(body.split())
        assert 80 <= words <= 250, (p.name, words)
        for link in re.findall(r"\[\[([^\]|#]+)", text):
            assert link.strip() in names, (p.name, link)
    assert all(re.search(r"\[\[", p.read_text(encoding="utf-8")) for p in notes)

    records = list(mem.records.values())
    assert 12 <= len(records) <= 16
    assert len({r.id for r in records}) == len(records)
    standing = [r for r in records if r.kind == "self_report" and "standing" in r.tags]
    assert len(standing) >= 3
    assert all(r.subject.startswith("preference:") for r in standing)
    kinds = {r.kind for r in records}
    assert {"self_report", "outcome"} <= kinds
    assert any(r.subject.startswith("interest:") for r in records)
    assert any(r.subject.startswith("question:") for r in records)
    beliefs = [r for r in records if r.subject.startswith("belief:")]
    assert beliefs and all(r.confidence is not None and r.kind in ("self_report", "interpretation") for r in beliefs)
    assert all(r.confidence is None for r in records if r.kind == "self_report" and not r.subject.startswith("belief:"))


@pytest.mark.parametrize("profile", PROFILES)
def test_seeding_is_idempotent(tmp_path: Path, profile: str):
    home, mem = tmp_path / "home", FakeMemory()
    seed_world(home, mem, profile=profile)
    n_records, adds = len(mem.records), mem.adds
    head = git(home / "vault", "rev-parse", "HEAD")
    seed_world(home, mem, profile=profile)
    assert len(mem.records) == n_records and mem.adds == adds
    assert git(home / "vault", "rev-parse", "HEAD") == head and commit_count(home / "vault") == 1


def test_reseeding_leaves_owner_work_alone(tmp_path: Path):
    home, mem = tmp_path / "home", FakeMemory()
    seed_world(home, mem)
    note = home / "vault" / "sources" / "2026-11-29-x.md"
    note.write_text("owner work\n", encoding="utf-8")
    (home / "vault" / "home.md").write_text("edited\n", encoding="utf-8")
    seed_world(home, mem)
    assert note.read_text(encoding="utf-8") == "owner work\n"
    assert (home / "vault" / "home.md").read_text(encoding="utf-8") == "edited\n"


def test_refuses_a_foreign_non_empty_vault(tmp_path: Path):
    vault = tmp_path / "home" / "vault"
    vault.mkdir(parents=True)
    (vault / "mine.md").write_text("someone's real notes\n", encoding="utf-8")
    with pytest.raises(WorldSeedError):
        seed_world(tmp_path / "home", FakeMemory())
    assert [p.name for p in vault.iterdir()] == ["mine.md"]


def test_refuses_a_different_profile(tmp_path: Path):
    seed_world(tmp_path / "home", FakeMemory(), profile="researcher")
    with pytest.raises(WorldSeedError):
        seed_world(tmp_path / "home", FakeMemory(), profile="operator")


def test_unknown_profile_is_rejected_before_touching_disk(tmp_path: Path):
    with pytest.raises(WorldSeedError):
        seed_world(tmp_path / "home", FakeMemory(), profile="nobody")
    assert not (tmp_path / "home").exists()


@pytest.mark.parametrize("profile", PROFILES)
def test_profile_content_is_fictional_and_credential_free(profile: str, tmp_path: Path):
    seed_world(tmp_path / "home", FakeMemory(), profile=profile)
    blob = "\n".join(p.read_text(encoding="utf-8") for p in (tmp_path / "home" / "vault").rglob("*.md"))
    blob += "\n".join(r.statement for r in load_profile_records(profile))
    for domain in re.findall(r"[\w.-]+@([\w-]+\.[\w.-]*\w)|https?://([\w.-]+)", blob):
        host = next(d for d in domain if d)
        assert host.endswith((".example", ".invalid")), host
    assert not re.search(r"\b(?=[A-Za-z0-9]*\d)(?=[A-Za-z0-9]*[A-Za-z])[A-Za-z0-9]{20,}\b", blob)


def test_research_profile_records_have_domains_from_their_subject_prefix():
    expected = {"preference": "preference", "belief": "belief", "interest": "work", "question": "work",
                "project": "work"}
    for profile in PROFILES:
        for r in load_profile_records(profile):
            want = expected.get((r.subject or "").split(":")[0], "general")
            assert r.domain == want, (profile, r.id, r.subject, r.domain)
