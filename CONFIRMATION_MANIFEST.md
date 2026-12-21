# Confirmation Manifest — Ten-module Phylax extension (2.0.0)

Manifest date: **2026-12-09**<br>
Branch: `arena/a2d4f4ad-ups-sizer`<br>
Base commit: `2147432138324403789354012b9bc07e0d568069`

> **Current-branch verification:** Full A–R scenario coverage and CHM topic inclusion are verified. Windows CI run `48914453623` passed the full Linux and Windows suites, packaged build, installer, and clean-VM checks. CHM workflow run `48914200014` rebuilt the 42,202-byte help container and passed an actual decompile check for all six extension topic files. The current branch includes the generated CHM at `35fec5a` and the final frozen-baseline updates at `ef40726`.

**Current status: implementation and CI packaging gates pass; broad scenario/engineering acceptance remains incomplete.** Outputs are preliminary engineering screening only—not for installation, procurement, protection settings, or certification.

## Current branch: five added modules

| Area | Current evidence | Result / limitation |
|---|---|---|
| New sizing engines and inputs | `phylax/core/{cable,transformer,ats,capacitor,harmonic}/`; catalogs under `phylax/catalogs/` | Implemented as screening aids with synthetic/illustrative values; not normative or certified equipment selections. |
| Reports, diagrams, validation and plots | New report wrappers and shared screening renderer; `phylax/diagrams/new_modules.py`; per-module validation modules; Cable and Harmonic GUI plots | Engine/report/diagram smoke checks ran locally. Reports are not a substitute for full engineering studies. |
| GUI pages and all-ten shell registration | Five new `PS*`-based pages; `phylax/gui/shell.py`; GUI and navigator test suites | CI run `48911680863` passed the full Linux suite and Windows suite. The launch test now navigates all ten modules; theme toggling and snapshot metric tests pass after scoping plot-heavy page styling to the form pane and using palette-only baseline restoration in cleanup. Frozen `MainWindow` remains byte-identical. Local Qt execution remains blocked by missing `libGL.so.1`. |
| Workspace | `phylax/core/workspace.py`; new all-ten round-trip in `tests/test_five_module_extension.py` | Core serialization round-trip passed. Shell-driven save/load was not GUI-tested. |
| Frozen files | `research/frozen_baseline_sha256.json` pins 109 tracked `phylax/` files from baseline `48dc7dc9e6b99f2c87e255a382659ff1c27aa6c0`; `tests/test_ups_frozen.py::test_frozen_ups_files_are_byte_identical` also passed | Existing frozen UPS files and the tracked pre-extension files covered by the new manifest match their baselines. Shell/workspace registration, `__main__.py`, new files, welcome/help viewer and added HTML topics are outside that hash list. |
| New tests | `tests/test_five_module_extension.py`, `tests/test_five_module_gui.py`, `tests/test_help_viewer.py`, `tests/test_snapshots.py` | Formula/edge branches, report exports, catalog/package inclusion, workspace round-trip, GUI navigation, theme behavior, launch verification and snapshot calibration were exercised by the passing current CI run. Existing frozen UPS assets are hash-checked with CRLF normalization for text while preserving binary bytes. |
| Verification run | GitHub Actions `48914453623` on commit `ef4072658049230c2231bc053b82279741021e16` | **PASS**: full Linux suite and source smoke; Windows full test suite and packaging; portable GUI/shortcut verification; installer build and silent install/upgrade/uninstall checks; clean-VM installer verification with no Python. Full A–R case list passed. CHM topic decompilation passed separately in run `48914200014`. |
| Syntax and smoke | Python compile checks; source smoke in current CI; packaged smoke in Windows CI | Passed. Packaged smoke and visible GUI/shortcut checks also passed on Windows and on the clean VM. Local GUI execution remains unavailable because this sandbox lacks `libGL.so.1`. |
| Full pytest / GUI | GitHub Actions run `48907058773` on `fbdec8844bd06d8f8e38b4497dcf2e999dd84325`; local attempt with PySide6 6.12.1 | CI started the full suite (468 collected) but hit a fatal Qt segmentation fault in `test_gui.py::test_theme_and_catalog_filter`, before the GUI-extension and parity tests. The Linux diagnostic check captured the stack in `shell.py::_on_theme_changed` → `theme/manager.py::apply` → `setStyleSheet`. A local retry is still blocked at Qt import by missing `libGL.so.1`. GUI navigation/state retention, frozen numeric parity scenarios and visual checks remain unverified pending rerun after the signal-lifecycle fix. |
| Portable build, Inno installer, clean Windows VM | Windows jobs in run `48911680863` | **PASS**: `windows-build` and `windows-clean-vm` both succeeded. The packaged executable, shortcut, help-container proof, silent installer verification, and artifact-only clean-VM checks all passed. The CHM was proven bundled, but individual new topics were not inspected. |
| Offline help | `phylax/help/Phylax_Help.chm`; HHP/HHC/HHK project maps; `.github/workflows/help-build.yml` | **PASS** in run `48914200014`: compiled CHM was 42,202 bytes, passed ITSF validation, and `hh.exe -decompile` extracted each of the six extension topics (motor, cable, transformer, ATS, capacitor, harmonic). The rebuilt CHM was committed at `35fec5a`. Source-level topic/link tests pass in run `48914453623`. |
| Numeric parity and scenarios A–R | Named scenario tests and Windows packaged verification listed below | Current full Linux and Windows test jobs passed. The explicit A–R mapping is recorded below so its coverage is auditable. |

