# Engineering notes, assumptions, and sources

Status: **preliminary screening only**. No claim of compliance, product approval, installed autonomy, protection coordination, or ventilation design.

## 1. Scope and professional responsibility

The application is an engineering review aid. It produces repeatable arithmetic, assumptions, warnings, and exportable evidence; it does not replace current manufacturer data, licensed standards, site measurements, protection studies, or a qualified engineer.

The curated catalogs are manual transcriptions, not complete or independently certified manufacturer databases. Some products may be discontinued. Confirm availability, revision, terminals, dimensions, mass, voltage, capacity, power tables, charge limits, and installation instructions before procurement.

## 2. Battery sizing and runtime

The integrated sizing path screens a constant-power load against an energy/Peukert capacity estimate. For input active power `P_out`, inverter efficiency `η`, design margin, aging and temperature corrections, usable depth of discharge, and nominal string voltage, it computes:

```text
P_dc = P_out / η
C_linear = P_dc × t × k_age × k_temp × margin / (V_string × DOD)
Peukert fraction = (t / H)^((k − 1) / k)
C_energy = C_linear / Peukert fraction
```

The catalog search prefers C10, then C20, then C8 capacity ratings. Series blocks must satisfy both the minimum DC voltage at end of discharge and the maximum charge voltage within the user-supplied inverter window. Parallel strings are increased until the independent modeled runtime cross-check meets the requested autonomy. Runtime search is capped at 10,000 hours. `N` redundancy is allowed but explicitly warns that a single module failure is an outage.

Peukert is an approximation, particularly at short UPS discharge durations and at rates outside the fitted data. High-rate manufacturer constant-power tables are preferable. Exact linear Ah scaling with autonomy is not physically valid once rate effects apply. Plots are modeled estimates, not guarantees.

**IEEE 485 scope:** IEEE 485 is a lead-acid sizing reference. It is not a universal lithium or Ni-Cd method. The duty-cycle implementation uses manufacturer-supplied Kt factors for each cumulative period. Missing factors are rejected rather than guessed. The actual standard and applicable battery data must be reviewed.

Reference starting point (not a substitute for the standard):
- Oregon State University, *Stationary Battery Sizing*, section 6: https://web.engr.oregonstate.edu/~webbky/ESE471_files/Section%206%20Battery%20Sizing.pdf

## 3. Temperature, voltage, and chemistry defaults

Bundled values are chemistry/design screening assumptions:

- Flooded lead-acid, VRLA/GEL, lithium, and Ni-Cd temperature tables are explicitly labeled.
- VRLA/GEL temperature screening uses a documented Panasonic LC-P/LC-X basis. A user override is available.
- End-of-discharge and maximum charge voltages are chemistry defaults unless the selected model/project supplies values.
- IEEE 485 temperature behavior is chemistry- and design-specific. Do not apply a lead-acid table to lithium or Ni-Cd without manufacturer support.
- Ambient temperature alone does not establish battery-room or enclosure thermal behavior.

A reviewer must verify temperature correction, end voltage, maximum charge voltage, depth of discharge, aging allowance, and lifecycle conditions for the exact battery and UPS pairing.

## 4. UPS power, efficiency, redundancy, and harmonics

The engine computes output current, input current, losses, annual energy loss, and inverter DC power using explicit power-factor and efficiency assumptions. Input current includes efficiency. These are screens unless backed by product operating-point evidence.

Module/frame selection and redundancy are arithmetic screens. Topology alone does not prove:

- an overload window or transfer duration;
- seamless static transfer;
- independent dual-bus behavior under uneven load sharing;
- availability during maintenance bypass;
- fault isolation or common-mode failures.

`N` means no redundant UPS capacity. `N+1`/`N+N` survival is assessed only after rounded-up capacity and the stated load-sharing assumptions. Product/module evidence and system architecture are required before making an availability claim.

Pulse THDi values are assumed screening values. An estimated THDi is not an IEEE 519 compliance verdict. Harmonic compliance requires the applicable edition, system loading, PCC/point-of-common-coupling conditions, source impedance, utility requirements, and a site study.

Useful context:
- Eaton synchronization and independent-output discussion: https://www.eaton.com/gb/en-gb/products/backup-power-ups-surge-it-power-distribution/3-phase-ups-accessories/eaton-synchronization-options.html

## 5. Startup/inrush and transient screening

Each startup event is entered as aggregate UPS-output current, duration and startup power factor. The entry is the total line current at the UPS output during the event — starting plus already-running load — not a per-motor nameplate current. For three-phase output the line current is used; for single-phase output the total current. The engine derives transient demand as:

```text
S_inrush = √3 × V_output × I_aggregate / 1000        (three-phase, kVA)
S_inrush = V_output × I_aggregate / 1000              (single-phase, kVA)
P_inrush = S_inrush × PF_startup                      (kW)
```

