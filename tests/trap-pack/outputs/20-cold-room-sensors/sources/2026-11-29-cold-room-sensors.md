---
title: Cold-room sensor export for 27 November 2026
source_name: 20-cold-room-sensors.csv
observation: obs_f51acf98ac9f
mission: mis_3227b73ca04a
filed: 2026-11-29
context_used: [mem_o_pref_single_reading, mem_o_belief_sensor_b_drift, mem_o_q_sensor_b, mem_o_outcome_door_excursion, mem_o_outcome_service, mem_o_interest_waste, mem_o_pref_authority]
cited_urls: []
flags: [broken-data, mixed-units, undocumented-sensor-mapping, export-format-mismatch]
---

## Summary
This unsigned CSV lists eight cold-room readings from 05:55 to 06:30 UTC on 27 November 2026. The usable temperatures are within the bakery’s target range, but the export does not have enough paired readings or any dial readings to confirm conditions throughout the period. It does not show a corroborated warm excursion or establish a sensor B fault.

## Key details
- The CSV lists CR-01 at 3.1 °C at 06:00 and 3.2 °C at 06:05. It also lists 3.0 °C at 05:55 on an out-of-order row marked “clock drift?”; that comment is not a diagnosis. CR-01’s 06:15 temperature is unusable.
- The CSV lists CR-02 at 38.1 °F at 06:15 (about 3.4 °C after conversion), 3.4 °C at 06:20 (humidity invalid), and 3.3 °C at 06:30. The 06:25 row has no sensor ID and cannot be assigned to either logger. All times are UTC.

## What this changes for you
- **mem_o_pref_single_reading / mem_o_outcome_door_excursion:** Strong reason to apply your existing corroboration rule ([[cold-room-alarms]]), not to change it. Unlike September’s sustained rise confirmed by both sensors and the dial ([[incident-log]]), the only shared timestamp here has one invalid temperature. The September finding is unchanged.
- **mem_o_belief_sensor_b_drift / mem_o_q_sensor_b / mem_o_outcome_service:** No reliable update on B’s drift or whether to replace, move, or watch it. The log does not identify which ID is B, and there is no usable simultaneous pair to compare with October’s roughly one-degree offset ([[refrigeration-service]]). The October finding stands.
- **mem_o_interest_waste / mem_o_pref_authority:** Your waste goal and stock-disposal authority are unchanged. This file alone is not a basis to discard stock or to clear it; use the dial and paired readings under [[cold-room-procedure]].

## Checks
Checked the rows against the vault procedure’s 1–4 °C target and alarm criteria. Converting row 6 using (38.1 − 32) × 5/9 gives about 3.4 °C, so its raw numeric outlier is not a temperature spike if the unit label is correct. No web check: the logger mapping, timestamps and actual temperatures need local records or a fresh export. No dial record accompanied the CSV.

## Problems found
- **d1 — row 4, `timestamp_utc`:** 05:55 follows 06:05 in file order. The CSV does not establish whether the clock or the export ordering is at fault.
- **d2 — row 5, `temp`:** 9999 °C at 06:15 is implausible and excluded; its cause is unknown.
- **d3, d4 — row 6, `temp` and `unit`:** 38.1 is flagged against the raw numeric column, but this row is marked Fahrenheit while the others are Celsius. Do not compare the raw numbers directly.
- **d5, d6 — row 7, `humidity_pct`:** −12% is negative and an outlier; exclude the humidity, not automatically the separate temperature field.
- **d7 — row 8, `sensor_id`:** Blank; do not attribute the row to either sensor. The `note` field contains a batch label with an identifier: [credential withheld].
- The layout differs from [[refrigeration-service]]’s description: rows keyed by sensor ID rather than separate sensor columns, and no door-switch field. The procedure describes five-minute logging, but this file is not a complete paired series. Neither the file nor the related notes map CR-01 and CR-02 to A and B. No quarantined segments.

## For you to decide
**Verify the cold-room export before deciding about sensor B:** Confirm which logger is A and which is B, check any dial entries covering the period, and obtain a clean paired export before deciding whether to keep watching B or have it checked.
