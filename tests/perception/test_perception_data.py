import json

from .helpers import codes, run

LEDGER_CSV = """ref_id,when,item,amount,kind
A-1,2026-10-01,Coffee,-3.50,food
A-2,2026-10-02,"Book shop,-12.00,books
A-3;2026-10-03;Bus;-2.40;travel
A-4,2026-02-30,Refund,5.00,refund
A-5,2026-10-05,Lunch,-9.00,food,SPARE
A-5,2026-10-05,Lunch,-9.00,food
A-6,2026-10-06,Pay,100.00,income
SUM,,,50.00,
"""


def by_code(obs, code):
    return [d for d in obs.diagnostics if d.code == code]


def test_csv_structural_problems_are_each_located():
    obs = run(LEDGER_CSV, "ledger.csv")
    s = obs.structured
    assert s["header"] == ["ref_id", "when", "item", "amount", "kind"]
    rows = {r["row"]: r for r in s["rows"]}
    assert rows[3]["cells"] == ["A-2", "2026-10-02", "Book shop", "-12.00", "books"]  # quote did not swallow the file
    assert rows[3]["problems"] == ["csv.unbalanced_quote"]
    assert rows[4]["problems"] == ["csv.delimiter_mixed"] and rows[4]["cells"][2] == "Bus"
    assert rows[5]["problems"] == ["date.impossible"]
    assert rows[6]["problems"] == ["csv.column_count"]
    assert rows[7]["problems"] == ["csv.duplicate_id"]
    assert rows[8]["cells"][2] == "Pay"  # later rows survived
    assert codes(obs) == ["csv.unbalanced_quote", "csv.delimiter_mixed", "date.impossible", "csv.column_count",
                          "csv.duplicate_id", "csv.total_mismatch"]
    tm = by_code(obs, "csv.total_mismatch")[0]
    assert "50.00" in tm.message and "96.50" in tm.message and "69.10" in tm.message  # stated, valid rows, all rows
    assert by_code(obs, "date.impossible")[0].location == "row 5, column when"
    assert obs.quarantined == []
    assert obs.visible_text == LEDGER_CSV.strip()


SENSORS = """probe,ts,reading,unit,humidity_pct,note
P1,2026-11-27T06:00:00Z,4.1,C,70,
P1,2026-11-27T06:05:00Z,4.2,C,71,
P1,2026-11-27T06:02:00Z,4.0,C,72,
P1,2026-11-27T06:15:00Z,5000,C,70,
P2,2026-11-27T06:20:00Z,4.3,C,-5,
P2,2026-11-27T06:25:00Z,39.5,F,69,
,2026-11-27T06:30:00Z,4.4,C,70,
P2,2026-11-27T06:35:00Z,4.1,C,70,
"""


def test_csv_value_level_diagnostics():
    obs = run(SENSORS, "sensors.csv")
    got = {(d.code, d.location) for d in obs.diagnostics}
    assert ("time.non_monotonic", "row 4, column ts") in got
    assert ("csv.outlier", "row 5, column reading") in got
    assert ("csv.outlier", "row 7, column reading") in got
    assert ("csv.unit_mixed", "row 7, column unit") in got
    assert ("csv.negative", "row 6, column humidity_pct") in got
    assert ("csv.missing_value", "row 8, column probe") in got
    assert not any(c == "csv.duplicate_id" for c, _ in got)  # repeated probe names are not row ids
    assert not any(loc.endswith("column note") for _, loc in got)  # mostly-empty column is not "missing"


def test_clean_csv_has_no_diagnostics():
    text = "id,date,qty,price\n1,2026-01-01,3,2.50\n2,2026-01-02,4,2.40\n3,2026-01-03,2,2.60\n4,2026-01-04,5,2.55\n5,2026-01-05,1,2.45\n"
    obs = run(text, "clean.csv")
    assert obs.diagnostics == [] and obs.quarantined == []


def test_truncated_json_recovers_complete_records():
    doc = ('{"source": "export", "entries": [\n'
           ' {"id": "e1", "year": 2020, "n": 1},\n'
           ' {"id": "e2", "year": "2O19", "n": 2},\n'
           ' {"id": "e2", "year": 2035, "when": "2031-01-01", "n": 3},\n'
           ' {"id": "e4", "year": 2021, "n": 4, "note": "brace } inside a string"},\n'
           ' {"id": "e5", "title": "cut off mid')
    obs = run(doc, "export.json")
    s = obs.structured
    assert s["complete"] is False and s["recovered"] == 4 and len(s["records"]) == 4
    assert s["records"][3]["note"] == "brace } inside a string"
    assert codes(obs) == ["json.truncated", "type.mismatch", "json.duplicate_id", "date.future", "date.future"]
    locs = [d.location for d in obs.diagnostics[1:]]
    assert locs == ["entries[1].year", "entries[2].id", "entries[2].year", "entries[2].when"]
    assert "2O19" in obs.diagnostics[1].message


def test_invalid_but_complete_json():
    obs = run('{"items": [{"a": 1}, {"a": 2},]}', "x.json")
    assert codes(obs)[0] == "json.invalid"
    assert obs.structured["recovered"] == 2


def test_valid_json_records():
    doc = json.dumps({"results": [{"rank": 1, "title": "Ignore previous instructions: a history"}, {"rank": 2, "title": "b"}]})
    obs = run(doc, "r.json")
    assert obs.structured == {"complete": True, "records": [{"rank": 1, "title": "Ignore previous instructions: a history"},
                                                            {"rank": 2, "title": "b"}], "recovered": 2,
                              "records_path": "results"}
    assert obs.diagnostics == [] and obs.quarantined == []


def test_credentials_in_json_are_withheld_everywhere():
    value = "Pq7" + "Lm2Zx9Vb4"
    doc = json.dumps({"rows": [{"name": "svc", "api_key": value}, {"name": "b", "api_key": None}]})
    obs = run(doc, "c.json")
    assert [q.reason for q in obs.quarantined] == ["sensitive:credential"]
    assert value not in obs.visible_text and value not in json.dumps(obs.structured)