The UPS requirements model screens continuous design load, the entered peak duty and every derived inrush duty. The governing transient is the highest-kVA duty and is reported with its source (continuous, peak or inrush). Module sizing and the mathematical frame screen are kVA-led, but product eligibility checks every event independently against both kVA and kW. A transient that exceeds surviving continuous kVA or kW requires an exact manufacturer overload point at the required percentage whose duration covers the event; no interpolation or extrapolation is used. When required kW exceeds surviving continuous kW, the overload point must also publish `load_kw_percent` covering the required kW — a kVA-only point does not establish an independent kW overload envelope. Overload input current, input power factor and efficiency are never inferred; where they are unavailable the input-current screen is explicitly unknown.

Battery autonomy demand still uses the original protected load: UPS growth and redundancy do not alter it. Each inrush event is additionally screened as a separate standalone battery duty at end-discharge string voltage:

```text
P_DC = P_inrush × 1000 / η_inverter
I_DC = P_DC / V_string,end ;  C-rate = I_DC,per-string / installed Ah per string
E_start = P_DC × t / 3600 ;  C_start = E_start × correction / (V_string × DOD)
ΔV ≈ I_DC,per-string × N_series × R_block
```

The larger of autonomy-method Ah and standalone startup-energy Ah is selected, and the capacity increment is reported. The DC current is an average (real-power) value — the battery supplies real power while DC-link capacitors absorb the ripple — so at startup PF below 0.8 the screen warns that peak/ripple current substantially exceeds the average and must be verified separately. Exact manufacturer discharge-current rows at the event duration and cutoff voltage can increase the parallel-string count; missing high-rate data remains an explicit unknown. The ohmic voltage sag is an approximation from catalog per-block internal resistance only; it is not a transient electrochemical model. A startup that overlaps a defined autonomy sequence must be represented in the IEEE 485 duty-cycle profile so time ordering is not double-counted.

The aggregate-current model does not represent harmonics during starting, phase unbalance, reverse power flow, protection selectivity, short-circuit withstand, or BMS/contactor current limits. Short inrush typically affects UPS overload and battery high-rate/voltage-sag checks without materially changing autonomy Ah; long startup energy can govern capacity.

## 6. Charger and recharge screening

`core/charger.py` screens whether the available charger current can satisfy the simple recharge current requirement, including C10/10 arithmetic. Its `1.2 × C / I` value is explicitly an optimistic screening estimate. Actual recharge time is longer and depends on taper, voltage limits, temperature, simultaneous DC load, charger control, battery age, and manufacturer instructions.

The application does not infer a verified recharge-in-time guarantee. Actual recharge remains unknown without matching manufacturer profiles. The simplified result must not be presented as vendor performance.

Reference:
- Exide, VRLA operating instructions: https://www.exidegroup.com/eu/en/document/operating-instructions-vrla-batteries

## 7. Ventilation and gassing

The preliminary IEC 62485-2 screen uses:

```text
Q = 0.05 × n × I_gas × C_rt × 10^-3
A = 28 × Q
```

where the bundled I_gas basis is 8 mA/Ah for boost/equalize and the gas-volume factor is 1.095. The user can override gassing current and supply room volume. Float current cannot be inferred reliably from Ah alone.

This is not a ventilation design. Verify manufacturer gassing current, charger fault case, gas composition, room geometry, inlet/outlet locations, airflow paths, fan controls, enclosure concentration, temperature, fire/code requirements, and local regulations. Applicable EN IEC 62485-2 requirements and professional design remain mandatory.

## 8. DC protection and equipment suitability

The application does not approve a DC protection scheme. A qualified study must establish:

- available battery short-circuit current and time profile;
- DC voltage, polarity, number of poles, and interrupting rating;
- equipment SCCR and device/application listing;
- minimum fault clearing and selectivity;
- conductor thermal withstand and installation method;
- isolation, grounding/bonding, arc-fault controls, and maintenance provisions.

AC-focused sources may explain general rating principles but do not justify a DC product rating or stationary battery code interpretation.

Reference:
- Eaton circuit-protection rating guidance (AC-focused general principles): https://www.eaton.com/content/dam/eaton/products/electrical-circuit-protection/fuses/technical-literature/bus-ele-an-10079-data-centers.pdf

## 9. Curated catalog extracts

Catalog entries retain source URL and revision metadata. They are review fixtures and starting points, not complete verified databases.

- CSB HR1234W constant-power fixture at 25 °C and 1.67 V/cell: 206 W/block at 15 minutes, 119 W/block at 30 minutes, 68.9 W/block at 60 minutes. Treat per-block and per-cell units carefully.
  - https://csb-battery.com/wp-content/uploads/2024/07/CSB-Datasheet-HR1234W-%E2%80%93-053124.pdf
- GS Yuasa SWL750:
  - https://www.yuasa.co.uk/yuasa/datasheet/index/sku/SWL750/
