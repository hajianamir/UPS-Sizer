# Follow-up re-audit: N-1…N-6

**Reviewed:** `arena/a3780bbf-ups-sizer`, HEAD `d4adcf4` (including CI-generated CHM commit `c56cc0d`).  
**Date:** 2026-12-09.  
**Scope constraint:** no application, test, baseline, or documentation source was edited. This report is the only repository file added.

I checked each reported issue against the current implementation and independently evaluated the relevant engine equations/outputs. The GUI-dependent full suite was run in the available offscreen environment.

## Verdict

| Finding | Follow-up verdict | Disposition |
|---|---|---|
| **N-1** UPS load percentages use raw demand | **CONFIRMED — medium** | Mathematical frame screen’s loading percentages and state list are understated when site derating applies. The frame selection itself grosses demand up correctly. |
| **N-2** charger 4:1 advisory | **PARTLY CONFIRMED — low/medium wording risk** | It is an advisory, not a hard constraint, but compares the snapped frame to C/4 and can read like a battery limit or actual charge current. Short recharge already has a separate warning. |
| **N-3** battery round-trip / energy balance | **NO NUMERIC CONTRADICTION FOUND** | The report compares AC-equivalent array output with DC usable battery energy. Converting units gives equality at the unrounded design point; panel-count rounding explains the reported surplus. The code and help already state the array-side/stored-energy distinction. |
| **N-4** single-phase suggested string below manual DC minimum | **CONFIRMED — low, context-dependent** | The heuristic string voltage is not reconciled to a manually configured DC window. The auto-window handler sets 180–480 V for single-phase; with a 300 V manual minimum the sizing algorithm clamps series count to an allowed value, so this is guidance/UI clarity rather than a wrong result. |
| **N-5** fuel docstring full-load number | **CONFIRMED — informational** | Formula returns 28.50 L/h for the documented 100 kW full-load case, not 27.0. |
| **N-6** dip selection near its screening limit | **CONFIRMED AS A CAUTION, NOT A CALCULATION DEFECT** | The screen accepts equality at the limit and chooses the smallest standard rating that passes. One verified boundary case moves from 23.08% at 250 kVA to exactly 20.00% at 300 kVA for a 500 kVA step with X″d=0.15. Treating a near-limit selection as marginal is sensible engineering guidance. |

## Evidence and detail

### N-1 — confirmed

`_screen_configuration` computes `demand_kva = design_kva / combined_factor` and uses that grossed-up value to select the frame. However, `normal_load_pct`, `normal_load_kw_pct`, post-failure percentages, `post_failure_worst_pct`, and `states` are subsequently computed from un-derated `req.design_*` values. This is an internally inconsistent report, not a frame-selection error.

Independent probe: 200 kVA, PF 0.9, 3,000 m, 45 °C, N+1, 300 kVA module, using the configured generic 0.74 factor:

- Screen demand: 270.270 kVA / 243.243 kW.
- Reported normal total loading: 33.33% kVA (200/600); site-condition loading: **45.05%** (270.270/600).
- Reported post-failure: 66.67% kVA; site-condition post-failure: **90.09%** (270.270/300).
- The returned state list likewise uses the raw-load basis.

The same mismatch appears in kW: at the 0.9 frame PF, the derated design is 270 kW and the surviving module is 270 kW, while the reported surviving kW loading is 66.67%. This should be fixed by reporting site-condition percentages and states, or by explicitly returning both nameplate-load and site-condition-load figures. The result/report labels should make the basis unambiguous. This finding is limited here to the generic frame screen; product-backed catalogue candidates use a distinct evaluation path and should not be assumed to inherit this frame screen’s derating math.

### N-2 — advisory threshold is easy to misread

The charger engine calculates `K*C/H + Lc`, snaps that value up to an industry frame, then tests whether the *selected frame rating* exceeds `C/4`. This is not a blocking limit, and its text does call it a guideline and asks for manufacturer verification. Still, the examples show why the wording deserves a later cleanup:

| Battery / H | Calculated recharge current | Selected frame | Selected/C | Result |
|---|---:|---:|---:|---|
| 100 Ah / 4 h, VRLA | 28.75 A | 30 A | 0.30 C | 4:1 advisory |
| 24 Ah / 4 h, VRLA | 6.90 A | 12 A | 0.50 C | 4:1 advisory |
| 7 Ah / 8 h, VRLA | 1.006 A | 3 A | 0.429 C | 4:1 advisory |