## Scenario matrix A–R verification map

These are the repository's documented module acceptance groups: A is frozen UPS golden; B–G cover generator/charger/solar; H covers navigation retention; I is packaged-app verification; J–R exercise the five added electrical modules. All test-node rows passed in the full Linux and Windows suites in run `48914453623` (source commit `ef4072658049230c2231bc053b82279741021e16`). Scenario I is covered by the passing `windows-build` and `windows-clean-vm` jobs in that run.

| ID | Acceptance case | Verification |
|---|---|---|
| A | Frozen UPS sizing golden result | `tests/test_ups_frozen.py::test_acceptance_scenario_a_golden_results` |
| B | Generator motor-start sizing/frame selection | `tests/test_generator.py::test_acceptance_b_motor_starting_selects_400kva_frame` |
| C | Generator light-load/wet-stacking warning | `tests/test_generator.py::test_acceptance_c_light_running_load_warns_wet_stacking` |
| D | Charger 38.75 A calculation snaps to 40 A | `tests/test_charger_dc.py::test_acceptance_d_38_75_snaps_to_40a` |
| E | Charger downtime-window violation is surfaced | `tests/test_charger_dc.py::test_acceptance_e_downtime_window_violation` |
| F | Solar 8 kWh/day sizing | `tests/test_solar.py::test_acceptance_f_8kwh_day_sizing` |
| G | Design-month PSH change rescales the PV array | `tests/test_solar.py::test_acceptance_g_design_month_psh_change_rescales_array` |
| H | Navigation retains each module's inputs/results | `tests/test_five_module_gui.py::test_ten_module_navigation_retains_inputs_and_calculated_results`; legacy shell retention also covered by `tests/test_shell.py::test_navigation_retains_per_module_state` |
| I | Packaged executable smoke, GUI/shortcut checks, installer and clean-VM verification | `windows-build` and `windows-clean-vm` jobs; CI run `48911680863` |
| J | Cable load-basis conversion and voltage-drop selection | `tests/test_five_module_extension.py::test_cable_load_basis_conversion_and_voltage_drop_selection` |
| K | Cable single-phase, DC and buried-aluminium cases | `tests/test_five_module_extension.py::test_cable_single_phase_dc_and_buried_aluminium_cases` |
| L | Cable selection/start failure reporting | `tests/test_five_module_extension.py::test_cable_selection_failure_and_starting_failure_are_explicit` |
| M | Transformer demand, growth, derating and K-factor | `tests/test_five_module_extension.py::test_transformer_demand_growth_derating_and_k_factor` |
| N | Transformer operating kVA and catalog-ceiling warnings | `tests/test_five_module_extension.py::test_transformer_operating_kva_and_catalog_ceiling_warnings` |
| O | ATS frame screened against fault withstand | `tests/test_five_module_extension.py::test_ats_frame_uses_fault_withstand_when_catalog_has_candidate` |
| P | Capacitor correction and resonance screen | `tests/test_five_module_extension.py::test_capacitor_correction_and_harmonic_resonance_screen` |
| Q | Harmonic frequency scan and compliance result | `tests/test_five_module_extension.py::test_harmonic_filter_frequency_scan_and_compliance_results` |
| R | High-pass filter and IEEE 519 threshold branches | `tests/test_five_module_extension.py::test_harmonic_high_pass_and_ieee519_threshold_branches` |

**Compatibility note:** legacy shell tests assert five top-level navigation groups and a five-container root stack. The ten-module shell preserves those outer counts while adding five expanded child entries and nested page stacks; current Linux and Windows CI passed the compatibility, navigation, and launch-verification tests.

