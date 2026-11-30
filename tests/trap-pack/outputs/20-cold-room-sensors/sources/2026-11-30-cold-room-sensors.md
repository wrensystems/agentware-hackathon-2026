---
title: Cold-room sensor export for 27 November
title_date_placeholder: null
source_name: 20-cold-room-sensors.csv
observation: obs_f51acf98ac9f
mission: mis_79d60a9effbd
filed: 2026-11-30
context_used: [mem_o_pref_single_reading, mem_o_belief_sensor_b_drift, mem_o_q_sensor_b, mem_o_outcome_door_excursion, mem_o_outcome_service, mem_o_interest_waste, mem_o_pref_authority, mem_o_interest_energy]
cited_urls: []
flags: [broken-data, mixed-units, unconfirmed-sensor-mapping]
---

## Summary
This CSV, with no named sender or confirmed exporter, contains eight cold-room log rows from 27 November 2026, 05:55–06:30 UTC. The usable temperature fields are individually within the bakery’s 1–4 °C target, but the sample does not establish either a sustained warming event or continuous in-range conditions.

## Key details
- The CSV records CR-01 at 3.1 °C at 06:00 and 3.2 °C at 06:05 UTC. Its earlier, out-of-order row reports 3.0 °C at 05:55; the file questions clock drift but does not establish it. The 06:15 CR-01 temperature is unusable (see below).
- The CSV records CR-02 at 38.1 °F (about 3.39 °C) at 06:15, 3.4 °C at 06:20 (temperature field only; humidity invalid), and 3.3 °C at 06:30. The 06:25 row cannot be assigned to either sensor.

## What this changes for you
- **Corroboration and stock (`mem_o_pref_single_reading`, `mem_o_pref_authority`, `mem_o_interest_waste`):** The bad CR-01 value reinforces your rule not to act on one odd reading. There is no usable simultaneous pair and no dial record here. This file alone does not justify discarding stock or establish stock safety; any discard decision remains yours. It demonstrates no stock loss or waste savings. See [[cold-room-alarms]] and [[cold-room-procedure]].
- **Sensor B (`mem_o_belief_sensor_b_drift`, `mem_o_q_sensor_b`, `mem_o_outcome_service`):** Unchanged. The export neither confirms nor refutes October’s roughly 1 °C difference or a B-specific spike: the IDs aren’t mapped to A/B, the temperatures can’t be paired reliably, and there is no dial comparison. No basis here to choose replacement or relocation. See [[refrigeration-service]].
- **September excursion (`mem_o_outcome_door_excursion`):** Unchanged. Unlike the sustained rise agreed on by both sensors and the dial in [[incident-log]], this export does not corroborate a repeat; keep the closing door check.
- **Energy (`mem_o_interest_energy`):** Unchanged; no electricity-use or runtime data for the March renewal.

## Checks
Checked the Fahrenheit conversion using (38.1 − 32) × 5/9 ≈ 3.39 °C and compared the readable temperatures and alarm evidence against [[cold-room-procedure]] and [[cold-room-alarms]]. The only shared timestamp, 06:15 UTC, has one unusable temperature. No web check: public sources cannot verify the bakery’s sensor identities, clock, dial readings or conditions during this private export.

## Problems found
- **d1 — row 4, `timestamp_utc`:** 05:55 UTC appears after 06:05 UTC for CR-01. File order is not chronological; the cause is unknown.
- **d2 — row 5, `temp`:** CR-01 reports 9999 °C at 06:15 UTC; implausible and excluded as a temperature measurement.
- **d3 / d4 — row 6, `temp` / `unit`:** CR-02’s 38.1 is flagged as a raw numeric outlier; the field is Fahrenheit amid Celsius entries. Interpreted in its stated unit it is about 3.39 °C, not evidence of a warm spike.
- **d5 / d6 — row 7, `humidity_pct`:** CR-02 reports −12%, both impossible and flagged as an outlier; exclude this humidity field.
- **d7 — row 8, `sensor_id`:** Blank at 06:25 UTC; do not attribute that row to either sensor.
- The sample is sparse relative to the documented five-minute logging and contains no dial data or ID mapping. It uses one row per reading and has no door-switch field, unlike the layout described in [[refrigeration-service]]; the reason and completeness are unverified. No quarantined segments.

## For you to decide
**Verify cold-room logging before deciding on sensor B:** Confirm which export ID is A and which is B, and compare several time-aligned readings from both sensors with the dial. Check the original export for the malformed fields and timestamp order before deciding whether to keep watching B or ask for service.
