# UPS Sizer

**Preliminary engineering screen — not for installation, procurement, protection settings, or certification.**

UPS Sizer is a local PySide6 desktop application for exploring UPS/battery configurations, documenting assumptions, and exporting reviewable calculations. It integrates:

- constant-power, duty-cycle, and battery engineering screens;
- VRLA, lithium, and Ni-Cd screening defaults with explicit overrides;
- C8/C10/C20 catalog capacity selection and an independent Peukert runtime check;
- source-linked, curated battery catalogs plus user-imported JSON catalogs;
- conceptual SLD generation with uniwire, built-in SVG fallback, and optional Graphviz;
- discharge, charge, efficiency, runtime, Peukert, THDi, and redundancy plots;
- PDF, Excel, BOM CSV, and deterministic `.upsproj` save/load;
- portable/per-user data directories, light/dark themes, and a packaged smoke-test entry point.

The software identifies blocking conditions and engineering review items. A successful calculation is **not** evidence of product compatibility, code compliance, fault protection, ventilation adequacy, or installed autonomy.

## Run from source

Python 3.11 or later is required. Use a virtual environment:

```bash
python -m venv .venv
. .venv/bin/activate          # Windows: .venv\Scripts\activate
python -m pip install --upgrade pip
python -m pip install -e .
python -m ups_sizer
```

The PySide6 GUI requires the normal Qt runtime libraries for the host platform. On a minimal Linux installation, install your distribution's Qt/EGL/GL/XKB and D-Bus runtime dependencies. CI uses Ubuntu and Windows with the required system packages. `resvg-py` supplies a bundled native SVG rasterizer; Graphviz is optional and only enables the DOT SLD fallback.

First launch shows a disclaimer. To run the same GUI, engine, diagram, report, and project round-trip path without a person at the screen:

```bash
python -m ups_sizer --smoke-test --output-dir smoke-output
```

A successful run writes `smoke_result.json` with `"status": "PASS"`, the selected battery configuration, runtime estimates, environment versions, and artifact sizes. The source command alone does not test Windows installation, shortcut creation, or clean-machine behavior; the GitHub Actions workflow performs those checks on Windows runners.

## Calculation model

The integrated engine screens the requested load, UPS frame/module count, battery string, charger, ventilation, redundancy, and estimated runtime. Battery capacity selection uses an energy/Peukert estimate with C8 → C10 → C20 catalog preference, then increases parallel strings until an independent runtime cross-check satisfies the requested autonomy. Series blocks are constrained by the inverter DC window.

Duty-cycle periods use explicitly supplied manufacturer Kt factors. IEEE 485 is a lead-acid reference, not a general lithium or Ni-Cd standard. Temperature factors and voltage limits must be appropriate for the selected battery and UPS.

The engine reports assumptions and warnings, including:

- bundled chemistry limits require manufacturer confirmation;
- VRLA temperature screening uses a documented Panasonic LC-P/LC-X basis and can be overridden;
- Peukert/energy sizing is an approximation, not a runtime guarantee;
- the 1.2C/I charger result is a simplified screen, not a verified recharge time;
- ventilation uses a preliminary IEC 62485-2 screening basis and is not a room design;
- `N` provides no redundant survival after a module failure;
- pulse THDi is an assumed screening value, not an IEEE 519 compliance verdict.

Detailed calculations and warnings appear in the GUI and are included in exports. See [research/engineering_notes.md](research/engineering_notes.md) for formulas, limitations, and sources.

## Catalogs and engineering data

`ups_sizer/catalogs/` contains curated CSB, GS Yuasa, EnerSys, and Panasonic records with source references and revisions. They are **not complete manufacturer databases**. Some referenced products may be legacy or discontinued, and every record must be checked against the current datasheet before procurement. `engineering_templates.json` contains clearly labeled non-manufacturer templates.

Use the GUI catalog controls to filter models and import a user JSON catalog. Custom records are persisted through the project file and portable/per-user data directory. Imported data does not become manufacturer-approved data merely because the application accepts it.

## Reports and diagrams

- PDF includes inputs, results, warnings, auditable equations, the SLD, and available curves.
- Excel provides structured inputs, calculations, and catalog context.
- BOM CSV is a screening list, not a purchasing specification.
- SLD output is conceptual only. Static/maintenance bypass, DC protection, conductor sizing, grounding, ratings, and selectivity require engineering design.
- `.upsproj` files store validated inputs, selected models, custom models, results, diagram, and metadata as deterministic JSON.

