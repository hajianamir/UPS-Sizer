# Confirmation Manifest — UPS Sizer 1.0.0

Manifest date: **2026-12-10**<br>
Branch: `arena/bea8d9c8-ups-sizer`<br>
Base commit: `31c769f0523a517c1b1f1d70890f98cf193af0a0`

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
| Catalogs | 50 curated records across CSB, GS Yuasa, EnerSys, Panasonic, and non-manufacturer templates; source/revision metadata; user import/filter/persistence | `ups_sizer/catalogs/*.json`, `tests/test_catalogs.py`, GUI tests |
| GUI | PySide6 workspace, UPS requirements workflow, inrush/startup tab, UPS product catalog tab, validation/results/warnings, themes, catalog controls, custom imports, project save/load, post-failure state | `gui/main_window.py`, `tests/test_gui.py`, `tests/test_report_gui.py`, `tests/test_inrush.py` |
| Diagrams | Conceptual SLD via uniwire with built-in SVG and optional Graphviz fallbacks; `resvg-py` rasterization; SLD summary and DC fuse screen include inrush DC current | `diagrams/sld.py`, `tests/test_sld.py` |
| Curves | Eight modeled plots: discharge, charge, efficiency, runtime, Peukert, THDi, redundancy, inrush | `diagrams/curves.py`, performance-curve tests |
| Exports/projects | PDF with UPS selection, transient-duty and inrush screens, Excel with UPS Transient Duty and Inrush Startup sheets, BOM CSV, deterministic `.upsproj` round-trip, nested JSON serialization | `report/pdf_builder.py`, `core/project.py`, report/project tests |
| Paths/portability | Bundled resource lookup and per-user/portable data-directory handling | `core/paths.py` |
| Engineering help | Quick-help workflow plus formula-based reference topics as offline HTML and validated Microsoft CHM; native Windows help launch with HTML fallback; dedicated compile/validate workflow | `ups_sizer/help/`, `packaging/build_help.ps1`, `.github/workflows/help-build.yml`, `tests/test_help.py` |
| Packaging | Windows one-file windowed PyInstaller specs bundling help/CHM, one-command build script, icon/data, shortcut script, Windows verification script, CI workflow | `build/ups_sizer.spec`, `packaging/build_windows.ps1`, `packaging/ups_sizer.spec`, `.github/workflows/windows-build.yml` |
| Smoke test | Real GUI/engine/diagram/export/project path with machine-readable result | `ups_sizer/__main__.py --smoke-test` |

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

The committed `ups_sizer/help/UPS_Sizer_Help.chm` (25,246 bytes, `ITSF` signature) predates the new quick-help and inrush topics. Pushing this branch triggers the `Build CHM engineering help` workflow (`.github/workflows/help-build.yml`), which recompiles with HTML Help Workshop, validates the container, and commits the fresh CHM back to the branch.

Predecessor-branch evidence that the workflow compiles and validates this help project:

- Successful workflow run: https://github.com/hajianamir/UPS-Sizer/actions/runs/48422796396
- Workflow commit: `4d79f94d3db8a1e97a2260caaa35bb61b16a34cc`
- Compiled artifact commit: `da12c75` (`Add compiled CHM engineering help [skip ci]`)
- Completed: 2026-12-09 22:42 UTC
- Result: HTML Help Workshop compilation and `ITSF` container validation passed; the CHM is bundled by both PyInstaller specifications.

Fresh CHM bytes for this branch are recorded here after the workflow completes.

## GitHub Actions Windows runners

Full packaging re-verification for the new inrush scope runs on push via `.github/workflows/windows-build.yml`. It is **pending** at manifest date; the prior evidence below covers ancestor commits (192-test scope, no inrush events).

Prior evidence on this branch:

- Successful packaging workflow run: https://github.com/hajianamir/UPS-Sizer/actions/runs/48425950673
- Run commit: `f2e35a79438756d401937ccdd02724a0b28931ee`
- Completed: 2026-12-09 23:04 UTC

| Job | Result | Evidence |
|---|---|---|
| `test` | **PASS** | Linux full suite, ≥90% core coverage gate, and source smoke test |
| `windows-build` | **PASS** | Windows full suite, one-file windowed `UPSSizer.exe`, packaged smoke test with required `help_chm_present: true`, native Windows GUI readiness, shortcut creation/property/target verification |
| `windows-clean-vm` | **PASS** | Fresh `windows-2022` runner; artifact-only download; no checkout or Python setup; empty dedicated `PATH`; repeated packaged smoke, native GUI, and shortcut-target checks |

Published artifacts:

- `UPSSizer-Windows-x64` — 86,812,866 bytes; executable, `.lnk`, documentation, build/verification scripts, and build verification evidence;
- `UPSSizer-clean-Windows-verification` — 583,778 bytes; clean-VM verification evidence;
- `test-and-smoke-results` — 611,886 bytes; Linux coverage and source smoke output.

In that predecessor run, the packaged Windows smoke test produced `smoke_result.json` with `"status": "PASS"` and `"help_chm_present": true`; the verification script fails the build if the CHM is absent. The native GUI launch test reported `platform_name: "windows"`, `main_window_created: true`, and `visible: true`. Verification recorded Python environment clearing, PATH isolation, shortcut target/icon/working-directory checks, and normal target startup.

**Shortcut scope:** the headless runner cannot reliably activate a `.lnk` through interactive ShellExecute. CI validates the serialized shortcut target, working directory, icon, and arguments, then launches that exact target to confirm normal startup. Native GUI readiness is verified separately with `--gui-launch-test`. Interactive physical-desktop double-click testing remains recommended.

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
py -m PyInstaller --noconfirm --clean build/ups_sizer.spec
.\packaging\create_shortcut.ps1 -Executable .\dist\UPSSizer.exe -ShortcutPath .\UPSSizer.lnk
.\packaging\verify_windows.ps1 -Executable .\dist\UPSSizer.exe -ShortcutPath .\UPSSizer.lnk -OutputDirectory .\windows-verification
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