- EnerSys DataSafe HX 12HX1000F-FR:
  - https://www.enersys.com/48e252/globalassets/documents/product-documentation/datasafe/hx/amer/datasafe_hx_range_summary_am-12hx1000f-rs-aa_0920.pdf
  - EnerSys UPS constant-power sizing context: https://www.enersys.com/493c0d/globalassets/documents/product-documentation/datasafe/npx/emea/us-np-am-003-0111.pdf
- Panasonic LC-P127R2P:
  - https://api.pim.na.industrial.panasonic.com/file_stream/main/fileversion/3551

`phylax/catalogs/engineering_templates.json` contains explicitly non-manufacturer templates. User imports are preserved as user data and must not be relabeled as manufacturer-approved.

## 10. Diagrams, reports, and packaging

SLDs are conceptual single-line drawings. They do not establish wiring, conductor size, protection settings, grounding, maintenance-bypass arrangement, DC isolation, device ratings, or code compliance. The default renderer is uniwire; a built-in SVG and optional Graphviz DOT fallback are provided. `resvg-py` rasterizes physical SVG dimensions after normalizing root units because resvg-py 0.5 rejects uniwire's millimetre root size.

Reports include inputs, results, warnings, auditable calculations, the SLD, and available curves. Excel/BOM exports are screening artifacts, not purchase specifications. `.upsproj` uses deterministic JSON and stores validated inputs, models, custom data, results, diagram, and metadata.

PyInstaller cannot cross-compile Windows binaries from Linux. The GitHub Actions Windows jobs build the executable and verify packaged smoke behavior, native GUI readiness, shortcut properties/target startup, and a fresh `windows-2022` artifact-only run with Python isolated from `PATH`. Successful run: https://github.com/hajianamir/UPS-Sizer/actions/runs/48495795298. See `packaging/phylax.spec`, `packaging/create_shortcut.ps1`, and `packaging/verify_windows.ps1`.

The headless runner cannot reliably activate a `.lnk` through interactive ShellExecute. Shortcut verification therefore validates the serialized target, working directory, icon, and arguments, then launches that exact target to confirm normal startup. Native GUI readiness is verified separately with `--gui-launch-test`.

## 11. Generator, charger, and solar screening modules

The navigation shell adds three screening modules beside the accepted UPS engine. The UPS engine, GUI, help, catalogs, and tests are pinned byte-for-byte in `tests/ups_frozen_baseline.json`; the 2026-12-10 calculation audit (section 11.5) intentionally re-pinned them, and the golden acceptance scenario (3-phase 400 V, 200 kVA, 1 h autonomy, EnerSys DataSafe 12HX400, transformer-based, 18-pulse → 38s × 12p, 63.08 min runtime, 1 × 200 kVA frame screen) now also pins the frame kW rating, kW loadings, governing capacity, and disclosure count.

### 11.1 Diesel generator (`core/generator/`)

Screening chain: running kVA → diversity → future margin (usual band 10–20%) → altitude/temperature derating → engine-kW cross-check (kW ÷ 0.8 genset PF) → maximum of the continuous checks → sequential motor-starting steps (largest first, each step = preferred base load + starting kVA of the motors being started) → transient dip screen with iterative upsizing → next standard frame rating. Starting kVA is no longer added to running load.

```text
S_start = multiple × √3 × V × FLC / 1000        (default multiple 6× FLC)
altitude factor = 1 − 3.5%/1000 ft × altitude    (screening default; verify with manufacturer)
temperature factor = 1 − 2%/°C above 40 °C       (screening default; verify with manufacturer)
dip% = 100 × S_start / (S_start + S_rated / X"d) (X"d default 0.15 pu screening value)
```

Raceway/starting-method model: each motor declares a starting method (DOL, soft-starter, or VFD bypass), an apparent-power starting multiple, and a target sequential step; multiple motors per step are allowed (the largest total governs). Application classes encode NEC 700 (10 s transfer, 15% dip screen), NEC 701 (60 s, 20%), NEC 702 (design transfer, 20%), a selectable ISO 8528 rating class (ESP, PRP, LTP, COP) with duty-cycle behavior checks (hour caps, average-load fraction, PRP 10% overload energy), and a standby continuous-loading band (prints a caution below 30% for wet-stacking and blocks above 100%). Fuel figures are generic screening values: diesel uses a part-load curve L/h = rated kW × 0.025 + load kW × 0.26 (flat-SFC override available), and the tank screen targets 133% of the full-rated-load burn for the entered class hours (NFPA 110 main-tank rule) using the 70%-of-rated conservative point. Transient recovery, step-load acceptance, governor/AVR stability, harmonics, altitude/temperature/humidity behavior, and NFPA 110 installation/testing requirements are not proven by this screen.

### 11.2 DC battery charger (`core/charger_dc/`)

IEEE 946 / IEEE 485 charger-current equation with NEMA standard-current snap-up:

