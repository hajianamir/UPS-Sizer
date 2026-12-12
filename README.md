# Phylax

**Preliminary engineering screen — not for installation, procurement, protection settings, or certification.**

Phylax is a local PySide6 desktop application for exploring UPS/battery configurations, documenting assumptions, and exporting reviewable calculations. A left-navigation shell hosts ten screening modules — **UPS Sizing** (the accepted engine, embedded unchanged), **Diesel Generator**, **Battery Charger DC**, **Solar PV**, **Motor**, **Cable**, **Transformer**, **ATS**, **Capacitor Bank**, and **Harmonic & Filter Sizing** — with per-module PDF/Excel reports and one app-level `.phylax` workspace file. It integrates:

- cable ampacity, derating, AC/DC voltage-drop and optional motor-start terminal-voltage screening;
- transformer connected/operating demand, growth, environmental derating, harmonic K-factor and fault-level screening;
- ATS current-frame and generic upstream-device-dependent WCR screening;
- capacitor-bank PF correction, resonance/detuning and operating-limit screening;
- harmonic-filter component sizing, reduced-order frequency scan, and estimated THDv/TDD;
- motor application load, rating, starting method and torque-speed screening;
- diesel generator screening from running load, largest-motor starting kVA, ISO 8528 / NEC application classes, altitude/temperature derating, fuel estimates, and a starting-voltage-dip screen;
- DC battery charger screening with the IEEE 946 `I = K·C/H + Lc` equation, NEMA standard-current snap, and AC input power/current checks;
- off-grid solar screening with design-month peak sun hours, an itemized loss budget, array/battery/inverter sizing, and a daily energy balance;
- requirements-led UPS frame/module sizing from protected load, autonomy, growth, redundancy and duty;
- evidence-backed UPS product ranking with exact manufacturer operating and overload points;
- concise quick help and a formula-based engineering reference packaged as Microsoft CHM;
- aggregate startup/inrush events checked against UPS overload and battery high-rate/energy limits;
- constant-power, duty-cycle, and battery engineering screens (autonomy demand remains based on the original protected load);
- VRLA, lithium, and Ni-Cd screening defaults with explicit overrides;
- C8/C10/C20 catalog capacity selection and an independent Peukert runtime check;
- source-linked, curated battery catalogs plus user-imported JSON catalogs;
- conceptual SLD generation with uniwire, built-in SVG fallback, and optional Graphviz;
- discharge, charge, efficiency, runtime, Peukert, THDi, redundancy, and startup/inrush plots;
- PDF, Excel, BOM CSV, and deterministic `.upsproj` save/load;
- portable/per-user data directories, light/dark themes, and a packaged smoke-test entry point.

The software identifies blocking conditions and engineering review items. A successful calculation is **not** evidence of product compatibility, code compliance, fault protection, ventilation adequacy, or installed autonomy.

## Download options (Windows)

The `windows-build` pipeline is configured to publish two channels built from the **same** verified binary:

- **Portable folder** (`Phylax-Windows-x64` artifact): unzip and run `Phylax.exe` — no installation, no admin rights, no network. Ships the executable, the compiled help container, the desktop-verification scripts, and the verification evidence.
- **Installer** (`Phylax-Setup` artifact): `Phylax-Setup.exe` is a thin Inno Setup 6 wrapper around the same portable output — it runs no second build and installs no Python, drivers, or runtimes. Supports per-machine (admin) and per-user installs, silent mode (`/VERYSILENT /SUPPRESSMSGBOXES /NORESTART`), in-place upgrades (one Add/Remove Programs entry), and prompts on uninstall whether to keep your projects and settings.

The workflow is configured to verify both channels on a clean Windows VM before publishing. This checkout’s newly extended ten-module build still requires a fresh Windows workflow run before its artifacts can be claimed as verified. See [CONFIRMATION_MANIFEST.md](CONFIRMATION_MANIFEST.md) for the current branch’s exact evidence and limitations.

## Run from source

Python 3.11 or later is required. Use a virtual environment:

```bash
python -m venv .venv
. .venv/bin/activate          # Windows: .venv\Scripts\activate
python -m pip install --upgrade pip
python -m pip install -e .
python -m phylax
```

