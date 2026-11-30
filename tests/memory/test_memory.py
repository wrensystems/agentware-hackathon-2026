from datetime import datetime, timedelta, timezone

import pytest

from habitat.contracts import (
    Grant,
    HabitatError,
    K,
    MemoryRecord,
    MemoryService,
    Mission,
    NotFound,
    Observation,
)
from habitat.ledger import open_ledger
from habitat.memory import create_memory, tokenise
from habitat.store import Database

T0 = datetime(2026, 1, 1, tzinfo=timezone.utc)


def rec(id, kind="self_report", subject="topic", statement="", tags=(), status="active", minutes=0):
    t = T0 + timedelta(minutes=minutes)
    return MemoryRecord(
        id=id, kind=kind, subject=subject, statement=statement, source="owner", tags=list(tags),
        status=status, valid_from=t, created_at=t,
    )


@pytest.fixture
def env():
    db = Database()
    ledger = open_ledger(db)
    return create_memory(db, ledger, now=lambda: T0 + timedelta(days=1)), ledger


def mission(objective="Summarise the retrieval benchmark article"):
    return Mission(id="mis_1", responsibility="steward", objective=objective, grant=Grant(capabilities=[]))


def obs(text="", name="article.html"):
    return Observation(id="obs_1", source_name=name, media_type="text/html", sha256="0" * 64, size=1,
                       visible_text=text)


def test_protocol_add_get(env):
    mem, _ = env
    assert isinstance(mem, MemoryService)
    r = mem.add(rec("r1", statement="hello", tags=["a", "b"]))
    assert mem.get("r1") == r
    with pytest.raises(NotFound):
        mem.get("nope")
    with pytest.raises(HabitatError):
        mem.add(rec("r1"))


def test_query_filters(env):
    mem, _ = env
    mem.add(rec("r1", kind="self_report", subject="interest:retrieval", statement="I like Retrieval papers"))
    mem.add(rec("r2", kind="source", subject="claim:bench", statement="BM25 wins", tags=["benchmark"], minutes=1))
    mem.add(rec("r3", kind="interpretation", subject="interest:other", statement="x", status="proposed", minutes=2))
    assert [r.id for r in mem.query()] == ["r1", "r2"]
    assert [r.id for r in mem.query(kinds=["source"])] == ["r2"]
    assert [r.id for r in mem.query(subject_prefix="interest:")] == ["r1"]
    assert [r.id for r in mem.query(subject_prefix="interest:", status=["active", "proposed"])] == ["r1", "r3"]
    assert [r.id for r in mem.query(text="RETRIEVAL")] == ["r1"]
    assert [r.id for r in mem.query(text="Benchmark")] == ["r2"]  # tag match
    assert [r.id for r in mem.query(text="bm25 wins")] == ["r2"]
    assert mem.query(text="bm25 retrieval") == []
    assert len(mem.query(limit=1)) == 1


def test_tokenise():
    assert tokenise("The Retrieval-benchmark, with BM25 and a cat") == {"retrieval", "benchmark", "bm25"}


def seed(mem):
    mem.add(rec("pref1", subject="pref:style", statement="Keep notes short", tags=["standing"], minutes=0))
    mem.add(rec("pref2", subject="pref:sources", statement="Always cite sources", tags=["standing"], minutes=1))
    mem.add(rec("pref3", subject="pref:tone", statement="Plain language", tags=["standing"], minutes=2))
    mem.add(rec("pref4", subject="pref:extra", statement="Use dates", tags=["standing"], minutes=3))
    mem.add(rec("int1", subject="interest:retrieval", statement="Owner researches retrieval benchmark methods",
                minutes=4))
    mem.add(rec("src1", kind="source", subject="claim:retrieval", statement="A retrieval article claim", minutes=5))
    mem.add(rec("obs1", kind="observation", subject="unrelated", statement="Gardening tomatoes", minutes=6))
    mem.add(rec("prop1", kind="interpretation", subject="retrieval benchmark", statement="retrieval benchmark",
                status="proposed", minutes=7))
    mem.add(rec("ret1", subject="retrieval benchmark", statement="retrieval benchmark article", status="retracted",
                minutes=8))