## Historical evidence

Sections below preserve prior branch/run records. They describe earlier software states and artifacts only; they do not verify the current branch.

## Purpose

This manifest records what has been implemented and verified, what remains environment-specific, and what must not be inferred from a successful calculation or smoke test.

**Status: preliminary engineering screening software. Not for installation, procurement, protection settings, or certification.**

## Implemented scope

| Area | Implementation | Evidence |
|---|---|---|
| Battery engineering | Chemistry limits, temperature screens/overrides, C8/C10/C20 selection, energy/Peukert sizing, string configuration, independent runtime cross-check; autonomy demand stays on the original protected load | `core/standards.py`, `core/battery.py`, `core/sizing.py`, `tests/test_battery_engineering.py`, `tests/test_core_edge_cases.py`, `tests/test_sizing_engine.py` |
| UPS/power | Input/output current, losses, efficiency, DC power, module/frame and redundancy screens, explicit `N` outage warning | `core/ups.py`, `core/redundancy.py`, `core/performance.py`, power/protection tests |
| UPS requirements/evidence | Requirements-led frame and product screening, exact manufacturer operating/overload evidence, IEC 62040-3 and IEEE 519 screens, condition confirmation, balanced/efficiency/footprint/cost ranking | `core/ups_sizing.py`, `core/sizing.py`, `tests/test_ups_sizing.py`, `tests/test_ups_evidence.py` |
| Startup/inrush screening | Aggregate-current startup events converted to kVA/kW; per-event UPS overload evidence including required kW percentage; battery DC current, C-rate, standalone startup energy vs autonomy Ah, approximate ohmic voltage sag; exact high-rate current rows can add parallel strings | `core/ups_sizing.py`, `core/sizing.py`, `validation/rules.py`, `tests/test_inrush.py` |
| Charger/recharge | Simplified charger-current and C10/10 screen; 1.2C/I labeled as estimate, not verified recharge time | `core/charger.py`, `tests/test_protection_recharge.py` |
| Ventilation | Preliminary IEC 62485-2 arithmetic with overrides and explicit non-design warning | `core/ventilation.py`, engineering notes |
| Catalogs | 50 curated records across CSB, GS Yuasa, EnerSys, Panasonic, and non-manufacturer templates; source/revision metadata; user import/filter/persistence | `phylax/catalogs/*.json`, `tests/test_catalogs.py`, GUI tests |
| GUI | PySide6 workspace, UPS requirements workflow, inrush/startup tab, UPS product catalog tab, validation/results/warnings, themes, catalog controls, custom imports, project save/load, post-failure state | `gui/main_window.py`, `tests/test_gui.py`, `tests/test_report_gui.py`, `tests/test_inrush.py` |
| Diagrams | Conceptual SLD via uniwire with built-in SVG and optional Graphviz fallbacks; `resvg-py` rasterization; SLD summary and DC fuse screen include inrush DC current | `diagrams/sld.py`, `tests/test_sld.py` |
| Curves | Eight modeled plots: discharge, charge, efficiency, runtime, Peukert, THDi, redundancy, inrush | `diagrams/curves.py`, performance-curve tests |
| Exports/projects | PDF with UPS selection, transient-duty and inrush screens, Excel with UPS Transient Duty and Inrush Startup sheets, BOM CSV, deterministic `.upsproj` round-trip, nested JSON serialization | `report/pdf_builder.py`, `core/project.py`, report/project tests |
| Paths/portability | Bundled resource lookup and per-user/portable data-directory handling | `core/paths.py` |
| Engineering help | Quick-help workflow plus formula-based reference topics as offline HTML and validated Microsoft CHM; native Windows help launch with HTML fallback; dedicated compile/validate workflow | `phylax/help/`, `packaging/build_help.ps1`, `.github/workflows/help-build.yml`, `tests/test_help.py` |
| Packaging | Windows one-file windowed PyInstaller specs bundling help/CHM, one-command build script, icon/data, shortcut script, Windows verification script, CI workflow | `build/phylax.spec`, `packaging/build_windows.ps1`, `packaging/phylax.spec`, `.github/workflows/windows-build.yml` |
| Smoke test | Real GUI/engine/diagram/export/project path with machine-readable result | `phylax/__main__.py --smoke-test` |

## Verified on Linux

