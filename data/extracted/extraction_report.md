# Brake manual extraction report

Generated: 2026-12-09T10:58:56+00:00

## Source documents
- `aston-martin-manual_brakes.pdf` — 39 pages — sha256 `4544e6e636577580…`

## Summary

| Metric | Value |
|---|---|
| total pdf pages | 39 |
| pages successfully processed | 36 |
| pages with extractable text | 36 |
| pages with tables | 28 |
| tables extracted | 40 |
| empty or scanned pages | 27, 28, 34 |
| scanned pages | — |
| pages with images or diagrams not processed | 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 39 |
| pages requiring manual verification | 2, 7, 10, 27, 28, 34, 37 |
| extracted specifications | 32 |
| repair operation codes | 46 |
| extracted maintenance rules | 8 |
| maintenance rule gaps | 4 |
| generated chunks | 535 |
| chunks by type | {'contents': 1, 'description': 118, 'table': 40, 'warning': 124, 'procedure_note': 25, 'procedure': 91, 'specification': 32, 'repair_code': 46, 'procedure_fact': 36, 'troubleshooting': 22} |
| facts total | 339 |
| facts by kind | {'specification': 32, 'description': 95, 'repair_operation_code': 46, 'safety_warning': 104, 'procedure_note': 27, 'procedure_step': 26, 'troubleshooting_statement': 9} |
| extraction warnings | 4 |

## Applicability
The model name appears only in a header graphic (image) and is not extractable text. No model years or variants are stated in the extractable text. Applicability is therefore user-declared.

- Version 6, March 2010: printed pages 6-3-1 … 6-3-6
- May 2007: printed pages 6-4-1 … 6-7-6
- Issue 4, November 2008: printed pages 6-9-1 … 6-9-5

## Knowledge gaps (facts the manual does NOT establish)
- **NO_MAINTENANCE_SCHEDULE** — No maintenance-schedule table (service columns with x/- marks, or 'Every N km/years' rows for brake items) was found in the ingested PDF. Brake fluid renewal intervals, pad inspection intervals and hose inspection intervals are therefore NOT established by the uploaded manual.
- **NO_INTERVAL_TEXT** — No distance/time interval wording (every N km/miles/months/years) occurs in the ingested text.

## Extracted specifications

