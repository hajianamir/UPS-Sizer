# Five New Electrical Screening Modules — Verification Report

**Date:** 2026-12-20  
**Branch:** `arena/737dbe13-ups-sizer`  
**Base commit:** `afad608a21b8b5b7e96eb3a7298331c2e1891561`  
**Disclaimer:** *Preliminary engineering screen – not for installation, procurement, protection settings, or certification.*

---

## 1. Modules Added (Suite expanded 10 → 15)

| # | Module | Engine | Catalog | GUI Page | Help Topic | Research Dossier | Shell Group |
|---|---|---|---|---|---|---|---|
| 11 | Conduit / Flexible Conduit Sizing | `phylax/core/conduit/sizing.py` | `phylax/catalogs/conduits.json` | `phylax/gui/pages/conduit_page.py` | `extension/conduit-parameters.html` | `research/conduit_sizing.md` | `ups` |
| 12 | Cable Tray / Ladder Sizing | `phylax/core/cable_tray/sizing.py` | `phylax/catalogs/cable_trays.json` | `phylax/gui/pages/cable_tray_page.py` | `extension/cable-tray-parameters.html` | `research/cable_tray_sizing.md` | `ups` |
| 13 | Ground Grid Sizing | `phylax/core/ground_grid/sizing.py` | `phylax/catalogs/ground_grid.json` | `phylax/gui/pages/ground_grid_page.py` | `extension/ground-grid-parameters.html` | `research/ground_grid_sizing.md` | `generator` |
| 14 | Protective Device Coordination | `phylax/core/protection_coordination/sizing.py` | `phylax/catalogs/protection_devices.json` | `phylax/gui/pages/protection_coordination_page.py` | `extension/protection-coordination-parameters.html` | `research/protection_coordination.md` | `charger` |
| 15 | Busbar Sizing | `phylax/core/busbar/sizing.py` | `phylax/catalogs/busbars.json` | `phylax/gui/pages/busbar_page.py` | `extension/busbar-parameters.html` | `research/busbar_sizing.md` | `ups` |

Every module also provides:
- Validation gate module (`phylax/validation/*_rules.py`) blocking exports on missing/blocking findings
- PDF & Excel report exporter (`phylax/report/*_report.py`) via extended `phylax/report/electrical_screening.py` with **Summary**, **Inputs**, **Calculations**, **BOM / Schedule**, **Assumptions**, **References**, and **Warnings**
- Conceptual SVG diagram renderer (`phylax/diagrams/new_modules.py`)
- Backward-compatible `.phylax` v1 workspace schema entry (`phylax/core/workspace.py`)
- Required screening disclaimer in every engine result, GUI view, help page, and exported report

---

## 2. Role-Separated Workflow Summary

1. **Research Phase:** Five standalone dossiers completed and cross-checked against ≥ 2 independent sources each under `research/`. Discrepancies resolved conservatively and recorded explicitly (e.g., IEC 60865-1 `√3/2` vs `√3` narrative error; Sverak multiplier & `Lx`/`Ly` swap in ZY Power narrative).
2. **Implementation Phase:** Catalogs, Pydantic engines (`extra="forbid"`, `allow_inf_nan=False`), validators, extended PDF/Excel builders, SVG diagrams, matplotlib-enabled GUI pages, workspace schema, shell navigation, `HELP_TOPICS`, `quick-help.html`, `Phylax_Help.{hhp,hhc,hhk}`, and `tests/ups_frozen_baseline.json` approved remediation entries.
3. **Verification Phase:** Dedicated unit, known-answer, boundary, failure/warning, validation, PDF/Excel, SVG, and workspace round-trip test files added (`tests/test_{conduit_sizing,cable_tray_sizing,ground_grid_sizing,protection_coordination,busbar_sizing}.py`), plus `tests/test_five_new_modules_gui.py` and updated `tests/test_five_module_gui.py` (10 → 15).
4. **Remediation Phase:** Two test failures diagnosed during the first verification run:
   - `test_known_answer_sverak_resistance`: source narrative (ZY Power) had swapped `Lx`/`Ly` and printed `~350 m`; engine calculation (`7×25 + 6×30 = 355 m`, `L_T = 373 m`, `R_g = 3.63 Ω`) is mathematically exact. Updated `research/ground_grid_sizing.md` and the test assertion.
   - `test_ieee_242_table_15_3_values_and_curve_families`: `GENERIC_LVCB` at `TMS=0.1, M=20` computed `0.02005 s < 0.025 s`, correctly governed by the inverse curve rather than the instantaneous floor. Updated test to cover both branches (`TMS=0.5` clamped to `0.025 s`, `TMS=0.1` governed by `0.02005 s`).