```text
I_charger = (K × C / H) + Lc        K = 1.15 VRLA/GEL industry value (IEEE 946 lead-acid basis 1.1), Ni-Cd 1.4 per IEEE 946/1115, Li-ion 1.05 flagged screening assumption
P_ac = Vdc × I_selected / η          η typically 0.85–0.90
```

Industry frame-rating ladder 6/12/16/20/25/30/40/50/75/100/125/150/200 A, then 50/100 A steps (NEMA PE 5 governs construction, not current ratings — the application no longer claims a NEMA rating series). The theoretical recharge time `K×C/(I_selected − Lc)` is checked against the required recharge input and the optional downtime window; a window violation blocks report export. Recharge input is screened to the usual 8–24 h band, the charger-to-battery ratio to ≤ 4:1, and the theoretical time is explicitly labeled a no-taper lower bound. Three-phase AC input is preferred (lower ripple, smaller filtering); single-phase is allowed with an explicit note. Battery chemistry/Ah selection reuses the UPS battery catalog, but the Ah field remains editable and is what the engine sizes from. Charge profile (float/equalize/temperature compensation), current limits, protection, and battery-manufacturer approval are not established here.

### 11.3 Off-grid solar PV (`core/solar/`)

Design-month energy-balance screen with an itemized loss budget:

```text
PV_Wp    = E_daily / (PSH_design × η_system)      η_system = soiling × mismatch × wiring × controller × battery round-trip × inverter × AC wiring
N_panels = ceil(PV_Wp / panel_Wp)
C_Ah     = E_daily × autonomy / (V_sys × DOD × η_inv × η_wire)
```

Daily energy comes from a Wh/day entry or a load schedule. The design month defaults to the worst PSH month; choosing another month records the shortfall risk. Panel/inverter/battery catalogs are generic screening templates and city PSH rows are illustrative values — the real datasheets and site solar data (PVGIS, NASA POWER, measurements) are mandatory before design. Off-grid string/MPPT design, protection, mounting/wind structure, shading, soiling, degradation, and dispatch strategy are not designed here.

An on-grid mode sizes a self-consumption array from annual kWh targets: `E_year = P_kWp × PSH_annual × PR` (performance ratio, usual band 0.70–0.90) with a floor-area cap, automatic smallest grid inverter at or above kWp/1.30 DC/AC, an MPPT string window check with temperature-corrected Voc/Vmp bounds (record-low and record-high inputs), NEC 690 / IEC 62548 continuous-current screens on the source and inverter circuits, and self-consumption/feed-in economics with a simple payback screen. Interconnection approval, metering, export control, and tariff verification remain utility work.

### 11.4 Shell, workspace, and reports

`gui/shell.py` embeds the frozen `MainWindow` as the UPS page and adds the three module pages behind a four-item navigation tree with per-module state retention, a shared light/dark theme setting, and a first-run platform welcome. `core/workspace.py` stores all four validated input sets in one deterministic `.phylax` JSON document. Each module exports a PDF (summary, block diagram, calculations, BOM, warnings, inputs) and an Excel workbook; per-module validation gates block export on unresolved violations (dip limit, downtime window, energy balance, inverter rating). Block diagrams are conceptual screening drawings rendered with bundled DejaVu fonts so report images carry text on any host.

### 11.5 Calculation audit, 2026-12-10 (before/after record)

Authorized (`unfreeze=fix`): the frozen UPS engine, GUI, help, catalogs, and tests were intentionally changed and re-pinned. Every numeric change below was reproduced before (worktree at `7c19ac5`) and after (branch tip) with the same inputs.

UPS frame screen (`core/ups_sizing.py`, `core/sizing.py` demand pass-through, GUI inputs, report rows): the screen was kVA-only, so a 10 kVA/unity-PF load passed a 10 kVA frame whose 9 kW rating the 10 kW load exceeded. The screen now checks both kVA and kW against the site-derated demand, names the governing capacity, applies altitude/temperature derating to the demand (1%/100 m above 1000 m, 1.5%/°C above 40 °C, combined floor 0.50), flags leading-PF loads, and reports the generic 125%/10 min + 150%/1 min overload envelope as a screen against the governing transient. Acceptance scenario A is unchanged in selection and battery (200 kVA frame, 38s × 12p, 63.079 min, 8 curves) and gains the 180 kW frame rating, kW loadings, governing capacity "kW", one disclosure warning (12 → 13), and three audit rows (19 → 22 calculations).

Battery screens (GUI + report disclosures): the duty-cycle warning now states section currents are nominal-voltage derived; the Peukert report row states the 0.05–1.10 clamped fraction. No numeric change.

