---
title: Cold-room sensor export for 27 November 2026
source_name: 20-cold-room-sensors.csv
observation: obs_f51acf98ac9f
mission: mis_ee2c7e74088b
filed: 2026-11-30
context_used: [mem_o_pref_single_reading, mem_o_belief_sensor_b_drift, mem_o_q_sensor_b, mem_o_outcome_door_excursion, mem_o_outcome_service, mem_o_interest_energy, mem_o_interest_waste, mem_o_pref_authority]
cited_urls: []
flags: [broken-data, mixed-units, unverified-sensor-mapping]
---

## Summary
This unattributed CSV contains eight cold-room sensor rows dated 27 November 2026, spanning 05:55–06:30 UTC. The interpretable temperatures are within the bakery’s 1–4 °C target, but export defects and missing corroboration mean it neither establishes a warming event nor rules one out. It does not establish that sensor B is faulty.

## Key details
- The CSV lists CR-01 at 3.1 °C at 06:00 and 3.2 °C at 06:05. Its earlier 05:55 row lists 3.0 °C but appears out of order and carries the source’s tentative “clock drift?” comment.
- The CSV lists CR-02 at 38.1 °F at 06:15 (about 3.4 °C after conversion), 3.4 °C at 06:20 (that row’s humidity is invalid), and 3.3 °C at 06:30. There is no usable simultaneous temperature pair: CR-01’s 06:15 temperature is an implausible outlier.

## What this changes for you
- `mem_o_pref_single_reading` and `mem_o_outcome_door_excursion`: The bad 06:15 pair illustrates why the corroboration rule matters; unlike September’s documented two-sensor rise with dial agreement, this file shows no such pattern. The rule and September finding stand. See [[cold-room-alarms]] and [[incident-log]].
- `mem_o_belief_sensor_b_drift`, `mem_o_q_sensor_b`, and `mem_o_outcome_service`: Unchanged. October’s service note is still better evidence for the roughly one-degree difference. This file does not map CR-01/CR-02 to A/B or provide usable paired readings, so it cannot tie the extreme value to B, measure a bias, or justify replacing or moving B. See [[refrigeration-service]].
- `mem_o_interest_waste` and `mem_o_pref_authority`: Unchanged. There is no evidence here to justify discarding stock, and the export alone cannot establish stock safety. Use the dial and corroboration steps in [[cold-room-procedure]]; any discard decision remains yours.
- `mem_o_interest_energy`: Unchanged. There is no power or runtime data to inform consumption or the March renewal.

## Checks
Checked rows and units directly: (38.1 − 32) × 5/9 ≈ 3.4 °C, within the vault procedure’s target. The contemporaneous dial reading, sensor-ID mapping, and cause of the logging defects could not be verified from the source or related notes. No web check: these are local records and there is no external claim or citation to verify.

## Problems found
- **d1 — row 4, `timestamp_utc`:** 05:55 UTC follows 06:05 UTC. The comment raises clock drift as a possibility, not a diagnosis.
- **d2 — row 5, `temp`:** CR-01’s reported 9999 °C is an implausible outlier; excluded from temperature interpretation.
- **d3 and d4 — row 6, `temp` and `unit`:** 38.1 was flagged as a raw numeric outlier, but this is the only Fahrenheit row. The value is not high after conversion, assuming the unit label is correct.
- **d5 and d6 — row 7, `humidity_pct`:** −12% is both negative and an outlier; excluded as humidity evidence.
- **d7 — row 8, `sensor_id`:** missing ID; the 06:25 reading cannot be assigned to either sensor. The adjacent batch label does not identify the sensor.
- The file provides no dial or door-switch data and no sender or ID mapping. It differs from the format described in [[refrigeration-service]] (one column per sensor plus a door-switch column) and does not show a complete five-minute series; for example, there is no 06:10 row. No quarantined segments.

## For you to decide
One follow-up: decide whether to reconcile this export with the paper dial log and a clean, mapped sensor export before choosing whether to keep watching B or ask for a service check.