---

## 3. Test & Coverage Results

Command executed (Linux sandbox without `libGL.so.1` / `libEGL.so.1` / `libxkbcommon.so.0` / `libdbus-1.so.3`):
```bash
.venv/bin/python -m compileall -q phylax tests
.venv/bin/python -m pytest -p no:pytest-qt -q --no-header \
  --ignore=<20 Qt-importing test files> --cov=phylax.core --cov-report=term-missing
```

| Metric | Result | Gate |
|---|---|---|
| Bytecode compilation (`phylax`, `tests`) | PASS | PASS |
| Non-GUI pytest suite | **428 passed, 0 failed** (6.36 s) | 0 failures |
| Total `phylax.core` branch coverage | **92.83%** (4,153 stmts, 214 miss, 1,442 branch, 161 partial) | ≥ 90.0% |
| `phylax/core/busbar/sizing.py` | **100%** | ≥ 90.0% |
| `phylax/core/ground_grid/sizing.py` | **100%** | ≥ 90.0% |
| `phylax/core/conduit/sizing.py` | **99%** | ≥ 90.0% |
| `phylax/core/cable_tray/sizing.py` | **95%** | ≥ 90.0% |
| `phylax/core/protection_coordination/sizing.py` | **93%** | ≥ 90.0% |
| `tests/test_help.py` | **5 passed** | PASS |
| `tests/test_five_module_extension.py` | **24 passed** | PASS |
| `tests/ups_frozen_baseline.json` audit | **62 files, 29 approved remediations, 0 drift** | 0 drift |

### Known-Answer Verification Highlights
- **Conduit:** `A_total = 108.9 mm²`, `F_fill = 0.40` → `ID_min = 18.62 mm` → 25 mm flex (`ID = 23.2 mm`); 3× `8.5 mm` in 1″ EMT → `J = 3.13` jamming warning.
- **Cable Tray:** 12× `38 mm`, `2.5 kg/m`, multi-layer `F_r = 0.40` → `A_req = 34,023.4 mm²` → passes fill & IEC 61537 `L/100` deflection.
- **Ground Grid:** `ρ_s = 100 Ω·m`, `C_s = 1.0`, `t_s = 0.5 s`, 50 kg → `E_touch50 = 188.65 V`; annealed Cu `20 kA / 0.5 s` → `50.2 mm²` (`99 kcmil`); Sverak `30×25 m, D=5 m, h=0.6 m, 6×3 m rods` → `L_C = 355 m`, `L_T = 373 m`, `R_g = 3.63 Ω`.
- **Protection Coordination:** R2 (`400 A`, `IEC_EI`, `TMS=0.2`) vs R1 (`600 A`, `IEC_SI`, `TMS=0.15`) → PASS at `6000 A` (`Δt = 0.374 s`), **CROSSING/FAIL** at `1200 A` (`Δt = -0.496 s`); min upstream `TMS ≈ 0.229`; raising to `0.24` resolves crossing across full fault range.
- **Busbar:** DIN 43671 ratings exact (`40×5` = 482 A, `60×10` = 985 A, `80×10` = 1240 A, `100×10` = 1490 A, `120×10` = 1740 A); `50 kA / 1 s / k=143` → `349.7 mm²`; `F'_3p = (√3/2) · 0.2 · i_p² / a` verified exact.

---

## 4. Gate-Closure Follow-Up (2026-12-21)

