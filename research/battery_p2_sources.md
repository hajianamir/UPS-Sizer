# Battery Priority-2 source verification

**Verification date:** 2026-12-09 (UTC). This note records primary manufacturer evidence reviewed during the battery-autonomy follow-up. It does not establish certification or guarantee installed runtime.

## CSB HR1234W — manufacturer discharge tables

Primary manufacturer datasheet, revision **RA260131**:

- URL: https://csb-battery.com/wp-content/uploads/2026/03/CSB-Datasheet-HR1234W-01312026.pdf
- Product: CSB HR1234W, 12 V VRLA-AGM.
- Constant-power table: per battery in watts at 25 °C, cutoff rows 1.67, 1.75 and 1.80 V/cell, durations 2, 4, 5, 6, 8, 10, 15, 20, 30, 45, 60 and 90 minutes.
- Constant-current table: per battery in amperes at 25 °C, same cutoffs and durations.
- The datasheet states max charge current 3.40 A, maximum discharge current 130 A, approximate internal resistance 19.0 mΩ, and discharge temperature range −15 to 50 °C. These values have distinct application conditions and should not be conflated with a continuous rating.

The current catalog previously carried only three 1.67 V/cell constant-power rows and no current rows. All 36 power and 36 current points from the manufacturer tables are now transcribed into `phylax/catalogs/csb.json`, with revision, source URL and an explicit per-battery/25 °C basis. `tests/test_catalogs.py::test_csb_hr1234w_discharge_tables_match_primary_datasheet_ra260131` pins all 72 numeric entries against the datasheet table. Existing monotonicity and power/current-envelope catalog tests also check the rows for internal consistency.

The datasheet's watts-per-cell 15-minute line is 34.3 W/cell; the constant-power table's 15-minute, 1.67 V/cell row is 206 W per 12 V battery (six cells), consistent with 6 × 34.3 = 205.8 W after datasheet rounding. The catalog's 9 Ah C20 value remains marked as distributor-published in the record note and is not promoted to manufacturer-confirmed by this verification.

## CSB HR1221W — manufacturer discharge tables

Primary manufacturer datasheet, revision **RA240531**:

- URL: https://csb-battery.com/wp-content/uploads/2024/07/CSB-Datasheet-HR1221W-%E2%80%93-053124.pdf
- Product: CSB HR1221W, 12 V VRLA-AGM.
- Constant-power table: per battery in watts at 25 °C; cutoff rows 1.67, 1.75 and 1.80 V/cell; durations 2, 4, 5, 6, 8, 10, 15, 20, 30, 45, 60 and 90 minutes.
- Constant-current table: per battery in amperes at 25 °C, same cutoffs and durations.
- The manufacturer datasheet was fetched and its complete tables transcribed. Its separate 21 W nominal-capacity line is not used as a discharge-table value; the constant-power table gives 150 W per battery at 15 minutes and 1.67 V/cell. The catalog's C20 5.1 Ah remains distributor-published and is explicitly caveated.

`phylax/catalogs/csb.json` now contains all 36 power and 36 current rows for HR1221W. `tests/test_catalogs.py::test_csb_hr1221w_discharge_tables_match_manufacturer_datasheet_ra240531` pins all 72 numeric values and provenance. This also corrects an earlier empty table state without reviving the erroneous 21 W/block entry.

## CSB HR1251W — manufacturer discharge tables

Primary manufacturer datasheet, revision **RA240531**:

- URL: https://csb-battery.com/wp-content/uploads/2024/07/CSB-Datasheet-HR1251W-%E2%80%93-053124.pdf
- Product: CSB HR1251W, 12 V VRLA-AGM.
- Constant-power table: per battery in watts at 25 °C; cutoff rows 1.67, 1.75 and 1.80 V/cell; durations 2, 4, 5, 6, 8, 10, 15, 20, 30, 45, 60 and 90 minutes.
- Constant-current table: per battery in amperes at 25 °C, same cutoffs and durations.
- The manufacturer datasheet was fetched and its complete tables transcribed. Its separate 51 W nominal line is not used as a discharge-table value; the constant-power table gives 320 W per battery at 15 minutes and 1.67 V/cell. The catalog's C20 12 Ah remains distributor-published and is explicitly caveated.