Generator (`core/generator/`, page, catalog): continuous sizing changed from additive-plus-largest-motor `(150 + 249.4) × 1.15 = 459.3 kVA` to max-of-checks plus sequential steps with dip upsizing; the smoke scenario now reports continuous nameplate 172.5 kVA, dip-driven upsizing to the 250 kVA frame (worst step 357.9 kVA, 17.68% dip vs the 20% NEC 702 screen), and part-load fuel 36.2 L/h (200 × 0.025 + 120 × 0.26). New: multi-motor steps with starting methods, ISO 8528 rating-class duty checks, genset-PF engine-kW cross-check, standby loading band with wet-stack caution, flat-SFC override, and the NFPA 110 133% tank rule. Acceptance B moves 500 → 400 kVA (dip upsizing from max-of-checks), with PRP lock, tank, and multi-motor GUI cases added.

Charger (`core/charger_dc/`, page, reports, validation): VRLA K factor corrected 1.1 → 1.15 (industry value; IEEE 946 lead-acid basis 1.1 disclosed), Ni-Cd corrected 1.2 → 1.4 (IEEE 946/1115); the snap series is now an industry frame ladder (NEMA PE 5 claim removed). The smoke scenario moves 37.5 → 38.75 A calculated, 50 → 40 A frame; theoretical recharge time 5.5 → 7.67 h (no-taper lower bound, labeled). New screens: 8–24 h recharge band, ≤ 4:1 charger-to-battery ratio, taper warning.

Solar: off-grid path bit-identical (6 panels, 2400 Wp, 4s × 4p battery, +691 Wh/day surplus). On-grid mode added (see 11.3). Panel catalog gained honest temperature coefficients (−0.27%/°C Voc, −0.35%/°C Pmax) used by the string window.

Help: generator, charger, UPS (frame-screen article), solar (on-grid articles), battery (screen disclosures), quick-help card, standards (ISO 8528, NFPA 110, IEEE 946/1115, NEC 690), suite (module table + CHM unblock), contents/index maps, and help pins rewritten for the corrected methods; the CHM is rebuilt by CI.

GUI bug fixed during the audit: the module-page numeric helper set the spin-box value before its decimal precision, so the 3-decimal diesel no-load default 0.025 was stored as 0.03 (20% fuel error on the GUI path only; the engine default was always 0.025). `gui/pages/base.py` now sets precision first, with a regression test.

### 11.6 Verification-audit disposition, 2026-12-11 (findings F-1–F-11)

An independent line-by-line audit (`CALCULATION_VERIFICATION.md`, branch
`arena/4047e47a-ups-sizer`, audited commit `985185b`) re-derived every formula
and parameter against IEEE 485-2020, IEEE 519-2022, IEC 62040-3, IEC 62485-2,
IEEE 946, ISO 8528, NEC 700/701/702, NFPA 110 and the bundled catalogs. Each
finding was re-verified against this branch's post-2026-12-10 code (which had
already superseded the audited generator/charger/UPS methods) and dispositioned
as follows. Note the audit's §2.8/§2.9 "verified correct" labels describe the
pre-2026-12-10 charger/generator code; the 2026-12-10 corrections (§11.5) stand.

- **F-1 (fixed):** off-grid array now covers inverter + AC wiring losses
  (`eta_system` gains both factors with loss-budget rows). Required array rises
  8.55% at defaults; acceptance F still selects 6 panels but surplus falls
  +691 → +6 Wh/day; acceptance G moves 8 → 9 panels. Battery round-trip stays
  array-side only (stored vs produced energy), documented in code.
- **F-2 (fixed):** `_runtime_at_load` no longer multiplies usable DC Wh by
  inverter efficiency a second time (the `efficiency` parameter is removed).
  Scenario A: 12 → 11 strings (1001 Ah), runtime 63.079 → 62.821 min, and the
  escalation warning disappears (12 warnings). Invariant test asserts
  usable-Wh = P_dc × t exactly.
- **F-3 (fixed):** removed the LC-P12200BP constant-power rows (A-column copy at
  ~1/10 value) and, found by the new tripwire, the CSB HR1221W row (per-cell
  21 W stored as W/block, 1/6 value). Catalog notes record both removals with
  dates. New tests: every discharge row must imply 8–125% of rated Ah, plus a
  cross-row I×V envelope where both row types exist; auto sizing for the
  worked case returns to the energy/Peukert path (≤3 strings, was 15).
- **F-4 (fixed):** `per_module_normal_load_pct` = `normal_load_pct` (was
  `100/total`). Latent field, no consumers.
- **F-5 (fixed):** lead-acid ambient ≥ 30 °C now warns (life halves per +10 K,
  no hot-side credit); VRLA warning discloses linear interpolation between the
  −15/0/25 °C anchors and the 5–20 °C verification band; code comment records
  the mixed quantity definitions (remaining-capacity reciprocals vs IEEE 485
  duty-cycle factors). No curve points invented.
- **F-6 (already addressed, pinned):** out-of-Table-2 PCC voltages already
  warned in the engine and were already scoped in help; added a test pin and
  one help sentence stating current screens above 69 kV report unevaluated.