The PySide6 GUI requires the normal Qt runtime libraries for the host platform. On a minimal Linux installation, install your distribution's Qt/EGL/GL/XKB and D-Bus runtime dependencies. CI uses Ubuntu and Windows with the required system packages. `resvg-py` supplies a bundled native SVG rasterizer; Graphviz is optional and only enables the DOT SLD fallback.

First launch shows a disclaimer. To run the same GUI, engine, diagram, report, and project round-trip path without a person at the screen:

```bash
python -m phylax --smoke-test --output-dir smoke-output
```

A successful run writes `smoke_result.json` with `"status": "PASS"`, the selected battery configuration, runtime estimates, environment versions, and artifact sizes. The source command alone does not test Windows installation, shortcut creation, or clean-machine behavior; the GitHub Actions workflow performs those checks on Windows runners.

## Calculation model

The UPS workflow asks for the protected load, required backup time and engineering requirements, then derives the UPS frame/module count. The user is not asked to choose the UPS size. The mathematical screen applies growth, peak duty, kVA/kW limits, redundancy, IEC 62040-3 requirements, topology/isolation, environment, DC-window compatibility and explicit ranking rules. With no product catalog it returns a clearly labeled frame screen. With imported source-identified products it ranks only candidates that satisfy every requirement using exact manufacturer operating and overload points; missing evidence remains unknown and makes a product ineligible.

The battery engine sizes the battery string, charger, ventilation and estimated runtime from the original protected load and requested autonomy. Battery capacity selection uses an energy/Peukert estimate with C8 → C10 → C20 catalog preference, then increases parallel strings until an independent runtime cross-check satisfies the requested autonomy. Series blocks are constrained by the inverter DC window. UPS growth and redundancy do not silently alter autonomy demand.

Each explicit startup/inrush event is then screened separately. Aggregate UPS-output current and startup PF derive transient kVA/kW. Every transient must fit surviving continuous ratings or have exact manufacturer overload evidence, including a published kW overload percentage when kW exceeds its continuous rating. Battery screening calculates DC current at end-discharge voltage, current rate per string, standalone startup energy and an approximate internal-resistance voltage sag. The larger of autonomy-method Ah and standalone startup-energy Ah is selected. Exact manufacturer discharge-current rows at the event duration and cutoff can increase the parallel-string count; missing high-rate data remains unknown. Long startup can govern capacity, while short inrush often affects current/protection checks without materially changing autonomy Ah. Use the IEEE 485 duty-cycle profile when startup overlaps a time-sequenced autonomy load profile.

Duty-cycle periods use explicitly supplied manufacturer Kt factors. IEEE 485 is a lead-acid reference, not a general lithium or Ni-Cd standard. Temperature factors and voltage limits must be appropriate for the selected battery and UPS.

The engine reports assumptions and warnings, including:

- bundled chemistry limits require manufacturer confirmation;
- VRLA temperature screening uses a documented Panasonic LC-P/LC-X basis and can be overridden;
- Peukert/energy sizing is an approximation, not a runtime guarantee;
- the 1.2C/I charger result is a simplified screen, not a verified recharge time;
- ventilation uses a preliminary IEC 62485-2 screening basis and is not a room design;
- `N` provides no redundant survival after a module failure;
- pulse THDi is an assumed screening value, not an IEEE 519 compliance verdict;
- aggregate inrush current does not model harmonics, unbalance, reverse power flow, protection selectivity or short-circuit withstand;
- unknown battery high-rate discharge capability and missing UPS overload input current/PF/efficiency remain explicit evidence gaps.

Detailed calculations and warnings appear in the GUI and are included in exports. See [research/engineering_notes.md](research/engineering_notes.md) for formulas, limitations, and sources.

## Catalogs and engineering data

`phylax/catalogs/` contains curated CSB, GS Yuasa, EnerSys, and Panasonic records with source references and revisions. They are **not complete manufacturer databases**. Some referenced products may be legacy or discontinued, and every record must be checked against the current datasheet before procurement. `engineering_templates.json` contains clearly labeled non-manufacturer templates.

Use the GUI catalog controls to filter models and import a user JSON catalog. Custom records are persisted through the project file and portable/per-user data directory. Imported data does not become manufacturer-approved data merely because the application accepts it.