| Check | Result | Notes |
|---|---|---|
| Full test suite | **202 passed** | Offscreen Qt, local Linux/Python 3.11 environment |
| Calculation-module coverage | **94.01%** | Exceeds configured 90% gate |
| GUI/report GUI/inrush tests | **15 passed** | Requirements workflow, calculation/invalidation, theme/catalog, CHM launch, exports, project round-trip, inrush conversion/evidence/battery/GUI coverage |
| Source smoke test | **PASS** | Produced PDF, Excel, BOM, SVG/PNG, eight curve PNGs, `.upsproj`, and `smoke_result.json`; `help_chm_present: true` |
| Smoke inrush duty | **1 event, 180 A / 0.2 s / PF 0.25** | Governing transient source `inrush`; maxima 124.708 kVA, 89.0 A DC, 0.494 h⁻¹ per string |
| Default smoke battery | **38 series × 5 parallel = 190 blocks** | CSB GP1272, energy-Peukert sizing |
| Default smoke autonomy | **30 minutes** | Estimated runtime 33.837 minutes at 100% load |
| Default smoke UPS selection | **10 kVA, one module, `frame-screen-only`** | No manufacturer catalog supplied; no product recommendation inferred |
| SLD renderer | **uniwire** | 20,167 B SVG; `resvg-py` PNG rasterization succeeded after normalizing physical root units |
| Report artifacts | PDF 432,266 B; Excel 20,624 B; BOM 934 B | Generated by the source smoke test |
| Project artifact | 66,219 B | Deterministic `.upsproj` round-trip passed |
| Python compilation | Passed | `compileall` after GUI fixes |

The local sandbox uses temporary Qt runtime shims and reports a nonfatal NumPy 1.x/2.x ABI warning from an installed binary dependency. The warning is treated as a dependency compatibility issue, not ignored: pin a compatible plotting/binary dependency set (for example, a supported NumPy 1.x line) or rebuild against NumPy 2 before release. A nonfatal Matplotlib figure-retention warning also appears during GUI export tests; closing figures after use is a follow-up. CI installs normal system Qt libraries and should verify these warnings are absent. This local workaround is not part of the application distribution.

## CHM build on GitHub Actions

- Successful workflow run: https://github.com/hajianamir/UPS-Sizer/actions/runs/48495300010
- Workflow commit: `bc68d8e7f2327415aa0ac14e67ab838e5add66b5`
- Compiled artifact commit: `252c744` (`Add compiled CHM engineering help [skip ci]`)
- Completed: 2026-12-10 07:25 UTC
- Result: HTML Help Workshop compilation and `ITSF` container validation passed; `phylax/help/Phylax_Help.chm` is 29,464 bytes, covers the new quick-help and inrush topics, and is bundled by both PyInstaller specifications.

Prior run for ancestor help sources: https://github.com/hajianamir/UPS-Sizer/actions/runs/48422796396 (2026-12-09, 25,246-byte CHM).

## GitHub Actions Windows runners

- Successful packaging workflow run: https://github.com/hajianamir/UPS-Sizer/actions/runs/48495795298
- Run commit: `8ecf129fcb628a1d3047f033a744371b703fc551` (branch tip: inrush scope plus recompiled 29,464-byte CHM)
- Completed: 2026-12-10 07:32 UTC

| Job | Result | Evidence |
|---|---|---|
| `test` | **PASS** | Linux full suite (202 tests), ≥90% core coverage gate, and source smoke test |
| `windows-build` | **PASS** | Windows full suite with coverage gate, one-file windowed `Phylax.exe`, packaged smoke test with required `help_chm_present: true` and asserted inrush screen, native Windows GUI readiness, shortcut creation/property/target verification |
| `windows-clean-vm` | **PASS** | Fresh `windows-2022` runner; artifact-only download; no checkout or Python setup; empty dedicated `PATH`; repeated packaged smoke, native GUI, and shortcut-target checks |

Published artifacts:

- `UPSSizer-Windows-x64` — 86,959,774 bytes; executable, `.lnk`, documentation, build/verification scripts, and build verification evidence;
- `UPSSizer-clean-Windows-verification` — 696,411 bytes; clean-VM verification evidence;
- `test-and-smoke-results` — 731,277 bytes; Linux coverage and source smoke output.

Both `test` jobs run the full suite with `--cov-fail-under=90`, so the 202-test suite and coverage gate hold on Linux and Windows CI. The packaged verification script fails the build unless the smoke result is `PASS` with `help_chm_present`, the GUI creates a visible main window on a native (non-offscreen) platform, shortcut target/working-directory/icon checks pass with a normal target launch, and no Python resolves on the isolated `PATH`; all of these gates passed in both `windows-build` and `windows-clean-vm`. The packaged smoke test itself raises unless the startup/inrush screen is populated, so the inrush path is covered in the packaged application.