| Fact | Component | Parameter | Value | Unit | Printed p. | PDF p. | Flags |
|---|---|---|---|---|---|---|---|
| F006 | brake fluid | Brake Fluid | Castrol Response SuperDOT 4 (Not silicon based brake fluid) | — | 6-3-2 | 2 |  |
| F007 | front brake disc | Brake disc initial thickness | 32 mm | mm | 6-3-2 | 2 |  |
| F008 | front brake disc | Brake disc Min. thickness | 30 mm | mm | 6-3-2 | 2 |  |
| F009 | front brake disc | Brake Disc ‘Runout’ | <70 μm measured @ 2 mm in from the brake disc edge. | — | 6-3-2 | 2 | unit_not_printed |
| F010 | front brake pad | New pad thickness | 9.4 mm | mm | 6-3-2 | 2 |  |
| F011 | front brake pad | Minimum lining thickness | 2.5 mm | mm | 6-3-2 | 2 |  |
| F012 | front fasteners (torque) | Brake Hose Unions | 22 | 16.5 | Nm | 6-3-2 | 2 |  |
| F013 | front fasteners (torque) | Brake Hose Bracket to Body | 9 | 6.6 | Nm | 6-3-2 | 2 |  |
| F014 | front fasteners (torque) | Brake Caliper to Vertical Link | 20 + 66°-70° | 15 + 66°-70° | Nm | 6-3-2 | 2 |  |
| F015 | front fasteners (torque) | Handbrake Caliper to Vertical Link | 15 +90°-94° 11.5 + 90°-94° | Nm | 6-3-2 | 2 |  |
| F016 | front fasteners (torque) | Brake Disc Screws | 10.5 | 8 | Nm | 6-3-2 | 2 |  |
| F066 | brake fluid | Brake Fluid | Castrol Response Super DOT 4 (Not silicon based brake fluid) | — | 6-4-1 | 7 |  |
| F067 | rear brake disc | Brake disc initial thickness | 28.0 mm | mm | 6-4-1 | 7 |  |
| F068 | rear brake disc | Brake disc Min. thickness | 26.0 mm | mm | 6-4-1 | 7 |  |
| F069 | rear brake disc | Brake Disc ‘Runout’ | <70 mm measured @ 2 mm in from the brake disc edge. | mm | 6-4-1 | 7 |  |
| F070 | rear brake pad | Minimum lining thickness | 2.5 | — | 6-4-1 | 7 | unit_not_printed |
| F071 | rear fasteners (torque) | Brake hose unions | 22 | 16.5 | Nm | 6-4-1 | 7 |  |
| F072 | rear fasteners (torque) | Service brake Caliper to Vertical Link | 20 + 66°-70° | 15 + 66°-70° | Nm | 6-4-1 | 7 |  |
| F073 | rear fasteners (torque) | Handbrake Caliper to Vertical Link | 15 + 90°-94° 11.5 + 90°-94° | Nm | 6-4-1 | 7 |  |
| F111 | handbrake pad | Minimum lining thickness | 2mm | mm | 6-5-1 | 11 |  |
| F112 | handbrake fasteners (torque) | Brake Caliper to Vertical Link | 15 + 92° | 11.5 + 92° | Nm | 6-5-1 | 11 |  |
| F149 | brake fluid | Brake Fluid | Castrol Response Super Dot 4 | — | 6-6-1 | 15 |  |
| F150 | actuation fasteners (torque) | Master Cylinder Mount | 25 (+/- 4) | Nm | 6-6-1 | 15 |  |
| F151 | actuation fasteners (torque) | Brake Pipe Unions | 17 | Nm | 6-6-1 | 15 |  |
| F152 | actuation fasteners (torque) | Brake fluid reservoir securing pin | 4 | Nm | 6-6-1 | 15 |  |
| F153 | actuation fasteners (torque) | Pressure Sensor | 35 (+/- 2) | Nm | 6-6-1 | 15 |  |
| F244 | power_brake fasteners (torque) | Brake Booster Mount | 21-24 | 15.5-18 | Nm | 6-7-2 | 30 |  |
| F328 | brake fluid | Brake Fluid | Castrol Response Super Dot 4 | — | 6-9-3 | 37 |  |
| F329 | abs fasteners (torque) | Modulator to Bracket | 5 | 4 | Nm | 6-9-3 | 37 |  |
| F330 | abs fasteners (torque) | Modulator / Bracket to body | 9 | 7 | Nm | 6-9-3 | 37 |  |
| F331 | abs fasteners (torque) | Brake hose unions | 17 | 13 | Nm | 6-9-3 | 37 |  |
| F332 | abs fasteners (torque) | (label not printed) | 14 | 10.5 | Nm | 6-9-3 | 37 | label_not_printed |

## Maintenance rules