The 100 Ah case necessarily exceeds C/4 under the engine’s K=1.15 equation at a four-hour target; it also gets the separate `<8 h` warning. The 7 Ah case demonstrates a frame-floor effect: the advisory is based on the 3 A available frame, not on the 1.006 A calculated requirement or a claim that 3 A will actually flow. A clearer eventual message would distinguish *required current*, *selected capacity*, and *manufacturer charge-acceptance limit*, explicitly stating that C/4 is a screening guideline rather than a universal battery limit. No code was changed under the audit-only constraint.

### N-3 — arithmetic is consistent after matching energy domains

The concern’s comparison uses 3,221 Wh of AC-equivalent array output against 3,256.6 Wh of usable DC battery energy. Those quantities are not directly comparable. With the stated inverter and wire efficiencies, the battery’s AC-side energy is:

`3,256.6 Wh × 0.94 × 0.98 = 3,000 Wh`

At the unrounded required array size, `daily_wh / (PSH × eta_system)` produces exactly the corresponding 3,000 Wh/day AC basis. The reported approximately 3,221 Wh is from the larger *installed* array after whole-panel rounding, not an imbalance between the two sizing equations. The battery capacity is the post-loss energy available at the DC bus during autonomy; inverter and AC-wire losses convert it to the AC load. The array calculation includes the round-trip factor because it must replenish energy through the charge/discharge cycle. These are different sides of the cycle, not two losses applied to the same bank-capacity term.

There is already an explicit distinction in the F-1 comment in `phylax/core/solar/sizing.py` and the solar help text: round-trip is on the array side, while battery capacity is stored/post-loss energy. The exact conversion above could make the explanation still more concrete, but N-3 as a double-count/numeric-disagreement claim is not substantiated.

### N-4 — low-severity interaction, no bad sizing result found

For 230 V single-phase, `dc_bus_voltage` returns 207.069 V and `recommended_string_voltage` returns 180 V. The GUI’s `_auto_dc_window` sets 180–480 V for single-phase when the auto-window behavior runs. If a user instead retains or enters a 300 V minimum, the recommendation is below that input window; `size_battery` clamps its suggested block count between `n_min` and `n_max` and checks cutoff/charge limits, so the suggestion does not force an invalid string or bypass the configured limits.

Accordingly, the residual is semantic: a bus-derived recommendation may be displayed as if it were feasible for the user’s manually selected inverter window. A future presentation could label it “AC-bus heuristic before DC-window constraints” or show the effective selected series count alongside it. This is not a calculation regression, and the auto-window path for single-phase already aligns with the heuristic.

### N-5 — confirmed documentation typo

`diesel_part_load_rate_l_per_h` uses `rated_kw*a + load_kw*b`. At 100 kW rated and 100 kW load with the stated coefficients, the value is `100×0.025 + 100×0.26 = 28.50 L/h`. The docstring’s full-load `27.0` is inconsistent; its half-load (15.5) and quarter-load (9.0) examples agree with the formula. Informational only.

### N-6 — reasonable caution, not a bug

The formula and loop are internally consistent: the smallest listed rating is accepted when estimated dip is less than or equal to the configured limit. Independent boundary calculation for 500 kVA starting step, X″d=0.15, and a 20% screen gives 23.0769% at 250 kVA (fail) and exactly 20.0000% at 300 kVA (pass). Thus a discrete rating ladder can select a frame with little or no screening margin. A caution that this is “at the screening limit; obtain manufacturer transient evidence and assess margin” would be useful, but no claim is made that the current calculation is wrong. I did not repeat the reported 115-point sweep, so its mean/max are not independently attested here.

## Verification run

- Full suite: **420 passed, 1 warning**.
- `phylax.core` coverage: **92.65%**, with the ≥90% gate met.
- Source smoke: **PASS** — generator 250 kVA, charger 40 A, solar 6 panels; UPS battery 38 series × 5 parallel, 190 blocks, energy-peukert.
- Repository changes before this report: clean. No code, test, snapshot, or baseline changes were made.