See `research/verification_gates_closure.md` for full G1–G6 evidence and run IDs:
- **G1 (GUI/Qt CI):** Executed in run [`50741390669`](https://github.com/hajianamir/UPS-Sizer/actions/runs/50741390669) (Job `156577197282`, Check Run `156578168456`): **588 passed, 5 failed, 94.32% branch coverage**. All 5 failures are identical to pre-existing `main` PR #6 run `50589987306`; zero regressions from the 5 new modules.
- **G2 (15-module shell GUI):** **CLOSED** — `test_five_module_gui.py`, `test_five_new_modules_gui.py`, `test_shell.py`, `test_help_viewer.py` (Help menu + `--gui-launch-test` for all 15 modules), and `test_navigator.py` (keyboard navigation) all **PASS** in run `50741390669`.
- **G3 (CHM rebuild):** **CLOSED** — run [`50740899683`](https://github.com/hajianamir/UPS-Sizer/actions/runs/50740899683) (Job `156575602146`) rebuilt `Phylax_Help.chm` (**46,690 bytes**, commit `456f723`) and verified via `hh.exe -decompile` that all 11 extension topics, `quick-help.html` (+ all 5 new links), and `Phylax_Help.{hhc,hhk}` are present.
- **G4 (Standards-backed catalog audit):** **CLOSED (audited + annotated)** — corrected `4 in` IMC (`105.40 mm`), `ccs_30` `T_m` (`700.0 °C`), DIN 43671 `50×5` (`583 A`) / `160×10` (`2220 A`) / `200×10` (`2690 A`), clarified `IEC_LTI` legacy IEC 60255-3 / BS 142, and annotated unverified/paywalled entries as `illustrative, pending licensed verification`.
- **G5 (Disclaimer consistency):** **CLOSED** — unified `electrical_screening.py` and all 5 GUI page subtitles; verified by `tests/test_verification_gates.py` (17/17 **PASS** locally and in CI).
- **G6 (Packaged smoke test):** **BLOCKED** by `needs: test` on the 5 pre-existing PR #6 failures from `main` (run `50589987306`).
- **Local non-GUI regression check:** **445 passed, 0 failed** (9.67 s, **92.83%** branch coverage on `phylax.core`).

---

## 5. Remaining Limitations & Follow-Up Actions

1. **PySide6 / Qt GUI tests blocked locally:** This Linux sandbox lacks `libGL.so.1`, `libEGL.so.1`, `libxkbcommon.so.0`, and `libdbus-1.so.3`, and `apt-get` outbound HTTP is blocked. Run the full suite including the 20 ignored Qt-dependent test files (especially `tests/test_five_new_modules_gui.py`, `tests/test_five_module_gui.py`, `tests/test_shell.py`, `tests/test_ups_frozen.py`, `tests/test_help_viewer.py`, and `phylax --smoke-test`) on Linux/Windows CI with Qt graphics libraries installed.
2. **CHM container recompilation:** `hhc.exe` / `chmcmd` are unavailable in this Linux sandbox. `phylax/help/Phylax_Help.{hhp,hhc,hhk}` and the 5 new HTML files are updated and pass `tests/test_help.py`; run `.github/workflows/help-build.yml` (`packaging/build_help.ps1`) on Windows CI to recompile `phylax/help/Phylax_Help.chm` with the 5 new topics.
3. **Illustrative catalogs & open standards gaps:** Paywalled full standard texts (IEC 60364-5-52, IEC 61386, IEC 61537, IEEE Std 80-2013, IEEE Std 242-2001, IEC 61439-1, IEC 60865-1) were not fetched directly; formulas and constants were cross-checked across ≥ 2 open engineering sources and documented in each dossier. Bundled conduit IDs, tray SWLs, ground-grid rod prices, generic fuse/LVCB curves, and assembly derating factors are screening defaults—verify against licensed standards and controlled manufacturer datasheets before formal design.
4. **Analytical screening scope:** Single-pair coordination (not multi-zone network topology), uniform soil (no two-layer/FEM), space-factor conduit fill without coupled thermal derating, and weak-axis busbar bending without modal/resonance analysis.