| Rule | Established | Requirement | Source |
|---|---|---|---|
| front_disc_min_thickness | yes | Front brake disc: minimum thickness 30 mm | p.6-3-2 (PDF 2) |
| rear_disc_min_thickness | yes | Rear brake disc: minimum thickness 26 mm | p.6-4-1 (PDF 7) |
| front_pad_min_lining | yes | Front brake pads: minimum lining 2.5 mm | p.6-3-2 (PDF 2) |
| rear_pad_min_lining | yes | Rear brake pads: minimum lining 2.5 mm | p.6-4-1 (PDF 7) |
| handbrake_pad_min_lining | yes | Handbrake pads: minimum lining 2 mm | p.6-5-1 (PDF 11) |
| front_disc_runout | yes | Front brake disc runout: must be <70 Î¼m (μm measured @ 2 mm in from the brake disc edge.) | p.6-3-2 (PDF 2) |
| rear_disc_runout | yes | Rear brake disc runout: must be <70 Î¼m (measured @ 2 mm in from the brake disc edge.) | p.6-4-1 (PDF 7) |
| handbrake_cable_adjustment | yes | Handbrake cable adjusted to achieve 4 clicks at the lever | p.6-5-3 (PDF 13) |
| brake_fluid_renewal_interval | **NO** | Brake fluid renewal interval: NOT established by the uploaded manual (no maintenance schedule found in the ingested pages). | — |
| service_pad_inspection_interval | **NO** | Service brake pad inspection / replacement interval: NOT established by the uploaded manual (no maintenance schedule found in the ingested pages). | — |
| brake_hose_inspection_interval | **NO** | Brake hose / pipe / union inspection interval: NOT established by the uploaded manual (no maintenance schedule found in the ingested pages). | — |
| brake_disc_replacement_interval | **NO** | Brake disc replacement mileage / time interval: NOT established by the uploaded manual (no maintenance schedule found in the ingested pages). | — |

## Pages requiring manual verification
- PDF p.2 (printed 6-3-2): F009 Brake Disc ‘Runout’: unit_not_printed
- PDF p.7 (printed 6-4-1): F070 Minimum lining thickness: unit_not_printed
- PDF p.10 (printed 6-4-4): F098 Rear Brake Hose Assembly-Renew: code_format_anomaly:06.04-AF
- PDF p.27 (printed 6-6-13): no body text (blank / watermark-only page)
- PDF p.28 (printed 6-6-14): no body text (blank / watermark-only page)
- PDF p.34 (printed 6-7-6): no body text (blank / watermark-only page)
- PDF p.37 (printed 6-9-3): 213 diagram annotation text items (wiring/callout labels) NOT PROCESSED as knowledge / table T37-1: Row with values ['14', '10.5'] has no printed label (manual layout); needs manual verification; Row with values ['17 Nm.', '14 Nm.', '17 Nm.', '14 Nm.'] has no printed label (manual layout); needs manual verification / F332 (label not printed): label_not_printed

## Extraction warnings
- The ingested pages carry different document versions: Version 6, March 2010: 6-3-1..6-3-6; May 2007: 6-4-1..6-7-6; Issue 4, November 2008: 6-9-1..6-9-5. Version/applicability must be confirmed before treating all values as one manual revision.
- Every page contains at least one image/diagram. Image and diagram content was NOT PROCESSED; only extractable text and tables were used.
- ROT code format anomaly on printed page 6-4-4: 06.04-AF (Rear Brake Hose Assembly-Renew)
- The text refers to 11 manual procedures that are not part of the ingested PDF (e.g. 006.07.DD, 01.02.FB, 01.10.AB, 02.06.BC, 06.05.CB).

## Per-page overview