`phylax/catalogs/csb.json` now contains all 36 power and 36 current rows for HR1251W. `tests/test_catalogs.py::test_csb_hr1251w_discharge_tables_match_manufacturer_datasheet_ra240531` pins all 72 numeric values and provenance.

## CSB GP family — extended discharge tables

Primary manufacturer document: **CSB GP Extended Discharge Tables, RA240531** (https://csb-battery.com/wp-content/uploads/2024/10/GP.pdf). It gives constant-current and constant-power tables at 25 °C. The seven cataloged GP models (GP1272, GP12120, GP12170, GP12260, GP12340, GP12400 and GP121000) now carry per-battery rows at 1.67, 1.75 and 1.80 V/cell. The table runtimes are 2–90 minutes for GP1272 and 5 minutes through 20 hours for the other six records. Tests verify revision/source, table counts and all runtime points, as well as the 15-minute values at all three cutoffs. These are from the 2024 extended-table document; they are not silently represented as a newer datasheet revision.

Two limits remain explicit rather than being papered over:

- The GP1272 rows correspond specifically to the document's **GP1272 (12V25W)** record. CSB separately publishes a later **GP1272F2 (12V28W)** datasheet; those are not interchangeable, so the catalog notes this variant boundary.
- For several GP products, C20 capacity in the catalog and the 20-hour table endpoint are not identical. The existing C20 field was retained rather than silently replaced by an inferred value; model-specific rating basis must be checked before using energy fallback. This conflict is called out in each affected record's selection notes. The table rows support the discharge-table method only under their published model/temperature/cutoff conditions.

## EnerSys DataSafe HX — expanded performance tables

The catalog's EMEA manufacturer summary is **EMEA-EN-RS-DS-HX-0223** (official EnerSys URL on the existing model records). I reviewed the EnerSys performance publication **EMEA-EN-PD-DS-HX-HX-0223**, retrieved from a reseller-hosted mirror: https://www.tescom-ups.com/ftp_files/ftp_document/akuler/enersys/datasafe_performance_data_emea-en-pd-ds-hx-hx-0223.pdf. It contains 25 °C constant-power tables in W/cell and constant-current tables for EMEA DataSafe HX products at several cutoff voltages and runtimes. The specific complete data transcription currently added is limited to 12HX400 constant power at 1.67 V/cell for 5, 10, 15, 20, 30, 45 and 60 minutes (W/cell multiplied by six cells to obtain per-monobloc watts). The existing summary-sourced 15-minute values for other catalog models and 12HX1000F-FR remain unchanged. No performance-PDF current tables, other models, other cutoff tables, or cross-regional/variant equivalences are asserted as newly verified.

The official EnerSys range summary corroborates the product family and 15-minute/1.67 V/cell basis; the expanded performance PDF was hosted by a reseller, not directly on the manufacturer site. The summary's 12HX400 15-minute datum is rounded differently from the detailed performance table; the catalog now uses the table's 381.2 W/cell datum for that exact 15-minute point. Obtain the current OEM document and check exact terminal/flame-retardant variant before procurement. This is provenance transparency, not an independent factory test.

## Scope and limits

This source review independently verifies one model-specific discharge table against the manufacturer's primary datasheet. It does not verify every battery model in the catalog, a project-specific temperature factor, installed string wiring/voltage sag, recovery after inrush, the remaining-capacity/aging state, or a user-provided IEEE 485 Kt table. Those remain dependent on the actual chosen product and duty profile. The software uses exact cutoff rows, discloses interpolation, and does not extrapolate beyond the table runtime range.