UPS products are intentionally not bundled. Use **UPS products → Import UPS product JSON** to load source-identified manufacturer records. The required schema and evidence rules are documented in [docs/ups-product-catalog.md](docs/ups-product-catalog.md). The application never interpolates efficiency/THDi or assumes overload capability; exact published points are required.

`phylax/catalogs/screening/` holds the generator, PV panel/inverter/battery, and irradiation screening catalogs. They are **clearly labeled generic templates and illustrative values, not manufacturer datasheets or site measurements**. Every selection must be verified against the real datasheet and site solar data before procurement. The DC charger module reuses the UPS battery catalog above for chemistry/Ah selection.

## Engineering help (CHM)

The **Help** menu (or `F1`), the **Engineering help** button, and per-module **Module help** buttons open the in-app offline HTML reference and deep-link to the selected module topic. The five added modules have new offline HTML help pages. The existing compiled Microsoft CHM remains byte-identical to preserve the frozen help baseline; its contents do not yet include these new pages and must be rebuilt and verified on Windows before release. Opening help never fails silently: the app falls back through the available CHM/HTML launchers and reports the outcome. Start with **Quick help** for the workflow, governing-result guide, input checklist and formula card. Detailed UPS and battery topics explain each parameter's physical meaning, sizing effect, formulas, evidence requirements and standards limitations, including startup/inrush calculations and their limits.

To rebuild the CHM on Windows with HTML Help Workshop or Free Pascal:

```powershell
.\packaging\build_help.ps1
```

The dedicated `Build CHM engineering help` GitHub Actions workflow compiles and validates the CHM container. The CHM and HTML sources are bundled by the PyInstaller specifications. Besides the UPS/battery reference, the help covers the suite overview and the generator, charger, and solar module parameters.

## Physical-desktop verification

Headless CI verifies the packaged shortcut's serialized properties, launches its exact target, and creates a visible main window on the native Windows plugin, but a real double-click and a real help display need a physical desktop. The portable folder ships `manual_desktop_verification.ps1` for exactly that: run it on a Windows machine, double-click `Phylax.lnk` and open **Engineering help** when prompted, and it records automated process checks plus your confirmations as `desktop_verification.json`:

```powershell
.\manual_desktop_verification.ps1 -PortableDir . -OutputDirectory .\desktop-evidence
```

CI runs the same script with `-NonInteractive`, which attempts the shortcut activation and CHM display programmatically and records `PASS` or an honest environment `SKIP`. The resulting JSON is published in the workflow step summary and kept in the release artifacts.

## Reports and diagrams

- PDF includes inputs, requirements-based UPS selection, per-event transient/inrush results, battery results, warnings, auditable equations, the SLD, and available curves.
- Excel provides structured inputs, calculations, UPS selection/candidates, UPS transient duty, inrush/startup battery checks, and catalog context.
- Each new module exports its own PDF (summary, block diagram, calculations, BOM, warnings, inputs) and Excel workbook (Summary, Inputs, Calculations, BOM, Warnings, plus a Monthly irradiation sheet for solar). Exports are blocked until the module calculation passes its validation gate.
- BOM CSV is a screening list, not a purchasing specification.
- SLD/block-diagram output is conceptual only. Static/maintenance bypass, DC protection, conductor sizing, grounding, ratings, and selectivity require engineering design.
- `.upsproj` files store validated inputs, selected models, custom models, results, diagram, and metadata as deterministic JSON.
- `.phylax` workspace files store the validated inputs of all ten modules (plus UPS custom-battery models) as deterministic JSON; use the shell toolbar to save/load them.

## Tests

```bash
python -m pip install -e ".[dev]"
QT_QPA_PLATFORM=offscreen python -m pytest
```

The test suite covers requirements-led UPS selection, startup/inrush conversion and evidence checks, battery high-rate/energy/voltage screens, battery engineering, power/redundancy, catalog validation, charts, SLD rendering, exports/projects, CHM quick help and reference sources, packaging configuration, and GUI workflows. It also pins the accepted UPS module byte-identical plus a golden acceptance scenario, and covers the generator/charger/solar engines, module reports, workspace round-trip, and shell navigation. Core coverage is configured with a 90% gate. A nonfatal Matplotlib figure-retention warning can appear in GUI tests; close figures after use to avoid unnecessary memory growth. A NumPy ABI warning can appear if a plotting/binary dependency was built against NumPy 1.x; treat that as a dependency compatibility issue and pin a supported NumPy 1.x line or rebuild the affected dependency against NumPy 2 before release. The current ten-module branch’s test selection, known frozen-help registration conflict and unverified Windows/GUI checks are recorded in `CONFIRMATION_MANIFEST.md`; do not infer a full-suite or release pass from the historical platform records below.