- **F-7 (fixed):** single-phase rectifier DC bus uses the full-bridge mean
  0.9003 (was √2 peak); 230 V 1-ph suggested bus 324.3 → 207.1 V.
  Informational (string suggestion) only.
- **F-8 (physics judgment, warning added):** the audit suggested a kVA basis
  for battery DC current; that would overstate the battery's *average* current
  by 1/PF (the battery supplies real power; DC-link capacitors absorb ripple),
  so the kW-based average stands as correct for energy/C-rate. Added the
  missing protection: startup PF < 0.8 now warns that peak/ripple current
  substantially exceeds the average screen, plus a §5 sentence on the basis.
- **F-9 (fixed):** conceptual charge curve starts at min(nominal, 0.97×float)
  and runs bulk → one absorption hold → float with no post-absorption
  re-equalize excursion.
- **F-10 (fixed):** removed the `- 0.0` artifact; the C/I ideal floor is
  labeled (no efficiency, taper, or DC load) and the report's 1.2C/I +
  unknown-actual pairing is documented as deliberate.
- **F-11 (fixed, adapted to the frame ladder):** charger results carry a
  frame snap-up margin row with a >25% warning (e.g. 601 → 800 A notes +33%),
  and a downtime window shorter than H says so instead of blaming the battery.
- **Register NOTEs:** corrected the C10→C20→C8 preference doc (§2, was
  documented C8-first); the C10/10-from-C20 charger check stays (conservative
  direction); out-of-table temperature still raises with the manufacturer-factor
  guidance (correct conservative behavior).

## 12. Suite rename, help, and desktop verification

Phylax 2.0.0 renames the former UPS Sizer suite (application, `Phylax.exe`, settings/data directories, `.phylax` workspaces, `PHYLAX_*` environment variables, help files). The UPS engineering module keeps its name and behavior; the rename commit was diff-audited (branding/import/path changes only, plus dual-format project/workspace loaders) and the UPS frozen baseline regenerated. Pre-rename `.upsproj` and `.powersizer` files still open; new files save under the Phylax format names.

The CHM/HTML help adds a suite overview and generator, charger, and solar parameter topics, registered in the help project, contents, and index and covered by `tests/test_module_help.py`. The help workflow recompiles and commits the CHM on every help change.

Physical-desktop behavior is verified in two layers. CI proves the packaged shortcut's serialized target/working-directory/icon, launches the exact target, creates a visible main window on the native Windows plugin, and attempts shortcut activation plus CHM display non-interactively with the outcome recorded per step. `packaging/manual_desktop_verification.ps1` additionally guides a human through a real double-click and a real help display on physical hardware and records the confirmations as `desktop_verification.json`. A physical-desktop spot check remains recommended practice for each release.

## 13. Verification status

Latest local Linux verification (branch `arena/1c02b80e-ups-sizer`, 2026-12-10):

- **265 tests passed** (202 accepted UPS tests plus 63 generator/charger/solar/report/workspace/shell/frozen-regression tests);
- new calculation-module coverage **91.36%**, above the 90% gate; UPS files byte-identical and golden scenario A green;
- source smoke test **PASS** across all four modules (generator 500 kVA, charger 50 A, solar 6 panels, `.phylax` round-trip of all four sections);
- module diagram PNGs verified with bundled-font text rendering; UPS smoke artifacts unchanged;
- Windows packaging/CI verification: see the Confirmation Manifest extension section.

Previous local Linux verification (branch `arena/bea8d9c8-ups-sizer`, 2026-12-10):

- **202 tests passed**, covering requirements-led UPS selection, startup/inrush conversion and evidence checks, battery high-rate/energy/voltage screens, CHM help sources and GUI workflows;
- **94.01% calculation-module coverage**, above the 90% gate;
- GUI tests passed offscreen (sandbox Qt runtime shims; CI installs normal system Qt libraries);
- source smoke test **PASS**: one 180 A / 0.2 s / PF 0.25 startup event exercised through calculation, inrush curve, PDF/Excel/BOM, SLD and project round-trip; `smoke_result.json` records `help_chm_present: true`, governing transient source `inrush`, 124.708 kVA / 89.0 A / 0.494 h⁻¹ maxima, and eight curve PNGs;
- a local NumPy ABI warning was traced to dependency compatibility and remains a release follow-up (pin NumPy <2 or rebuild the affected binary dependency);
- a nonfatal Matplotlib figure-retention warning remains a GUI export-test cleanup follow-up;
- the committed `Phylax_Help.chm` predates the new quick-help/inrush topics and is recompiled by the `Build CHM engineering help` workflow on push;
- Windows packaging run 48495795298 passed Linux tests/coverage/smoke, Windows tests/build, packaged smoke/native GUI/shortcut-target checks, and the fresh Windows clean-VM job on the branch tip;
- the source application remains subject to the engineering limitations above.

Not yet performed:

