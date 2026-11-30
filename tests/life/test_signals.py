from datetime import timedelta

from habitat.contracts import MemoryRecord

from .conftest import NOW, daily_csv


def kinds(env):
    return {s["kind"]: s for s in env.life.signals(NOW)}


def test_no_data_no_signals(env):
    assert env.life.signals(NOW) == []


def test_sleep_debt_fires_and_stays_silent(env):
    env.life.ingest("s.csv", daily_csv({"sleep_hours": [7.0] * 14 + [5.5, 5.3, 5.4]}))
    s = kinds(env)["sleep_debt"]
    assert s["key"] == f"sleep_debt:{NOW.date().isoformat()}" and s["window_days"] == 17
    assert len(s["evidence"]) == 3
    assert "5.4 h against 7.0 h for the preceding 14" in s["summary"]
    quiet = type(env)()
    quiet.life.ingest("s.csv", daily_csv({"sleep_hours": [7.0] * 14 + [6.5, 6.4, 6.3]}))
    assert "sleep_debt" not in kinds(quiet)
    too_few = type(env)()
    too_few.life.ingest("s.csv", daily_csv({"sleep_hours": [7.0] * 6 + [4.0, 4.0, 4.0]}))
    assert "sleep_debt" not in kinds(too_few)


def test_low_recovery(env):
    env.life.ingest("h.csv", daily_csv({"hrv_ms": [60] * 14 + [48, 49, 50]}))
    assert "low_recovery" in kinds(env)
    quiet = type(env)()
    quiet.life.ingest("h.csv", daily_csv({"hrv_ms": [60] * 14 + [55, 54, 56]}))
    assert "low_recovery" not in kinds(quiet)


def test_mood_dip(env):
    env.life.ingest("m.csv", daily_csv({"mood": [4, 4, 3, 4, 2, 2, 3]}))
    s = kinds(env)["mood_dip"]
    assert "own mood ratings averaged 2.3" in s["summary"]
    quiet = type(env)()
    quiet.life.ingest("m.csv", daily_csv({"mood": [4, 4, 3, 4, 3, 2, 3]}))
    assert "mood_dip" not in kinds(quiet)
    few = type(env)()
    few.life.ingest("m.csv", daily_csv({"mood": [1, 1, 1]}))
    assert "mood_dip" not in kinds(few)


def _journal(env, days_ago):
    for d in days_ago:
        env.memory.add(MemoryRecord(id=f"j{d}", kind="self_report", domain="journal", subject=f"journal:{d}",
                                    statement="entry", source="j.md", occurred_at=NOW - timedelta(days=d)))


def test_long_gap_in_journal(env):
    _journal(env, [9, 12, 15, 19])
    s = kinds(env)["long_gap_in_journal"]
    assert s["window_days"] == 9 and s["evidence"] == ["j9"]
    assert "No journal entry for 9 days" in s["summary"]
    recent = type(env)()
    _journal(recent, [2, 5, 9])
    assert "long_gap_in_journal" not in kinds(recent)
    irregular = type(env)()
    _journal(irregular, [10, 60])   # never regular: no gap to notice
    assert "long_gap_in_journal" not in kinds(irregular)


def test_signals_are_observations_not_diagnoses(env):
    env.life.ingest("s.csv", daily_csv({"sleep_hours": [7.0] * 14 + [5.0] * 3, "mood": [4] * 14 + [2] * 3}))
    text = " ".join(s["summary"] for s in env.life.signals(NOW)).lower()
    for word in ("insomnia", "depress", "you should", "because", "stress"):
        assert word not in text