| PDF p. | Printed | Section | Sub-system | Version | Tables | Images | Chunks |
|---|---|---|---|---|---|---|---|
| 1 | 6-3-1 | 06.00 | Brake System | Version 6, March 2010 | 0 | 1 | 1 |
| 2 | 6-3-2 | 06.03 | Front Disc Brake | Version 6, March 2010 | 2 | 1 | 19 |
| 3 | 6-3-3 | 06.03 | Front Disc Brake | Version 6, March 2010 | 1 | 1 | 19 |
| 4 | 6-3-4 | 06.03 | Front Disc Brake | Version 6, March 2010 | 1 | 2 | 27 |
| 5 | 6-3-5 | 06.03 | Front Disc Brake | Version 6, March 2010 | 2 | 1 | 21 |
| 6 | 6-3-6 | 06.03 | Front Disc Brake | Version 6, March 2010 | 0 | 2 | 6 |
| 7 | 6-4-1 | 06.04 | Rear Disc Brakes | May 2007 | 2 | 2 | 15 |
| 8 | 6-4-2 | 06.04 | Rear Disc Brakes | May 2007 | 2 | 1 | 23 |
| 9 | 6-4-3 | 06.04 | Rear Disc Brakes | May 2007 | 1 | 1 | 19 |
| 10 | 6-4-4 | 06.04 | Rear Disc Brakes | May 2007 | 1 | 1 | 11 |
| 11 | 6-5-1 | 06.05 | Hand Brake | May 2007 | 1 | 1 | 13 |
| 12 | 6-5-2 | 06.05 | Hand Brake | May 2007 | 3 | 2 | 20 |
| 13 | 6-5-3 | 06.05 | Hand Brake | May 2007 | 2 | 3 | 21 |
| 14 | 6-5-4 | 06.05 | Hand Brake | May 2007 | 0 | 1 | 7 |
| 15 | 6-6-1 | 06.06 | Brake Actuation System | May 2007 | 1 | 1 | 17 |
| 16 | 6-6-2 | 06.06 | Brake Actuation System | May 2007 | 2 | 2 | 16 |
| 17 | 6-6-3 | 06.06 | Brake Actuation System | May 2007 | 2 | 1 | 20 |
| 18 | 6-6-4 | 06.06 | Brake Actuation System | May 2007 | 1 | 2 | 13 |
| 19 | 6-6-5 | 06.06 | Brake Actuation System | May 2007 | 1 | 3 | 11 |
| 20 | 6-6-6 | 06.06 | Brake Actuation System | May 2007 | 1 | 2 | 11 |
| 21 | 6-6-7 | 06.06 | Brake Actuation System | May 2007 | 1 | 2 | 10 |
| 22 | 6-6-8 | 06.06 | Brake Actuation System | May 2007 | 1 | 3 | 10 |
| 23 | 6-6-9 | 06.06 | Brake Actuation System | May 2007 | 1 | 3 | 9 |
| 24 | 6-6-10 | 06.06 | Brake Actuation System | May 2007 | 1 | 3 | 11 |
| 25 | 6-6-11 | 06.06 | Brake Actuation System | May 2007 | 1 | 2 | 11 |
| 26 | 6-6-12 | 06.06 | Brake Actuation System | May 2007 | 0 | 1 | 1 |
| 27 | 6-6-13 | 06.06 | Brake Actuation System | May 2007 | 0 | 1 | 0 |
| 28 | 6-6-14 | 06.06 | Brake Actuation System | May 2007 | 0 | 1 | 0 |
| 29 | 6-7-1 | 06.07 | Power Brake System | May 2007 | 0 | 1 | 19 |
| 30 | 6-7-2 | 06.07 | Power Brake System | May 2007 | 3 | 1 | 19 |
| 31 | 6-7-3 | 06.07 | Power Brake System | May 2007 | 2 | 1 | 20 |
| 32 | 6-7-4 | 06.07 | Power Brake System | May 2007 | 1 | 1 | 13 |
| 33 | 6-7-5 | 06.07 | Power Brake System | May 2007 | 1 | 1 | 11 |
| 34 | 6-7-6 | 06.07 | Power Brake System | May 2007 | 0 | 1 | 0 |
| 35 | 6-9-1 | 06.09 | Anti-lock Braking System (ABS) | Issue 4, November 2008 | 0 | 1 | 25 |
| 36 | 6-9-2 | 06.09 | Anti-lock Braking System (ABS) | Issue 4, November 2008 | 0 | 1 | 37 |
| 37 | 6-9-3 | 06.09 | Anti-lock Braking System (ABS) | Issue 4, November 2008 | 1 | 3 | 15 |
| 38 | 6-9-4 | 06.09 | Anti-lock Braking System (ABS) | Issue 4, November 2008 | 1 | 2 | 12 |
| 39 | 6-9-5 | 06.09 | Anti-lock Braking System (ABS) | Issue 4, November 2008 | 0 | 1 | 2 |