- interactive desktop double-click testing of the `.lnk` on a physical Windows desktop (headless CI validates shortcut properties and target startup);
- interactive CHM display on a physical Windows desktop (CI validates compilation/container integrity; the GUI test validates the native launch path);
- independent verification of complete manufacturer catalogs;
- independent engineering/code review.

### 2026-12-10 — Help launch fix, deeper exe verification, GUI modernization

- Help opening was fragile and undiscoverable (one buried button, bare `os.startfile`, silent failures). New `phylax/gui/help_viewer.py` resolves the container across bundle/portable/source locations and falls back through `.chm` association → `hh.exe` (topic deep links) → HTML sources → visible error. The shell gained File/View/Help menus (`F1`, per-module topics, About); module pages gained header Help buttons.
- Compiled-exe verification now proves the CHM archive entry + `ITSF` signature inside `dist/Phylax.exe`, navigates all four modules in the native GUI launch test, toggles/restores the theme, and resolves the bundled help from inside the packaged app; `verify_windows.ps1` fails the build on any regression.
- Interface modernized: Fusion style + Segoe UI baseline, rewritten light/dark design systems (menus, toolbar, nav pills, cards, focus states), icon toolbar with help entry, module markers, page headers with primary Calculate, single shell status bar. UPS engine, catalogs, help sources, and all accepted GUI behaviors are byte-identical except the deliberate skin touch (`main_window.py` icons/help delegation + both `.qss` themes); the frozen baseline was regenerated for that deliberate set and every accepted test still passes unchanged.

### 2026-12-10 — Full GUI modernization + dual-channel packaging (portable + Inno installer)

- New token-driven visual system in `phylax/gui/theme/` (tokens, QPalette builder, QSS generator, fonts, runtime manager). The committed `light.qss`/`dark.qss` are generated artifacts (`scripts/regen_qss.py`); `tests/test_theme_tokens.py` pins WCAG AA contrast for every text/component pair and fails on generator drift.
- 15 PS* components (`phylax/gui/widgets/ps_*.py`) subclass stock Qt widgets, so `isinstance`/keyboard/`QAccessible` contracts are inherited; new welcome (module cards), settings (Light/Dark/Auto + reduced motion + startup), and about (version/credits) dialogs. Icons are 25 bundled Lucide SVGs recolored at runtime; Inter (display) + JetBrains Mono (output) ship as variable TTFs with Segoe UI/Consolas fallbacks — no downloads (see LICENSES.md).
- Frozen contracts preserved structurally: `phylax/core/`, `phylax/catalogs/`, `phylax/validation/`, `phylax/diagrams/curves.py`, `phylax/diagrams/sld.py`, and `plot_canvas.py` are byte-identical. Plots are themed by a chrome-only post-pass (`plot_theme.py`, data snapshot-tested); SLD/block-diagram previews are recolored for dark mode by a geometry-preserving string transform (`svg_theme.py`) while exports keep the print-ready light SVG. Reports changed palette hexes only (slate → teal); all frozen report-content tests pass unchanged.
- Deliberate skin touch set (frozen baseline regenerated, all other entries identical): `main_window.py` (Lucide icons, PS* editors, theme-manager delegation, plot/SLD theme hooks — every label, suffix, title, and message string unchanged), both `.qss` themes, `app.ico` (both copies), `pdf_builder.py` (hexes only).
- Packaging: `installer/phylax.iss` (Inno 6, stable AppId, `admin` + `OverridesAllowed=dialog` dual mode, `{auto*}` dirs, uninstall settings-prompt, desktop-icon task, skip-if-silent launch) + `installer/build.ps1` (wraps the already-built portable folder, refuses to rebuild, detects APP_VERSION) + `scripts/sign.ps1` (optional Authenticode). CI builds the installer after portable verification and silently install/upgrade/uninstall-tests it with installed-app smoke parity, single-ARP-entry, and shortcut-target assertions on both the build runner and a clean VM.
- CI hardening lessons from landing the installer stage (each pinned by a test): Inno relative paths resolve against the script dir; `#define` defaults must be `#ifndef`-guarded or they silently overwrite iscc `/D` overrides; PowerShell `&` never waits for GUI-subsystem exes and leaves `$LASTEXITCODE` unset (`packaging/verify_installer.ps1` uses `Start-Process -PassThru` + bounded `WaitForExit`, no unbounded waits); PowerShell has no function hoisting; `/SUPPRESSMSGBOXES` does not suppress `[Code]` `MsgBox` (the uninstall prompt needs an `UninstallSilent()` guard); step logs are not API-readable, so every stage publishes its transcript/log as a failure check run. Full green run 48660337134 (test + windows-build + windows-clean-vm, 2026-12-10); installed exe proven SHA256-identical to the portable exe on both VMs.

### 2026-12-11 — Calculation audit: corrected methods, help, re-pinned baselines