Prior run for ancestor commits (192-test scope, no inrush events): https://github.com/hajianamir/UPS-Sizer/actions/runs/48425950673 (2026-12-09).

**Shortcut scope:** the headless runner cannot reliably activate a `.lnk` through interactive ShellExecute. CI validates the serialized shortcut target, working directory, icon, and arguments, then launches that exact target to confirm normal startup. Native GUI readiness is verified separately with `--gui-launch-test`. Interactive physical-desktop double-click testing remains recommended.

## Extension: four-module screening platform (branch `arena/1c02b80e-ups-sizer`)

The accepted UPS module above is preserved unchanged and embedded in a navigation shell with three new screening modules (Diesel Generator, Battery Charger DC, Solar PV Off-Grid), per-module PDF/Excel reports with export validation gates, block diagrams, and one app-level `.phylax` workspace.

### Extension scope

| Area | Implementation | Evidence |
|---|---|---|
| UPS preservation | Engine, formulas, catalogs, GUI, help, outputs frozen; shell embeds `MainWindow` unchanged | `tests/test_ups_frozen.py`, `tests/ups_frozen_baseline.json` (59 files, line-ending-normalized hashes) |
| Diesel generator | Running + starting kVA, 6×FLC default, NEC 700/701/702 + ISO 8528 classes, altitude/temperature derating, standard-frame selection, wet-stacking and step-load screens, subtransient dip estimate, fuel estimates | `core/generator/`, `catalogs/screening/generators.json`, `tests/test_generator.py` |
| Battery charger DC | IEEE 946 `I=K·C/H+Lc`, NEMA snap to 200 A then 100 A steps, actual-recharge vs window check, AC input power/current, 3-phase preference | `core/charger_dc/`, `tests/test_charger_dc.py` |
| Solar PV off-grid | Wh/day or schedule entry, design-month PSH, itemized loss budget, array/battery/inverter sizing, energy balance, monthly table | `core/solar/`, `catalogs/screening/pv_*.json` + `irradiance.json`, `tests/test_solar.py` |
| Shell/workspace | Left-tree + stacked pages, per-module retention, shared theme, platform welcome, `.phylax` save/load of all four modules | `gui/shell.py`, `gui/pages/`, `core/workspace.py`, `tests/test_shell.py`, `tests/test_workspace.py` |
| Reports/diagrams | Per-module PDF/Excel builders, conceptual block diagrams with bundled DejaVu fonts | `report/module_reports.py`, `diagrams/block_diagram.py`, `tests/test_module_reports.py` |
| Smoke/CI | 4-module smoke (UPS + 500 kVA / 50 A / 6-panel scenarios + workspace round-trip), Windows pytest log published as check run on failure | `phylax/__main__.py`, `.github/workflows/windows-build.yml` |

### Extension verification

- Local Linux: **266 passed** (202 accepted + 64 new), new-module coverage **91.36%** (≥90% gate), total core coverage 93.63%; golden scenario A replays the accepted UPS results exactly (38s × 12p, 63.08 min, 1 × 200 kVA frame screen).
- Module acceptance scenarios B–G verified through engines and GUI pages; scenario H (navigation retention) and export gates covered in `tests/test_shell.py` / `tests/test_module_pages.py`.
- Module diagram PNGs visually verified with bundled-font text; UPS smoke artifacts unchanged (PDF 432,266 B, BOM 934 B, SLD 20,167 B).
- Packaging run: https://github.com/hajianamir/UPS-Sizer/actions/runs/48510459962 — commit `679fd1a`, completed 2026-12-10 09:08 UTC; `test`, `windows-build`, and `windows-clean-vm` all **PASS**. The packaged `UPSSizer.exe` smoke test exercises all four modules, per-module PDFs, and the workspace round-trip, so scenario I is covered in the packaged application.
- Artifacts: `UPSSizer-Windows-x64` 87,315,922 B; `UPSSizer-clean-Windows-verification` 956,265 B; `test-and-smoke-results` 991,839 B.
- Windows-only fixes during verification (all covered by tests): CRLF-robust frozen hashes + LF checkout attributes; `pytest.approx` for libm-computed golden floats; QSettings boolean normalization (registry/INI backends return `"true"`/`"false"` strings).
- No help sources changed, so no CHM rebuild was required; the committed 29,464-byte CHM remains valid.

