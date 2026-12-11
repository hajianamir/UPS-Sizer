# Motor Sizing verification follow-up

Date: 2026-12-09. Branch: `arena/a2d4f4ad-ups-sizer`.

## Local checks

- Selected non-GUI regression suite — **138 passed** before the final workspace serialization correction.
- New motor core tests — **18 passed**; motor core coverage **97%**.
- After the workspace correction, workspace + motor core tests — **24 passed** with pytest plugin autoload disabled.
- Ruff on workspace/core workspace tests, `compileall`, `git diff --check`, and source wheel/data inclusion checks passed.
- Frozen SHA-256 baseline — 189 unchanged files, zero mismatches. The three authorized GUI-test edits are excluded from the frozen baseline manifest.
- Local GUI collection remains blocked by missing system `libGL.so.1`; no local GUI runtime pass is claimed.

## CI run 48872036142 (`c72f9e3`)

- Ubuntu full test suite and source GUI smoke test both passed after Motor became a first-class workspace section.
- Windows full test suite passed.
- Windows PyInstaller one-file build, help-resource proof, portable folder assembly, shortcut creation, packaged GUI/smoke verification, and noninteractive desktop evidence step passed.
- Inno Setup compiler installation and installer compilation passed.
- The silent installer verification step did not report a result: the Windows job failed with the runner annotation “The hosted runner lost communication with the server.” The step was still marked in progress when the runner was lost; this is an infrastructure interruption, not a recorded assertion failure or successful install/uninstall test.
- `windows-clean-vm` was skipped because it depends on `windows-build`; no clean-VM result is claimed.
- Attempted to rerun the failed run and dispatch manually; GitHub rejected both (workflow rerun not available; dispatch returned 403).

## Follow-up for repeatability

The installer verifier now bounds each child process at 240 seconds, terminates timed-out process trees, limits condition polling to 90 seconds, and the corresponding CI step has a 30-minute deadline. Its diagnostic publishing step runs for every non-success outcome. This is intended to surface phase-specific failure evidence before the entire Windows job expires; it does not count as verification. A fresh push-triggered workflow run is needed to establish silent install/upgrade/uninstall and clean-VM results.