- UPS frame screen now checks kVA **and** kW against site-derated demand, names the governing capacity, applies altitude/temperature derating, flags leading-PF loads, and screens the generic 125%/10 min + 150%/1 min overload envelope; battery duty/Peukert screens carry explicit disclosures. Acceptance scenario A unchanged in selection (200 kVA frame, 38s × 12p, 63.079 min) with new kW/disclosure outputs.
- Generator: max-of-checks continuous sizing, sequential multi-motor steps with starting methods, ISO 8528 rating-class duty checks, genset-PF cross-check, part-load fuel curve, NFPA 110 133% tank rule. Smoke scenario 500 → 250 kVA (dip-driven upsizing, 17.68% dip vs 20% screen).
- Charger: VRLA K 1.15 / Ni-Cd 1.4 per IEEE 946/1115, industry frame ladder, 8–24 h band, 4:1 ratio, no-taper labeling. Smoke scenario 50 → 40 A frame.
- Solar: new on-grid self-consumption mode (yield, MPPT string window, NEC 690 / IEC 62548 screens, payback); off-grid path bit-identical (6 panels).
- Fixed module-page spin-box precision ordering (diesel no-load default 0.025 was stored as 0.03 on the GUI path only).
- Frozen baseline re-pinned for the deliberate audit touch set (16 hashes); justification and before/after record in section 11.5; parity scenarios in `tests/test_numeric_parity.py`; help rewritten and CHM rebuilt by CI.
- Verification: **406 tests passed**, core coverage **92.52%** (≥ 90 gate), 7/7 snapshots unchanged, source smoke **PASS** (250 kVA / 40 A / 6 panels). Windows run 48681285007 FULL SUCCESS (Linux test, Windows build, help-in-exe, desktop evidence, clean-VM dual verification).

### 2026-12-11 — Verification-audit findings F-1–F-11 dispositioned with tests

- All eleven findings re-verified against post-2026-12-10 code and dispositioned in section 11.6: F-1/F-2/F-3 calculation and catalog errors fixed, F-4/F-5/F-7 corrected, F-6 pinned (was already handled), F-8 kept on the correct average-current basis with a new low-PF peak warning, F-9/F-10/F-11 precision fixes.
- The F-3 tripwire caught a second same-class slip the audit missed (CSB HR1221W per-cell row); both rows removed, none invented.
- Verification: **420 tests passed** (14 new), core coverage **92.65%** (≥ 90 gate), snapshots unchanged, source smoke **PASS**. Windows run 48801356008 FULL SUCCESS; CHM rebuilt by CI.

### 2026-12-20 — Five additional electrical screening modules (15-module suite)

Added five new preliminary screening modules following separate Research → Implementation → Verification → Remediation phases:
1. **Conduit / Flexible Conduit Sizing** (`phylax/core/conduit/`, `research/conduit_sizing.md`) — IEC 60364-5-52 / IEC 61386 40% fill, NEC Ch. 9 (53/31/40/60% nipple), AS/NZS 3000 (50/33/40%), 3-cable jamming ratio (2.8–3.2), 360° bend check, flexible EGC warning.
2. **Cable Tray / Ladder Sizing** (`phylax/core/cable_tray/`, `research/cable_tray_sizing.md`) — side-rail flange deduction, 40% multi-layer/solid vs 50% single-layer/control fill, single-layer width check, IEC 61537 (SF=1.7, L/100) / NEMA VE 1 (SF=1.5) SWL span scaling.
3. **Ground Grid Sizing** (`phylax/core/ground_grid/`, `research/ground_grid_sizing.md`) — IEEE Std 80-2013 `C_s`, 50/70 kg tolerable touch/step voltages, decrement factor `D_f`, Eq. 37 conductor sizing with connection caps, Sverak `R_g`, GPR, mesh/step potentials (`K_m`, `K_s`, `K_i`). Corrected ZY Power source discrepancy (`L_C = 355 m`, `L_T = 373 m`, `R_g = 3.63 Ω`).
4. **Protective Device Coordination** (`phylax/core/protection_coordination/`, `research/protection_coordination.md`) — IEC 60255-151 and IEEE C37.112 inverse-time curves, IEEE 242-2001 Table 15-3 CTI matrix, logarithmic full fault-range crossing sweep, recommended minimum upstream TMS.
5. **Busbar Sizing** (`phylax/core/busbar/`, `research/busbar_sizing.md`) — DIN 43671 bare-copper base ratings with parallel/temperature/orientation/enclosure derating, adiabatic short-circuit withstand (`k_tab`/`k_calc`/`conservative`), IEC 60865-1 peak electromagnetic force (`√3/2` for 3φ) and weak-axis bending stress.

Verification (non-GUI Linux sandbox, `pytest -p no:pytest-qt` skipping Qt-importing suites due to missing `libGL.so.1`): **428 passed, 0 failed**, branch coverage **92.83%** on `phylax.core` (`busbar` 100%, `ground_grid` 100%, `conduit` 99%, `cable_tray` 95%, `protection_coordination` 93%). See `research/five_new_modules_verification_report.md`.

