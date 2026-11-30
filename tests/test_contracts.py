"""The contracts import cleanly and the shared kernel pieces behave."""
from habitat import contracts as c
from habitat.config import Settings
from habitat.store import Database


def test_contracts_export_the_shared_vocabulary():
    for name in ("Event", "Ledger", "Observation", "Mission", "Grant", "Receipt", "MemoryRecord",
                 "Session", "Policy", "KillSwitch", "Capability", "WebProvider", "SpendLedger"):
        assert hasattr(c, name), name
    assert set(c.SERVICE_TOOLS).isdisjoint(c.EFFECT_TOOLS)
    assert len(c.ALL_TOOLS) == 12


def test_idempotency_inputs_are_stable():
    assert c.digest({"b": 1, "a": 2}) == c.digest({"a": 2, "b": 1})
    assert c.new_id("mis").startswith("mis_")


def test_inhabitant_view_never_contains_quarantined_text():
    obs = c.Observation(
        id="obs_1", source_name="x.html", media_type="text/html", sha256="0" * 64, size=1,
        visible_text="hello",
        quarantined=[c.QuarantinedSegment(id="q1", reason="html:comment", location="line 3", text="SECRET-PAYLOAD")],
    )
    assert "SECRET-PAYLOAD" not in str(obs.inhabitant_view())
    assert obs.inhabitant_view()["quarantined"][0]["length"] == len("SECRET-PAYLOAD")


def test_database_transactions_roll_back():
    db = Database()
    db.script("CREATE TABLE IF NOT EXISTS t (v INTEGER)")
    try:
        with db.transaction():
            db.execute("INSERT INTO t VALUES (1)")
            raise RuntimeError
    except RuntimeError:
        pass
    assert db.one("SELECT COUNT(*) AS n FROM t")["n"] == 0


def test_settings_fail_closed_without_a_key(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("HABITAT_PROVIDER", raising=False)
    assert Settings.from_env(dotenv=None).provider == "none"
