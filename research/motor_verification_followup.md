# Motor Sizing verification follow-up

Date: 2026-12-09. Branch: `arena/a2d4f4ad-ups-sizer`.

## Local checks

- Project/dev dependencies installed in an isolated `.venv`.
- Selected non-GUI regression suite — **138 passed** (generator, charger, solar, core edge cases, battery engineering, module reports and motor engine/report tests).
- New motor core tests — **18 passed**; motor core coverage **97%**.
- Ruff, `compileall`, `git diff --check`, and source wheel/data inclusion checks passed.
- Frozen SHA-256 baseline — 189 unchanged files, zero mismatches. The three explicitly authorized GUI-test updates are excluded from the frozen baseline manifest.
- Local GUI collection remains blocked by missing system `libGL.so.1`; no local GUI runtime pass is claimed.

## Remote GUI/core test run

- Pushed the authorized test expectation updates and ran the repo's Ubuntu test job with Qt system libraries.
- Run `48869160855` executed all 446 tests: **445 passed, 1 failed**. Aggregate core coverage was **93.26%** (above the 90% gate).
- The only failure was `tests/test_help_viewer.py::test_shell_help_menu_lists_topics_and_about`: the expected menu list had not yet included the newly registered `Motor parameters` action. That assertion has now been updated and also checks the motor-topic action. The workflow's original Linux test step did not retain its log, so a diagnostic check-run step has been added to the workflow for subsequent failures.
- Windows build and clean-VM jobs were correctly skipped because the Linux test job failed. No portable executable or installer was produced in that run.

## Windows portable / Inno Setup / clean-VM

The active branch was pushed with user authorization. The workflow contains Windows PyInstaller portable build, Inno Setup compile/install verification and clean-VM checks. These phases have not completed yet because the preceding Linux test failed. A new workflow run is expected after the final GUI expectation fix; results will be added when it completes.
