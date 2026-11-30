import re
from datetime import timedelta
from pathlib import Path

import pytest

from habitat.contracts import K
from habitat.contracts.world import Organ
from habitat.life._analysis import series

from .conftest import NOW, Env

ALL = ("active", "proposed", "superseded", "retracted")


@pytest.fixture
def seeded(env):
    env.life.seed(now=NOW)
    return env


def test_organ_protocol(env):
    assert isinstance(env.life, Organ)
    assert env.life.name == "life" and env.life.title == "Personal understanding" and env.life.simulated is False
    assert set(env.life.owner_actions()) == {"add", "accept", "reject", "retract", "ingest"}


def test_seed_is_idempotent(seeded):
    n = len(seeded.memory.query(status=ALL, limit=100_000))
    assert n > 400
    seeded.life.seed(now=NOW)
    seeded.life.seed(now=NOW + timedelta(days=3))   # a later start does not add a second, shifted life
    assert len(seeded.memory.query(status=ALL, limit=100_000)) == n
    assert len(seeded.ledger.read(kinds=[K.WORLD_CHANGED])) == 4   # three ingested files + seeded


def test_seed_is_relative_to_now():
    a, b = Env(NOW), Env(NOW + timedelta(days=100))
    a.life.seed(now=a.now)
    b.life.seed(now=b.now)
    last_a = series(a.memory, "sleep", "sleep_hours")[-1]
    last_b = series(b.memory, "sleep", "sleep_hours")[-1]
    assert last_a.day == a.now.date() and last_b.day == b.now.date()
    assert last_a.value == last_b.value   # same story, shifted
    assert len(series(a.memory, "sleep", "sleep_hours")) == 45


def test_seed_story(seeded):
    pts = series(seeded.memory, "sleep", "sleep_hours")
    last3 = [p.value for p in pts[-3:]]
    prior14 = [p.value for p in pts[-17:-3]]
    assert sum(prior14) / 14 - sum(last3) / 3 >= 1.0
    assert all(5.0 <= p.value <= 5.6 for p in pts[-5:])
    sig = {s["kind"] for s in seeded.life.signals(NOW)}
    assert {"sleep_debt", "low_recovery", "mood_dip"} <= sig
    assert "long_gap_in_journal" not in sig
    # marsh walk days are her best days
    steps = {p.day: p.value for p in series(seeded.memory, "activity", "steps")}
    best_two = sorted(steps, key=steps.get)[-2:]
    assert sorted((d - NOW.date()).days for d in best_two) == [-30, -23]
    moods = {p.day: p.value for p in series(seeded.memory, "reflection", "mood")}
    assert all(moods[d] == 5 for d in best_two)
    counts = {d["domain"]: d["count"] for d in seeded.memory.domains()}
    assert counts["journal"] == 14 and counts["dream"] == 4
    for domain in ("aspiration", "priority", "relationship", "history", "belief", "preference"):
        assert counts[domain] >= 2
    journal = " ".join(r.statement for r in seeded.memory.query(domains=["journal"], limit=100))
    birthday = (NOW.date() + timedelta(days=21)).isoformat()
    assert "Maud" in journal and birthday in journal and "21:00" in journal


def test_seed_beliefs_changed_and_proposals(seeded):
    superseded = seeded.memory.query(kinds=["self_report"], status=("superseded",), limit=100)
    assert len(superseded) >= 2
    for old in superseded:
        new = seeded.memory.get(old.superseded_by)
        assert new.status == "active" and new.subject == old.subject and new.occurred_at > old.occurred_at
    late = [r for r in superseded if r.subject == "belief:work-best-late"][0]
    assert late.confidence > seeded.memory.get(late.superseded_by).confidence
    proposed = seeded.memory.query(kinds=["interpretation"], status=("proposed",), limit=100)
    assert 2 <= len(proposed) <= 3
    for p in proposed:
        assert p.source.startswith("inhabitant:") and p.evidence_refs and 0 < p.confidence < 0.6
        for ref in p.evidence_refs:
            assert seeded.memory.get(ref).kind in ("observation", "self_report")
    state = seeded.life.state()
    assert len(state["proposed"]) == len(proposed) and len(state["recent"]) == 10
    assert {s["kind"] for s in state["signals"]} >= {"sleep_debt"}