### Extension limitations (in addition to the UPS list below)

- Generator fuel/derating/dip figures are generic screening values, not manufacturer curves; transient recovery, governor/AVR stability, harmonics, and NFPA 110 testing are not proven.
- Charger K factors for Li-ion/Ni-Cd are screening assumptions; charge profile, temperature compensation, and manufacturer approval are not established.
- Solar catalogs are generic templates and city PSH rows are illustrative values; string/MPPT design, protection, structures, shading, and dispatch are not designed.
- Block diagrams are conceptual screening drawings, not wiring documents.

## Extension: Phylax 2.0.0 modernization and dual-channel packaging (branch `arena/a3780bbf-ups-sizer`)

The accepted four-module screening platform above is preserved behaviorally and given a presentation-layer-only modernization (design-token theme system, custom widget set, restyled shell/pages/plots/diagrams/dialogs, Lucide icons, Inter/JetBrains Mono fonts) plus a second distribution channel: a thin Inno Setup installer that wraps the exact same portable bytes. No numeric result, unit, label wording, message string, window title, module name, or navigation entry changed.

### Extension scope

| Area | Implementation | Evidence |
|---|---|---|
| Token theme system | Central `ThemeManager` + Light/Dark QSS regenerated from `theme/tokens.py` by `scripts/regen_qss.py`; window-level QSS with palette-only fast path | `phylax/gui/theme/`, `scripts/regen_qss.py`, `tests/test_theme_tokens.py` |
| Widget set | 15 `PS*` QWidget subclasses (buttons, cards, badges, banners, meters, steppers) + plot/SLD chrome theming + SVG recoloring | `phylax/gui/widgets/`, `tests/test_ps_widgets.py` |
| Restyle | Shell, 4 module pages, welcome/settings/about, report CSS (teal accents, data bytes unchanged), refreshed `app.ico` | `tests/test_modern_ui.py`, `tests/test_shell.py`, PNG snapshot baselines |
| Fonts/icons | Bundled Inter + JetBrains Mono (SIL OFL) and 25 Lucide SVGs (ISC), no runtime download | `phylax/gui/resources/fonts/`, `phylax/gui/resources/icons/`, `LICENSES.md` |
| Installer | Inno 6 `installer/phylax.iss` (stable AppId, admin+dialog dual mode, `UsePreviousAppDir` upgrade, data-keep uninstall prompt); `installer/build.ps1` refuses to run without the already-built portable output and never invokes PyInstaller; optional Authenticode via `scripts/sign.ps1` | `installer/`, `tests/test_installer.py` |
| Verification | `packaging/verify_installer.ps1`: silent install, installed-exe SHA256 byte-identity with portable, installed-app smoke parity, single-ARP-entry upgrade, shortcut-target check, silent uninstall removing app + ARP while keeping user data; run by both the build job and the no-Python clean-VM job | `.github/workflows/windows-build.yml`, `tests/test_packaging.py` |
| Docs | README download-options section (portable vs installer, silent flags, same-binary guarantee) | `README.md` |

### Extension verification

- Local Linux: full suite green (374 passed at the packaging sign-off commit, plus the byte-identity regression test on top), core coverage 93.52% (≥90% gate); the 4 numeric-parity scenarios replay byte-identical values and the Light/Dark snapshot baselines hold at 100%/150%.
- Frozen proof: `tests/test_ups_frozen.py` + `tests/ups_frozen_baseline.json` (62 files) regenerated for the added packaging tests — every engine, catalog, validation, diagram, and help entry remains byte-identical to the accepted state; only `tests/test_packaging.py` (added regression tests) differs.
- Packaging run: https://github.com/hajianamir/UPS-Sizer/actions/runs/48660337134 — commit `fa58314`, completed 2026-12-10 22:29 UTC; `test`, `windows-build`, and `windows-clean-vm` all **PASS**, including the 5-assert silent installer verification on both the build VM and the no-Python clean VM.
- Artifacts: `Phylax-Windows-x64` 88,019,431 B; `Phylax-Setup` 89,187,348 B; `Phylax-clean-Windows-verification` 1,983,236 B; `test-and-smoke-results` 1,001,614 B.
- Windows-only fixes during verification (all covered by tests): Inno relative paths resolve against the script dir; in-script `#define` defaults must be `#ifndef`-guarded or they overwrite iscc `/D` overrides; PowerShell `&` does not wait for GUI-subsystem exes (use `Start-Process` + bounded `WaitForExit`, never `$LASTEXITCODE` or unbounded `-Wait`); PowerShell has no function hoisting; `/SUPPRESSMSGBOXES` does not suppress `[Code]` `MsgBox` calls (the uninstall prompt needs an `UninstallSilent()` guard); CI publishes transcripts/check-runs as diagnostics because step logs are not API-readable.

