# Motor Sizing verification follow-up

Date: 2026-12-09. Branch: `arena/a2d4f4ad-ups-sizer`.

## Local checks completed

- Installed the project/dev requirements in an isolated `.venv` from the configured package index.
- `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 .venv/bin/pytest -q tests/test_generator.py tests/test_charger_dc.py tests/test_solar.py tests/test_core_edge_cases.py tests/test_battery_engineering.py tests/test_module_reports.py tests/test_motor_sizing.py` — **138 passed**.
- Motor core test coverage (`coverage run --source=phylax.core.motor ... tests/test_motor_sizing.py`) — **97%** across the new motor core; motor module tests all passed.
- Ruff, `compileall`, and `git diff --check` — passed for the new implementation and updated test expectations.
- Wheel build via `pip wheel . --no-deps`; archive inspection confirmed the motor engine, catalog, GUI page and report were included. This only validates Python packaging/data inclusion, not the Windows executable.
- SHA-256 verification — **189** unchanged baseline files, zero mismatches. Three GUI test files were removed from the baseline manifest after the user explicitly authorized updating their stale four-module assertions.

## GUI test execution

- Attempted GUI tests with `QT_QPA_PLATFORM=offscreen`. Collection fails before the application launches because this Linux environment lacks `libGL.so.1` (`PySide6.QtSvgWidgets` import error). The workflow's Ubuntu job installs `libgl1`, but the local environment cannot obtain that OS package from the permitted network hosts.
- Updated only the stale module-count/order assertions, with explicit user authorization: `tests/test_shell.py`, `tests/test_modern_ui.py`, and `tests/test_help_viewer.py`. They now expect the five-module tree/stack, navigation icons, and launch order. GUI runtime confirmation is pending the remote CI run.

## Windows build and clean-VM verification

- This environment has no Windows runner, PowerShell, Wine, Docker/Podman, or Inno Setup compiler, so local Windows portable, Inno Setup, installer-upgrade/uninstall, and clean-VM checks are unavailable.
- The repository workflow `.github/workflows/windows-build.yml` contains Ubuntu tests plus Windows portable build, Inno Setup installer, and clean-VM verification jobs. The branch had no remote ref or workflow run before this follow-up. Per the user's authorization, the active branch will be pushed to trigger that workflow; its results will be recorded here once complete.