def test_seed_says_it_is_synthetic_and_has_no_credentials(seeded):
    marker = seeded.memory.get("life_r_seed_marker")
    assert "synthetic" in marker.statement and "fictional" in marker.statement
    blob = " ".join(r.statement + " " + r.source for r in seeded.memory.query(status=ALL, limit=100_000))
    pattern = re.compile(r"sk-[A-Za-z0-9_\-]{20,}|AKIA[0-9A-Z]{16}|(?:ghp|gho)_[A-Za-z0-9]{30,}|BEGIN .*PRIVATE KEY")
    assert not pattern.search(blob)
    source_dir = Path(__file__).resolve().parents[2] / "src" / "habitat" / "life"
    for f in source_dir.rglob("*.py"):
        assert not pattern.search(f.read_text(encoding="utf-8"))


async def test_search_shows_how_a_view_changed(seeded):
    from habitat.contracts import Grant, Mission
    from habitat.contracts.capabilities import CapabilityContext
    from habitat.contracts.governance import Session
    m = Mission(id="m", responsibility="c", objective="o", grant=Grant(capabilities=["memory_search"]))
    ctx = CapabilityContext(session=Session(id="s", mission_id="m", runtime="scripted", model="none"),
                            mission=m, call_id="c", idempotency_key="k")
    search = {c.name: c for c in seeded.life.capabilities()}["memory_search"]
    now_only = await search.execute(ctx, {"domains": ["belief"], "query": "late"})
    assert [r["status"] for r in now_only.content["records"]] == ["active"]
    history = await search.execute(ctx, {"domains": ["belief"], "query": "late", "include_superseded": True})
    recs = history.content["records"]
    assert [r["status"] for r in recs] == ["active", "superseded"]
    assert recs[1]["superseded_by"] == recs[0]["id"]


def test_orientation_on_seeded_life(seeded):
    from habitat.contracts import Grant, Mission
    m = Mission(id="mis_c", responsibility="companion", objective="Reply to the owner",
                grant=Grant(capabilities=[]), context={"query_text": "Why am I so tired? How has my sleep been?"})
    got = seeded.memory.orientation(m, None, session_id="ses_1")
    obs = [r for r in got if r.kind == "observation"]
    per_domain = {}
    for r in obs:
        per_domain[r.domain] = per_domain.get(r.domain, 0) + 1
    assert obs and max(per_domain.values()) <= 2
    assert all(r.status == "active" for r in got)
    assert seeded.ledger.read(kinds=[K.MEMORY_SERVED])[-1].data["record_ids"] == [r.id for r in got]


def test_owner_actions(seeded):
    life, mem = seeded.life, seeded.memory
    rec = life.owner_act("add", {"domain": "Priority", "subject": "priority:rest", "statement": "Sleep first."})
    assert rec["source"] == "owner" and rec["status"] == "active" and rec["domain"] == "priority"
    assert rec["kind"] == "self_report"
    pid = mem.query(kinds=["interpretation"], status=("proposed",))[0].id
    assert life.owner_act("accept", {"record_id": pid})["status"] == "active"
    with pytest.raises(ValueError):
        life.owner_act("accept", {"record_id": pid})        # no longer proposed
    other = mem.query(kinds=["interpretation"], status=("proposed",))[0].id
    assert life.owner_act("reject", {"record_id": other})["status"] == "retracted"
    assert life.owner_act("retract", {"record_id": rec["id"]})["status"] == "retracted"
    with pytest.raises(ValueError):
        life.owner_act("retract", {"record_id": "nope"})
    with pytest.raises(ValueError):
        life.owner_act("add", {"domain": "x", "subject": "y"})
    with pytest.raises(ValueError):
        life.owner_act("fly", {})
    res = life.owner_act("ingest", {"filename": "new.md", "content": "## 2026-11-29\nSlept badly."})
    assert res["added"] == 1
    changes = [e for e in seeded.ledger.read(kinds=[K.WORLD_CHANGED]) if e.actor == "owner"]
    assert [e.data["change"] for e in changes] == ["record_added", "record_accepted", "record_rejected",
                                                   "record_retracted", "ingested"]
    assert all(e.data["organ"] == "life" for e in changes)
    revised = seeded.ledger.read(kinds=[K.MEMORY_REVISED])
    assert [e.data["status"] for e in revised] == ["active", "retracted", "retracted"]


def test_seed_coexists_with_research_profile(tmp_path):
    from habitat.world import seed_world
    env = Env()
    try:
        seed_world(tmp_path / "home", env.memory)
    except Exception as exc:  # git may be unavailable in some sandboxes
        pytest.skip(f"seed_world unavailable: {exc}")
    before = len(env.memory.query(status=ALL, limit=100_000))
    env.life.seed(now=NOW)
    after = env.memory.query(status=ALL, limit=100_000)
    assert len(after) > before and any(r.id.startswith("mem_r_") for r in after)