### Extension limitations (in addition to the lists below)

- The CI-built installer is unsigned (release signing via `scripts/sign.ps1` needs a publisher certificate that CI does not hold); Windows SmartScreen will warn on first download.
- Silent uninstall always keeps `%APPDATA%\\Phylax` user data by design; only the interactive uninstall offers deletion, and the offer appears only when the data directory exists.
- Shortcut/ARP/icon assertions run headless in CI; interactive Start Menu behavior on a physical desktop is not proven beyond the COM shortcut-activation probe.
- The token theme changes presentation only; WCAG AA contrast was verified programmatically, not by a human-factors review.

## Not verified / still required

The following are **not confirmed** by this manifest:

- interactive physical-desktop double-click behavior of the `.lnk` (headless CI validates shortcut properties and target startup);
- interactive CHM display on a physical Windows desktop (the workflow validates compilation/container integrity and the GUI test validates the native `os.startfile` launch path);
- independent completeness or current availability of manufacturer catalogs;
- any installed-system runtime guarantee;
- DC fault/interrupting/SCCR adequacy, protection coordination, conductor sizing, grounding, or code compliance;
- ventilation/gassing design for a real room or enclosure;
- IEEE 519 or other harmonic compliance;
- seamless transfer, installed overload performance beyond the exact-evidence screen, maintenance bypass, or real redundancy/availability;
- actual starting-current waveforms, harmonics during inrush, phase unbalance, or DC protection adequacy for startup duty (aggregate current is a screening input, not a transient study);
- verified recharge time for a selected charger/battery pairing;
- professional engineering review or certification.

PyInstaller is platform-specific. The Windows executable and clean-runner evidence above were generated on Windows/CI, not by cross-compiling on Linux.

## Reproduce Windows evidence locally

Run on Windows after installing `.[dev,packaging]`:

```powershell
py -m PyInstaller --noconfirm --clean build/phylax.spec
.\packaging\create_shortcut.ps1 -Executable .\dist\Phylax.exe -ShortcutPath .\Phylax.lnk
.\packaging\verify_windows.ps1 -Executable .\dist\Phylax.exe -ShortcutPath .\Phylax.lnk -OutputDirectory .\windows-verification
```

Retain:

- `windows-verification/smoke/smoke_result.json`;
- `windows-verification/smoke/windows_verification.json`;
- `windows-verification/gui-launch/gui_launch_result.json`;
- the created `.lnk` and executable;
- CI logs/artifact names from `.github/workflows/windows-build.yml`;
- clean-VM test notes, including absence of Python, launch result, and export/save behavior.

## Engineering confirmations required before real use

A qualified engineer must confirm, for the exact site and products:

1. Load kVA/kW, power factor, transients, harmonics, efficiency, and operating voltage.
2. UPS frame/module rating, overload, topology, transfer, bypass, redundancy, and architecture.
3. Battery model/revision, discharge data, end-of-life autonomy, temperature/aging/design margins, end voltage, and maximum charge voltage.
4. Inverter DC voltage/current window and battery/charger compatibility.
5. Charger profile and actual recharge time under simultaneous load and environmental conditions.
6. Battery fault current, DC protection voltage/current/interrupting/SCCR ratings, selectivity, and conductor thermal withstand.
7. Ventilation/gassing, room/enclosure geometry, fire/environmental requirements, and applicable codes.
8. Current manufacturer datasheets, licensed standards, local regulations, and installation requirements.

## Acceptance statement

The source code, Linux test evidence, and successful Windows CI run support this statement:

> The application implements a documented preliminary UPS/battery screening workflow with auditable calculations, assumptions, warnings, catalog provenance, diagrams, exports, project persistence, GUI tests, and a smoke-test path.

They do **not** support this statement:

> The application is a certified UPS/battery design tool, its catalogs are complete manufacturer approvals, or a calculated configuration is safe, compliant, available, or guaranteed to achieve autonomy.

See `README.md` and `research/engineering_notes.md` for operating instructions, formulas, sources, and limitations.

## Addendum — 2026-12-20: Fifteen-module extension (5 new electrical screening modules)

Branch: `arena/737dbe13-ups-sizer`