def test_orientation_ranking_and_exclusions(env):
    mem, ledger = env
    seed(mem)
    got = mem.orientation(mission(), obs("Retrieval benchmark results"), session_id="ses_1")
    ids = [r.id for r in got]
    assert ids[0] == "int1"  # highest overlap
    assert "src1" in ids
    assert "obs1" not in ids  # zero score, not standing
    assert "prop1" not in ids and "ret1" not in ids
    standing = [i for i in ids if i.startswith("pref")]
    assert standing == ["pref1", "pref2", "pref3"]  # at most three, oldest first on equal score
    assert all(r.status == "active" for r in got)


def test_orientation_standing_prefers_relevant(env):
    mem, _ = env
    seed(mem)
    got = mem.orientation(mission("Write dates into the note"), None, session_id="s")
    assert "pref4" in [r.id for r in got]  # 'dates' overlap lifts it into the standing three


def test_orientation_is_deterministic_and_event_matches(env):
    mem, ledger = env
    seed(mem)
    a = mem.orientation(mission(), obs("Retrieval benchmark"), session_id="ses_1")
    b = mem.orientation(mission(), obs("Retrieval benchmark"), session_id="ses_1")
    assert [r.id for r in a] == [r.id for r in b]
    served = ledger.read(kinds=[K.MEMORY_SERVED])
    assert len(served) == 2
    assert served[0].data == {"record_ids": [r.id for r in a]}
    assert served[0].mission_id == "mis_1" and served[0].session_id == "ses_1"


def test_orientation_respects_limit_and_visible_text_window(env):
    mem, ledger = env
    seed(mem)
    assert len(mem.orientation(mission(), None, session_id="s", limit=2)) == 2
    # keyword buried beyond the 4000-char window is ignored
    mem.add(rec("deep", kind="source", subject="zebrafish", statement="zebrafish", minutes=20))
    far = obs("x " * 2500 + "zebrafish", name="in.txt")
    assert "deep" not in [r.id for r in mem.orientation(mission("Nothing"), far, session_id="s")]
    near = obs("zebrafish", name="in.txt")
    assert "deep" in [r.id for r in mem.orientation(mission("Nothing"), near, session_id="s")]
    assert ledger.read(kinds=[K.MEMORY_SERVED])[-1].data["record_ids"][0] == "deep"


def test_orientation_empty_still_emits(env):
    mem, ledger = env
    assert mem.orientation(mission(), None, session_id="s") == []
    assert ledger.read(kinds=[K.MEMORY_SERVED])[0].data == {"record_ids": []}


def test_propose_never_active(env):
    mem, ledger = env
    r = mem.propose(mission_id="mis_1", session_id="ses_9", subject="belief:x", statement="Owner may prefer X",
                    evidence_refs=["obs_1"], confidence=0.4)
    assert r.kind == "interpretation" and r.status == "proposed" and r.source == "inhabitant:ses_9"
    assert mem.get(r.id).status == "proposed"
    assert mem.query() == []
    assert mem.orientation(mission("Owner prefer"), None, session_id="s") == []
    ev = ledger.read(kinds=[K.MEMORY_PROPOSED])[0]
    assert ev.data == {"record_id": r.id, "statement": "Owner may prefer X", "evidence_refs": ["obs_1"]}
    assert ev.mission_id == "mis_1" and ev.session_id == "ses_9"


def test_revise_preserves_history(env):
    mem, _ = env
    mem.add(rec("old", statement="likes tea"))
    mem.add(rec("new", statement="likes coffee", minutes=1))
    r = mem.revise("old", status="superseded", superseded_by="new")
    assert r.status == "superseded" and r.superseded_by == "new" and r.valid_to is not None
    assert [x.id for x in mem.query()] == ["new"]
    assert mem.get("old").statement == "likes tea"
    assert mem.revise("new", status="retracted").valid_to is not None
    with pytest.raises(NotFound):
        mem.revise("old", status="superseded", superseded_by="missing")
