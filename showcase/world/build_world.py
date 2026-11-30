"""Write the showcase world of the FICTIONAL owner Odile Pemberthy as ordinary files the habitat can ingest.

    python build_world.py [--today YYYY-MM-DD] [--out DIR]

Deterministic for a given --today. Nothing here is a real person's data: the measurements come from a small
seeded formula (see PROVENANCE.md) and the words are hand-written fiction in content.py. Standard library only.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import random
import sys
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import content as C  # noqa: E402

DAILY_CSV = "showcase-daily-export.csv"
NUTRITION_CSV = "showcase-nutrition.csv"
JOURNAL_MD = "showcase-journal.md"
DREAMS_MD = "showcase-dreams.md"
REFLECTIONS_MD = "showcase-reflections.md"
BELIEFS_JSON = "showcase-beliefs-and-priorities.json"
FILES = (DAILY_CSV, NUTRITION_CSV, JOURNAL_MD, DREAMS_MD, REFLECTIONS_MD, BELIEFS_JSON)
RNG_SEED = 40417


def snap(offset: int, today: date) -> int:
    """Entries about the Thursday swim are moved to the nearest Thursday, whatever day the world is built on."""
    if offset not in C.SNAP_TO_THURSDAY:
        return offset
    for delta in (0, 1, -1, 2, -2, 3, -3):
        if (today + timedelta(days=offset + delta)).weekday() == 3:
            return offset + delta
    return offset


def _hhmm(hours: float) -> str:
    minutes = int(round(hours * 60)) % (24 * 60)
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def daily_csv(today: date) -> str:
    rng = random.Random(RNG_SEED)
    header = ["date", "sleep_hours", "bedtime", "wake_time", "resting_hr", "hrv_ms", "steps", "active_minutes",
              "workout", "caffeine_mg", "mood", "energy"]
    rows: list[list[str]] = [header]
    first_swim = snap(C.SNAP_TO_THURSDAY[0], today)
    drift_sleep = drift_hrv = 0.0      # slow wandering, so neighbouring days resemble each other a little
    for offset in range(C.EARLY_FIRST, C.EARLY_LAST + 1):
        d = today + timedelta(days=offset)
        wd = d.weekday()
        weekend = wd >= 5
        away = C.AWAY[0] <= offset <= C.AWAY[1]
        cold_day = offset - C.COLD[0] if C.COLD[0] <= offset <= C.COLD[1] else None
        # every draw happens every day so the series does not shift when an override applies
        drift_sleep = 0.55 * drift_sleep + rng.gauss(0, 0.28)
        drift_hrv = 0.6 * drift_hrv + rng.gauss(0, 2.6)
        sleep = 6.9 + drift_sleep + rng.gauss(0, 0.25) + (0.45 if weekend else 0.0)
        bed = 23.2 + rng.gauss(0, 0.35) + (0.5 if wd in (4, 5) else 0.0)
        hrv = 57 + drift_hrv + rng.gauss(0, 2.0)
        rhr = 56 + rng.gauss(0, 1.3) - drift_hrv * 0.12
        steps = rng.gauss(8200, 1500) - (1900 if wd == 6 else 0)
        active = rng.gauss(38, 9)
        caffeine = rng.choice([100, 120, 150, 150, 160, 180, 200, 240])
        mood = rng.choice([2, 3, 3, 3, 4, 4, 4, 5])
        energy = rng.choice([2, 3, 3, 4, 4, 4])
        skip_rating = rng.random() < 0.13
        odd_night = rng.random() < 0.07      # an unexplained bad night now and then
        workout = ""
        if odd_night and not away:
            sleep -= 1.3
        if away:
            sleep = 8.0 + 0.5 * (sleep - 6.9)   # she wrote that she slept about eight hours a night there
            bed -= 0.5
            steps += 5200 + rng.gauss(0, 1800)
            active += 40
            caffeine = min(caffeine, 150)
            mood = max(mood, 3)
            workout = "coast walk" if rng.random() < 0.6 else ""
            if offset == -67:
                workout = "sea swim, short and cold"
        if cold_day is not None:
            weight = (0.5, 1.0, 1.0, 0.8, 0.5, 0.25)[cold_day]
            rhr += 6.0 * weight
            hrv -= 9.0 * weight
            sleep += 0.6 * weight - (0.9 if cold_day == 1 else 0.0)   # one broken night in the middle
            steps = steps * (1 - 0.6 * weight)
            active *= 1 - 0.7 * weight
            mood = min(mood, 3)
            energy = min(energy, 2 if weight > 0.6 else 3)
        if wd == 3 and offset >= first_swim and not away and cold_day is None:
            lengths = (22, 28, 30, 32, 34, 36, 38)[min(6, (offset - first_swim) // 7)]
            workout, active = f"swim, {lengths} lengths", active + 40
        elif wd == 6 and not away and cold_day is None and rng.random() < 0.3:
            workout = "walk along the river"
            steps += 3500
        if offset in C.MISSING_DAYS:
            continue
        sleep = min(9.4, max(4.6, sleep))
        row = [d.isoformat(), f"{sleep:.1f}", _hhmm(bed), _hhmm(bed + sleep + 0.3),
               f"{rhr:.0f}", f"{min(78, max(38, hrv)):.0f}", str(int(max(900, steps))), str(int(max(4, active))),
               workout, str(caffeine), "" if skip_rating else str(mood), "" if skip_rating else str(energy)]
        rows.append(row)
    buf = io.StringIO()
    csv.writer(buf, lineterminator="\n").writerows(rows)
    return buf.getvalue()


def nutrition_csv(today: date) -> str:
    rows = [["date", "calories", "protein_g", "alcohol_units", "meals"]]
    for offset, kcal, protein, alcohol, meals in C.NUTRITION:
        d = today + timedelta(days=offset)
        rows.append([d.isoformat(), "" if kcal is None else str(kcal), "" if protein is None else str(protein),
                     "" if alcohol is None else f"{alcohol:g}", meals])
    buf = io.StringIO()
    csv.writer(buf, lineterminator="\n").writerows(rows)
    return buf.getvalue()


def entries_md(entries: list[tuple[int, str]], kind: str, today: date) -> str:
    parts: list[str] = []   # no preamble: any text before the first entry would be read as an undated entry
    for offset, text in sorted(entries, key=lambda e: snap(e[0], today)):
        d = today + timedelta(days=snap(offset, today))
        parts.append(f"---\ndate: {d.isoformat()}\ntype: {kind}\n---\n{text}\n")
    return "\n".join(parts)


def beliefs_json(today: date) -> str:
    records = []
    for spec in C.BELIEFS:
        rec = {"kind": "self_report", "domain": spec["domain"], "subject": spec["subject"],
               "statement": spec["statement"], "occurred_at": (today + timedelta(days=spec["offset"])).isoformat(),
               "source": "owner", "tags": [spec["domain"], "synthetic", "showcase"]}
        if "confidence" in spec:
            rec["confidence"] = spec["confidence"]
            rec["tags"].append("stated-confidence")
        records.append(rec)
    return json.dumps({"records": records}, indent=2, ensure_ascii=False) + "\n"


def build(today: date) -> dict[str, str]:
    return {
        DAILY_CSV: daily_csv(today),
        NUTRITION_CSV: nutrition_csv(today),
        JOURNAL_MD: entries_md(C.JOURNAL, "journal", today),
        DREAMS_MD: entries_md(C.DREAMS, "dream", today),
        REFLECTIONS_MD: entries_md(C.REFLECTIONS, "reflection", today),
        BELIEFS_JSON: beliefs_json(today),
    }


def write(today: date, out: Path) -> dict[str, str]:
    files = build(today)
    out.mkdir(parents=True, exist_ok=True)
    for name, text in files.items():
        (out / name).write_text(text, encoding="utf-8", newline="\n")
    (out / "BUILT_FOR.txt").write_text(today.isoformat() + "\n", encoding="utf-8")
    return files


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--today", default=date.today().isoformat())
    ap.add_argument("--out", default=str(HERE / "out"))
    args = ap.parse_args()
    files = write(date.fromisoformat(args.today), Path(args.out))
    for name, text in files.items():
        print(f"{name}: {len(text)} characters")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