## Windows package

**`pip install` does not create `Phylax.exe`.** It only installs the Python package and command-line entry points. The executable is created in a separate PyInstaller build step and is written to `dist\Phylax.exe`.

The `Scripts ... is not on PATH` warnings are harmless. The build commands below use `py -m pip` and `py -m PyInstaller`, so they do not depend on that directory being on `PATH`.

PyInstaller is platform-specific and cannot produce a Windows executable from Linux. The repository's GitHub Actions workflow builds and verifies the executable on Windows.

Historical successful CI run (prior four-module platform, 266 tests; not evidence for the current ten-module extension): https://github.com/hajianamir/UPS-Sizer/actions/runs/48510459962

That run completed all three jobs successfully:

- `test`: Linux tests, coverage, and source smoke test;
- `windows-build`: Windows tests, one-file windowed build, packaged smoke test, native Windows GUI readiness, and shortcut verification;
- `windows-clean-vm`: fresh `windows-2022` runner, artifact-only download, no checkout or Python setup, empty dedicated `PATH`, and repeated packaged/GUI/shortcut-target verification.

Published artifacts:

- `Phylax-Windows-x64` (87,315,922 bytes) — executable, shortcut, documentation, verification scripts, and build verification evidence;
- `Phylax-clean-Windows-verification` (956,265 bytes) — clean-VM verification evidence;
- `test-and-smoke-results` (991,839 bytes) — Linux coverage and source smoke output.

The headless runner cannot reliably activate a `.lnk` through interactive ShellExecute. CI therefore validates the shortcut's serialized target, working directory, icon, and arguments, then launches that exact target to confirm normal startup. Native GUI readiness is verified separately through the application's `--gui-launch-test` mode.

The one-file windowed executable writes user data to `%LOCALAPPDATA%\Phylax` by default. For portable operation, place an empty `data` directory beside the executable. The verification script checks the packaged smoke test, native GUI/main-window readiness, shortcut properties/target startup, and operation with a PATH that excludes Python.

### Easiest local build

From the repository root in PowerShell:

```powershell
.\packaging\build_windows.ps1
```

This installs the package plus test/packaging dependencies, runs PyInstaller, and prints the full path to `dist\Phylax.exe`. To also create and verify the shortcut:

```powershell
.\packaging\build_windows.ps1 -CreateShortcut -Verify
```

If dependencies are already installed, skip the install step:

```powershell
.\packaging\build_windows.ps1 -SkipInstall
```

If PowerShell blocks script execution, either use the manual commands below or run:

```powershell
powershell -ExecutionPolicy Bypass -File .\packaging\build_windows.ps1
```

### Manual build

The equivalent commands are:

```powershell
py -m pip install --no-warn-script-location -e ".[dev,packaging]"
py -m PyInstaller --noconfirm --clean build/phylax.spec
```

After a successful build, run:

```powershell
.\dist\Phylax.exe
```

Optional shortcut and verification:

```powershell
.\packaging\create_shortcut.ps1 -Executable .\dist\Phylax.exe -ShortcutPath .\Phylax.lnk
.\packaging\verify_windows.ps1 -Executable .\dist\Phylax.exe -ShortcutPath .\Phylax.lnk -OutputDirectory .\windows-verification
```

CI workflow: `.github/workflows/windows-build.yml`. Build specifications: `packaging/phylax.spec` and the legacy `build/phylax.spec`.

## Required professional review

Before any real installation, a qualified engineer must verify manufacturer operating points, battery duty/end-of-life performance, DC voltage and current limits, fault current and interrupting/SCCR ratings, protection coordination, conductor thermal withstand, recharge profiles, ventilation, gassing, overload/transfer behavior, harmonics, grounding, environmental ratings, and applicable local codes. Refer to the actual standards and current manufacturer documentation rather than relying solely on the cited research links.

See [CONFIRMATION_MANIFEST.md](CONFIRMATION_MANIFEST.md) for the implementation and verification record.
