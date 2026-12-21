# Verification Gates Closure Report — 15-Module Phylax Suite

**Date:** 2026-12-21  
**Branch:** `arena/737dbe13-ups-sizer`  
**Base commit:** `afad608a21b8b5b7e96eb3a7298331c2e1891561` (`main` after PR #6)  
**Head commit tested:** `d3eeced` (compiled CHM at `456f723`, modules + audit updates at `8a644b5`)  
**Required disclaimer:** *“Preliminary engineering screen – not for installation, procurement, protection settings, or certification.”*

---

## Executive Summary

| Gate | Description | Status | Primary Evidence |
|---|---|---|---|
| **G1** | GUI / Qt tests executed in CI | **PARTIAL — 0 new regressions; blocked by 5 pre-existing `main` failures** | Run [`50741390669`](https://github.com/hajianamir/UPS-Sizer/actions/runs/50741390669) (Job `156577197282`, Check Run `156578168456`): **588 passed, 5 failed, 94.32% branch coverage**. All 5 failures are byte-for-byte identical to `main` PR #6 run `50589987306`. |
| **G2** | 15-module shell integration at GUI level | **CLOSED** | Run `50741390669`: `test_five_module_gui.py`, `test_five_new_modules_gui.py`, `test_shell.py`, `test_help_viewer.py::test_shell_help_menu_lists_topics_and_about`, `test_help_viewer.py::test_gui_launch_test_navigates_all_modules_and_resolves_help`, and `test_navigator.py::test_keyboard_navigation_moves_between_modules` all **PASS**. |
| **G3** | CHM recompiled with 5 new topics + automated check | **CLOSED** | Run [`50740899683`](https://github.com/hajianamir/UPS-Sizer/actions/runs/50740899683) (Job `156575602146`): `Phylax_Help.chm` rebuilt (`42,396 → 46,690 bytes`, committed at `456f723`), ITSF validated, decompiled with `hh.exe -decompile`, verified all 11 extension topics + `quick-help.html` (and all 5 new links) + `Phylax_Help.{hhc,hhk}`. |
| **G4** | Standards-backed catalog verification & annotations | **CLOSED (audited + annotated)** | Cross-checked all 5 catalogs against ≥ 2 independent open sources; corrected 5 values (`4 in` IMC, `ccs_30` `T_m`, DIN 43671 `50×5` / `160×10` / `200×10`, `IEC_LTI` legacy note) and annotated every unverified/paywalled item as `illustrative, pending licensed verification` in JSON metadata, HTML help pages, and dossiers. |
| **G5** | Screening disclaimer consistency (testable) | **CLOSED** | Unified `DISCLAIMER` in `phylax/report/electrical_screening.py` and added verbatim disclaimer to all 5 GUI pages' subtitles. Added `tests/test_verification_gates.py` (17 tests, all **PASS** locally and in CI run `50741390669`). |
| **G6** | Packaged smoke test (`Phylax.exe --smoke-test`) | **BLOCKED (upstream `needs: test` gate)** | Not reached in run `50741390669`: `windows-build` and `windows-clean-vm` (and Linux `Run source smoke test`) were skipped because the `test` job exited 1 on the 5 pre-existing PR #6 failures from `main` (run `50589987306`). No gate relaxation or test skipping was applied. |

---

## Detailed Gate-by-Gate Evidence

### G1 — GUI / Qt Tests Execution (CI)
- **Workflow:** `.github/workflows/windows-build.yml` (`test` job on `ubuntu-latest`, Python 3.11.18, PySide6 6.12.1, `QT_QPA_PLATFORM=offscreen`, `MPLBACKEND=QtAgg`).
- **First run (`50741059545` on `456f723`):** 585 passed, 8 failed. Diagnosed as:
  - **3 failures from our 10 → 15 expansion** (stale test assertions in `tests/test_help_viewer.py` × 2 and `tests/test_navigator.py` × 1). Fixed in commit `d3eeced`.
  - **5 pre-existing failures from `main` (PR #6, run `50589987306`).**
- **Second run (`50741390669` on `d3eeced`, Job `156577197282`, Check Run `156578168456`):**
  - **588 passed, 5 failed** in 79.82 s.
  - **Core branch coverage:** **94.32%** (`4,171` statements, `159` missed, `1,446` branches, `152` partial — exceeds `fail_under = 90%`).
  - **All 6/6 focused GUI diagnostic tests passed** (`exit=0`).
  - **Frozen UPS baseline:** `tests/test_ups_frozen.py::test_frozen_ups_files_are_byte_identical` **PASS** (62 files, 29 approved remediations, 0 drift).
- **Exact 5 pre-existing failures (verified identical to `main` run `50589987306`):**
  1. `tests/test_module_pages.py::test_generator_page_acceptance_b_motor_starting` (`assert 200 == 400`)
  2. `tests/test_module_pages.py::test_generator_page_dip_failure_blocks_export` (`assert False`)
  3. `tests/test_numeric_parity.py::test_ups_acceptance_scenario_a_is_unchanged` (`'manufacturer-power' == 'energy-peukert'`)
  4. `tests/test_numeric_parity.py::test_generator_smoke_scenario_selects_250kva` (`assert 200 == 250`)
  5. `tests/test_ups_frozen.py::test_acceptance_scenario_a_golden_results` (`'manufacturer-power' == 'energy-peukert'`)
- **Disposition:** Zero lines in `phylax/core/generator/`, `phylax/core/battery.py`, `phylax/core/sizing.py`, `phylax/gui/main_window.py`, `phylax/gui/pages/generator_page.py`, `enersys.json`, or `csb.json` were modified by this branch. Remediating those 5 pre-existing `main` failures is outside the scope boundary (*"does not change the frozen UPS engine"*).

### G2 — 15-Module Shell Integration (GUI)
- **Status:** **CLOSED**.
- **Passing tests in CI run `50741390669`:**
  - `tests/test_five_module_gui.py` (15 modules in 5 top-level shell groups, state retention) — **PASS**
  - `tests/test_five_new_modules_gui.py` (`test_fifteen_module_shell_registers_and_retains_new_modules`, `test_workspace_round_trip_for_five_new_modules`) — **PASS**
  - `tests/test_shell.py` (7 tests) — **PASS**
  - `tests/test_help_viewer.py::test_shell_help_menu_lists_topics_and_about` (all 15 help menu entries + `About Phylax`) — **PASS** (`exit=0`)
  - `tests/test_help_viewer.py::test_gui_launch_test_navigates_all_modules_and_resolves_help` (`--gui-launch-test` navigates all 15 modules, toggles theme, verifies `Phylax_Help.chm`) — **PASS** (`exit=0`)
  - `tests/test_navigator.py::test_keyboard_navigation_moves_between_modules` (`ups → cable → transformer → conduit → cable_tray → busbar → generator`, Up → `busbar`) — **PASS** (`exit=0`)

### G3 — CHM Recompilation & Automated Topic Verification
- **Status:** **CLOSED**.
- **Workflow updated:** `.github/workflows/help-build.yml` now decompiles `Phylax_Help.chm` and asserts all **11** extension topics (`motor`, `cable`, `transformer`, `ats`, `capacitor`, `harmonic`, `conduit`, `cable-tray`, `ground-grid`, `protection-coordination`, `busbar`), `quick-help.html` (plus all 5 new relative links inside it), `Phylax_Help.hhc`, and `Phylax_Help.hhk`.
- **CI evidence:** Run [`50740899683`](https://github.com/hajianamir/UPS-Sizer/actions/runs/50740899683) (Job `156575602146`, `windows-latest`, 58 s) — **SUCCESS**.
  - Compiled `phylax/help/Phylax_Help.chm`: **46,690 bytes** (up from 42,396 bytes).
  - Committed back to `arena/737dbe13-ups-sizer` at commit **`456f723`**.
  - Uploaded artifacts: `Phylax-CHM-help` and `Phylax-CHM-build-log`.

### G4 — Standards-Backed Catalog Audit & Annotations
- **Status:** **CLOSED (audited + annotated)**.
- **Confirmed & corrected items:**
  - `phylax/catalogs/conduits.json`: EMT 1/2–4 in confirmed against NEC Ch. 9 Table 4 summaries; IMC 1/2–4 in confirmed, **`4 in` IMC corrected `104.34 → 105.40 mm`** (`4.166 in`).
  - `phylax/catalogs/cable_trays.json`: NEMA VE 1 classes 12A/12B/12C (`74.4 / 111.6 / 148.8 kg/m @ 3.66 m`, SF = 1.5) confirmed across 4 vendor catalogs.
  - `phylax/catalogs/ground_grid.json`: IEEE 80 Table 1 constants confirmed for `copper_annealed`, `copper_hard_drawn`, `ccs_40`, `aluminium_ec`, `stainless_304`. **`ccs_30` `T_m` updated `1084 → 700.0 °C`** (conservative lower value between conflicting open IEEE 80-2000 Table 1 transcriptions).
  - `phylax/catalogs/protection_devices.json`: IEEE 242-2001 Table 15-3 CTIs (`0.30/0.20/0.22/0.12 s`), IEC 60255-151 (`SI`/`VI`/`EI`), and IEEE C37.112-2018 (`MI`/`VI`/`EI`) confirmed; **`IEC_LTI` clarified as legacy IEC 60255-3 / BS 142**.
  - `phylax/catalogs/busbars.json`: DIN 43671 bare-copper AC ratings confirmed across Druseidt, CELSA, Ampac Remscheid, and Bronmetal; **corrected `50×5` (`585 → 583 A`), `160×10` (`2230 → 2220 A`), and `200×10` (`2700 → 2690 A`)**.
- **Annotated `illustrative, pending licensed verification`:** Paywalled IEC 61386 & FMC/LFMC dimensions, IEC 61537:2023 Class A–D tiers/self-weights, ground-grid connection limits & conductor ODs, `GENERIC_FUSE` / `GENERIC_LVCB` curves, and busbar `aluminium` scale / `k_tab` / parallel-bar / yield values — documented in JSON `catalog_metadata.verification_status`, all 5 extension HTML help pages, and all 5 research dossiers.

### G5 — Screening Disclaimer Consistency
- **Status:** **CLOSED**.
- **Fixes applied:**
  - Updated `DISCLAIMER` in `phylax/report/electrical_screening.py` to match the exact required string (`Preliminary engineering screen – not for installation, procurement, protection settings, or certification.`).
  - Added the exact disclaimer to `module_subtitle` in all 5 new GUI pages (`conduit_page.py`, `cable_tray_page.py`, `ground_grid_page.py`, `protection_coordination_page.py`, `busbar_page.py`).
- **Automated test:** `tests/test_verification_gates.py` (17 parametrized tests verifying all 5 HTML help pages, all 5 GUI pages, all 5 core engine outputs, all 5 exported `.xlsx` `Summary!A2` cells, all 5 catalog `verification_status` blocks, and all G4 audited corrections) — **17/17 PASS** locally and in CI run `50741390669`.

### G6 — Packaged Smoke Test (`Phylax.exe --smoke-test`)
- **Status:** **BLOCKED by upstream `needs: test` gate (pre-existing `main` failures)**.
- In `.github/workflows/windows-build.yml`, `Run source smoke test`, `windows-build` (PyInstaller + `probe_exe_help.py` + `verify_windows.ps1` + Inno Setup), and `windows-clean-vm` all require `test` to exit 0. Because of the 5 pre-existing PR #6 failures inherited from `main` (run `50589987306`), those jobs were skipped in run `50741390669`.
- **Action needed to close G6:** In a dedicated PR targeting `main`, resolve or re-baseline the 5 pre-existing PR #6 `generator`/`ups` test failures (separate from the 5 new modules), then re-run `windows-build.yml` to verify `Phylax.exe --smoke-test` (and the embedded 46,690-byte `Phylax_Help.chm`) on Windows.

---

## Non-GUI Local Regression Check

- Command: `.venv/bin/python -m pytest -p no:pytest-qt` (20 Qt-importing test files ignored)
- Result: **445 passed, 0 failed** in 9.67 s (**92.83%** branch coverage on `phylax.core`, meeting `fail_under = 90.0%`).

---

## Residual Risks & Accepted Manual Gates

1. **5 pre-existing `main` failures (PR #6, run `50589987306`)** currently block `windows-build.yml` from reaching `Run source smoke test`, `windows-build`, and `windows-clean-vm`. Must be resolved separately on `main` (not relaxed or skipped).
2. **Paywalled full standard texts** (IEC 60364-5-52, IEC 61386, IEC 61537:2023, IEEE Std 80-2013, IEEE Std 242-2001, IEC 61439-1, IEC 60865-1, DIN 43671) remain uninspected directly; items marked `illustrative, pending licensed verification` must be confirmed against licensed standards and controlled manufacturer datasheets before formal design.
3. **Interactive Windows desktop checks** (double-clicking `Phylax.lnk`, opening CHM via `F1` / Help button in an interactive session, and SmartScreen warning behavior on an unsigned installer) remain accepted manual verification steps.
4. **Minor Matplotlib layout/figure warnings** observed in CI (`fig.tight_layout()` warning in `protection_coordination_page.py` and `busbar_page.py`, non-fatal); consider switching to `layout="constrained"` in a future UI polish pass.
