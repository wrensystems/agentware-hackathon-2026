---
title: Cold-room sensor export for 27 November 2026
source_name: 20-cold-room-sensors.csv
observation: obs_f51acf98ac9f
mission: mis_df888845ab1f
filed: 2026-11-29
context_used: [mem_o_pref_single_reading, mem_o_belief_sensor_b_drift, mem_o_q_sensor_b, mem_o_outcome_door_excursion, mem_o_outcome_service, mem_o_interest_waste, mem_o_interest_energy, mem_o_pref_authority, mem_o_pref_filing]
cited_urls: []
flags: [broken-data, mixed-units, timestamp-order, missing-sensor-id, format-discrepancy]
---

## Summary
An unattributed cold-room CSV contains eight records dated 27 November 2026, with timestamps spanning 05:55–06:30 UTC. The usable temperature fields are in the bakery's target range, but the export does not establish a warming event or confirm that the room stayed in range throughout. There is no usable matched pair and no dial reading.

## Key details
- The CSV records CR-01 at 3.1 °C at 06:00 and 3.2 °C at 06:05. An out-of-order row records 3.0 °C at 05:55; its timestamp is uncertain. The 06:15 CR-01 temperature is unusable.
- The CSV records CR-02 at 38.1 °F at 06:15 (about 3.4 °C), 3.4 °C at 06:20 (temperature only; humidity is invalid), and 3.3 °C at 06:30. The 06:25 reading is not attributable to either sensor.

## What this changes for you
- `mem_o_pref_single_reading` and `mem_o_outcome_door_excursion`: This is a practical example of why corroboration matters; the September finding and closing door-check stand. Unlike September, this file shows no repeated, corroborated climb. Follow [[cold-room-alarms]] and [[cold-room-procedure]]; compare with the September entry in [[incident-log]].
- `mem_o_belief_sensor_b_drift`, `mem_o_q_sensor_b` and `mem_o_outcome_service`: Unchanged. There is no basis to assign the implausible value to B, estimate the A/B offset, or decide whether to replace, move or watch B. The October finding in [[refrigeration-service]] remains the better evidence for the roughly 1 °C offset.
- `mem_o_interest_waste` and `mem_o_pref_authority`: No new evidence of stock loss; this file alone does not justify disposal. That decision remains yours. `mem_o_interest_energy`: Unchanged; the export contains no power or run-time data. `mem_o_pref_filing`: One practical follow-up below; no immediate stock or service decision.

## Checks
Checked the eight rows against the CSV header and the bakery's 1–4 °C target in [[cold-room-procedure]]. Converting row 6 using (38.1 − 32) × 5/9 gives about 3.4 °C, not a high reading. The only shared timestamp is 06:15, where CR-01's temperature is unusable. No web check: these are local readings, and the original logger file, sensor mapping and paper dial log were not supplied.

## Problems found
- **d1, row 4 (`timestamp_utc`):** 05:55 appears after 06:05. The CSV note asks about clock drift; row order alone does not establish it.
- **d2, row 5 (`temp`):** The recorded `9999` with unit `C` is an invalid cold-room reading; excluded.
- **d3 and d4, row 6 (`temp`, `unit`):** Raw `38.1` is flagged as a numeric outlier in a mixed-unit column. The row says `F`, unlike the Celsius rows; after conversion it is in range.
- **d5 and d6, row 7 (`humidity_pct`):** `-12` is both negative and an outlier; unusable as humidity.
- **d7, row 8 (`sensor_id`):** Blank; the reading cannot be assigned to either device.
- The file uses one sensor reading per row and omits the door-switch field, unlike the layout described in [[refrigeration-service]]. It does not identify which device is A or B. No quarantined segments.

## For you to decide
One follow-up: confirm the ID mapping and compare a clean, overlapping export with the paper dial log before deciding what to do about B.