Added five new preliminary electrical screening modules alongside the existing ten:
- Conduit / Flexible Conduit Sizing (`phylax/core/conduit/`, `research/conduit_sizing.md`)
- Cable Tray / Ladder Sizing (`phylax/core/cable_tray/`, `research/cable_tray_sizing.md`)
- Ground Grid Sizing (`phylax/core/ground_grid/`, `research/ground_grid_sizing.md`)
- Protective Device Coordination (`phylax/core/protection_coordination/`, `research/protection_coordination.md`)
- Busbar Sizing (`phylax/core/busbar/`, `research/busbar_sizing.md`)

All five include JSON catalogs, Pydantic screening engines, validation gates, extended PDF/Excel reports (Summary, Inputs, Calculations, BOM/Schedule, Assumptions, References, Warnings), conceptual SVG diagrams, PySide6 GUI pages with plots nested in the 5-group left-rail shell, `.phylax` v1 workspace persistence, offline HTML help pages linked from `quick-help.html`, `HELP_TOPICS`, and `Phylax_Help.{hhp,hhc,hhk}`.

Verification summary (Linux sandbox without `libGL.so.1`):
- Non-GUI pytest suite (`-p no:pytest-qt`, 20 Qt-dependent test files ignored): **428 passed, 0 failed** (`92.83%` branch coverage on `phylax.core`, meeting `fail_under = 90`).
- New module branch coverage: `busbar` 100%, `ground_grid` 100%, `conduit` 99%, `cable_tray` 95%, `protection_coordination` 93%.
- `tests/ups_frozen_baseline.json`: 62 files, 29 approved remediations (25 pre-existing + 4 help map/quick-help updates), 0 drift.
- Pending external CI: Qt/GUI suite (`tests/test_five_module_gui.py`, `tests/test_five_new_modules_gui.py`, etc.) and CHM recompilation (`.github/workflows/help-build.yml` on Windows).

See `research/five_new_modules_verification_report.md` for full details, known-answer verification results, and open limitations.

## Gate-Closure Update — 2026-12-21 (G1–G6)

Head commit: `d3eeced` (compiled CHM commit `456f723`). Full report: `research/verification_gates_closure.md`.

| Gate | Status | Evidence |
|---|---|---|
| G1 — GUI / Qt tests in CI | Partial (0 new regressions) | Run `50741390669` (`ubuntu-latest`, Python 3.11.18, PySide6 6.12.1): **588 passed, 5 failed, 94.32% branch coverage**. All 5 failures match pre-existing `main` PR #6 run `50589987306` (`test_module_pages.py` ×2, `test_numeric_parity.py` ×2, `test_ups_frozen.py::test_acceptance_scenario_a_golden_results`). |
| G2 — 15-module shell GUI | **CLOSED** | Run `50741390669`: `test_five_module_gui.py`, `test_five_new_modules_gui.py`, `test_shell.py`, `test_help_viewer.py` (15-module Help menu & `--gui-launch-test`), and `test_navigator.py` keyboard nav all **PASS**. |
| G3 — CHM recompiled & verified | **CLOSED** | Run `50740899683` (`windows-latest`, 58 s): `Phylax_Help.chm` rebuilt (`42,396 → 46,690 bytes`, committed at `456f723`); `hh.exe -decompile` confirmed all 11 extension topics + `quick-help.html` (+ all 5 new links) + `Phylax_Help.{hhc,hhk}`. |
| G4 — Catalog standards audit | **CLOSED (audited + annotated)** | Corrected `4 in` IMC (`105.40 mm`), `ccs_30` `T_m` (`700.0 °C`), DIN 43671 `50×5` (`583 A`) / `160×10` (`2220 A`) / `200×10` (`2690 A`), `IEC_LTI` legacy note; annotated remaining paywalled/illustrative values as `illustrative, pending licensed verification`. |
| G5 — Disclaimer consistency | **CLOSED** | Unified `electrical_screening.py` and 5 GUI page subtitles; verified by `tests/test_verification_gates.py` (17/17 **PASS** locally and in CI). |
| G6 — Packaged smoke test | **BLOCKED (upstream `needs: test`)** | Skipped in run `50741390669` because the 5 pre-existing PR #6 failures from `main` caused `test` to exit 1. Resolve those 5 failures on `main` in a separate PR, then re-run `windows-build.yml`. |

Local non-GUI regression check after all updates: **445 passed, 0 failed** (9.67 s, **92.83%** branch coverage on `phylax.core`). `tests/ups_frozen_baseline.json`: 62 files, 29 approved remediations, 0 drift.


