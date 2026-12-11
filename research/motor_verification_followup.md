# Motor Sizing verification follow-up

Date: 2026-12-09. Branch: `arena/a2d4f4ad-ups-sizer`.

## Local checks

- Workspace + motor core tests — **24 passed** (`tests/test_workspace.py` and `tests/test_motor_sizing.py`, pytest plugin autoload disabled).
- Ruff passed on `phylax/core/workspace.py` and `tests/test_workspace.py`; workflow YAML parsed with the expected installer deadline and clean-VM job; `compileall` and `git diff --check` passed.
- Motor core tests had previously measured **97% coverage**; the earlier selected regression suite had **138 passed**.
- The 189-file frozen SHA-256 baseline had zero mismatches; explicitly authorized GUI test expectation files are excluded from its manifest.
- Local GUI collection cannot run in this Linux sandbox because `libGL.so.1` is absent. GUI test execution and runtime were verified in CI instead.

## Earlier transient CI failure

Run `48872036142` passed Linux tests and smoke, the Windows suite, portable executable/GUI/shortcut verification and installer build. The silent installer step was interrupted when the hosted Windows runner lost communication with GitHub; clean-VM was skipped as a dependent job. This was a runner infrastructure failure, not a recorded test assertion failure. GitHub did not permit rerunning or manual dispatch, so the installer verification was bounded and its diagnostics made unconditional on failure/timeout before triggering a fresh push run.

## Final verification — run `48900492912`

[GitHub Actions run](https://github.com/hajianamir/UPS-Sizer/actions/runs/48900492912) completed successfully. All jobs passed:

- Linux full test suite and source smoke test.
- Windows full test suite, including existing GUI compatibility tests.
- Windows one-file PyInstaller build, compiled help-resource proof, portable-folder assembly, packaged GUI/smoke verification and shortcut checks.
- Inno Setup installer build and silent install/upgrade/icons/uninstall verification on the Windows build runner.
- Separate `windows-2022` clean-VM job: downloaded artifacts without checkout or Python, passed portable executable/GUI verification and passed silent installer install/smoke/uninstall verification.

The verifier now bounds each child process at 240 seconds, terminates timed-out process trees, uses 90-second condition waits and has a 30-minute step deadline so a hang fails with diagnostics instead of consuming the whole Windows job. This bounded path was exercised successfully in both installer verification jobs.