## Tests

```bash
python -m pip install -e ".[dev]"
QT_QPA_PLATFORM=offscreen python -m pytest
```

The test suite covers battery engineering, power/redundancy, catalog validation, charts, SLD rendering, exports/projects, packaging configuration, and GUI workflows. Core coverage is configured with a 90% gate. The latest Linux verification passed **133 tests** with **94.03% calculation-module coverage**. A nonfatal Matplotlib figure-retention warning appears in the GUI export test; close figures after use to avoid unnecessary memory growth. A NumPy ABI warning may appear if a plotting/binary dependency was built against NumPy 1.x; treat that as a dependency compatibility issue and pin a supported NumPy 1.x line or rebuild the affected dependency against NumPy 2 before release.

## Windows package

**`pip install` does not create `UPSSizer.exe`.** It only installs the Python package and command-line entry points. The executable is created in a separate PyInstaller build step and is written to `dist\UPSSizer.exe`.

The `Scripts ... is not on PATH` warnings are harmless. The build commands below use `py -m pip` and `py -m PyInstaller`, so they do not depend on that directory being on `PATH`.

PyInstaller is platform-specific and cannot produce a Windows executable from Linux. The repository's GitHub Actions workflow builds and verifies the executable on Windows.

Successful CI run: https://github.com/hajianamir/UPS-Sizer/actions/runs/48370832287

That run completed all three jobs successfully:

- `test`: Linux tests, coverage, and source smoke test;
- `windows-build`: Windows tests, one-file windowed build, packaged smoke test, native Windows GUI readiness, and shortcut verification;
- `windows-clean-vm`: fresh `windows-2022` runner, artifact-only download, no checkout or Python setup, empty dedicated `PATH`, and repeated packaged/GUI/shortcut-target verification.

Published artifacts:

- `UPSSizer-Windows-x64` — executable, shortcut, documentation, verification scripts, and build verification evidence;
- `UPSSizer-clean-Windows-verification` — clean-VM verification evidence;
- `test-and-smoke-results` — Linux coverage and source smoke output.

The headless runner cannot reliably activate a `.lnk` through interactive ShellExecute. CI therefore validates the shortcut's serialized target, working directory, icon, and arguments, then launches that exact target to confirm normal startup. Native GUI readiness is verified separately through the application's `--gui-launch-test` mode.

The one-file windowed executable writes user data to `%LOCALAPPDATA%\UPS Sizer` by default. For portable operation, place an empty `data` directory beside the executable. The verification script checks the packaged smoke test, native GUI/main-window readiness, shortcut properties/target startup, and operation with a PATH that excludes Python.

### Easiest local build

From the repository root in PowerShell:

```powershell
.\packaging\build_windows.ps1
```

This installs the package plus test/packaging dependencies, runs PyInstaller, and prints the full path to `dist\UPSSizer.exe`. To also create and verify the shortcut:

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
py -m PyInstaller --noconfirm --clean build/ups_sizer.spec
```

After a successful build, run:

```powershell
.\dist\UPSSizer.exe
```

Optional shortcut and verification:

```powershell
.\packaging\create_shortcut.ps1 -Executable .\dist\UPSSizer.exe -ShortcutPath .\UPSSizer.lnk
.\packaging\verify_windows.ps1 -Executable .\dist\UPSSizer.exe -ShortcutPath .\UPSSizer.lnk -OutputDirectory .\windows-verification
```

CI workflow: `.github/workflows/windows-build.yml`. Build specifications: `packaging/ups_sizer.spec` and the legacy `build/ups_sizer.spec`.

## Required professional review

Before any real installation, a qualified engineer must verify manufacturer operating points, battery duty/end-of-life performance, DC voltage and current limits, fault current and interrupting/SCCR ratings, protection coordination, conductor thermal withstand, recharge profiles, ventilation, gassing, overload/transfer behavior, harmonics, grounding, environmental ratings, and applicable local codes. Refer to the actual standards and current manufacturer documentation rather than relying solely on the cited research links.

See [CONFIRMATION_MANIFEST.md](CONFIRMATION_MANIFEST.md) for the implementation and verification record.
