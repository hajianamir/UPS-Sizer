# UPS Sizer — incomplete prototype, not for engineering use

This repository is an unfinished prototype. It now has a limited GUI, an application entry point and tests, but no packaged executable or complete verified manufacturer catalog data. It must not be used to size, select, install, or certify UPS or battery systems.

## Critical open engineering issues

- The simple energy-based capacity calculation is not the complete IEEE 485 duty-cycle method. The duty-cycle implementation now calculates governing sections using explicitly supplied manufacturer Kt factors; those factors and the temperature correction must be independently verified. The simplified energy estimate does not establish runtime.
- Temperature values labeled as IEEE tables are unverified; manufacturer- and chemistry-specific data must be checked against applicable standards. IEEE 485 is for lead-acid, not a general sizing standard for lithium or Ni-Cd.
- Catalog records and default values have not been verified against datasheets. Do not use them for procurement or engineering.
- Peukert approximation, voltage windows, battery charge assumptions, ventilation, rectifier harmonics, redundancy, plots, and reports need independent engineering review and verification against manufacturer specifications. Pulse THDi is an assumed value, not a guarantee.
- The report builder does not currently embed the SLD even though it accepts a path.
- A small battery-engineering regression suite exists; the rest of the application remains unverified.

## Deployment status

No Windows executable or shortcut has been built; no Windows or clean-machine testing was performed. PyInstaller builds are platform-specific and a Windows build and clean Windows test environment are required.

Useful research starting points (not a substitute for the actual standards and manufacturer data):
- https://web.engr.oregonstate.edu/~webbky/ESE471_files/Section%206%20Battery%20Sizing.pdf — section-by-section and discharge factor explanation.
- https://github.com/pyinstaller/pyinstaller — PyInstaller is not a cross-compiler.

## Engineering work started

The duty-cycle calculation accepts constant-current periods and explicit manufacturer capacity factors (Kt = rated Ah / discharge A) for every cumulative period duration. It calculates current increments, each section, and the maximum section, then applies supplied corrections. It rejects missing factors instead of guessing. It does not select a battery, convert constant-power duty profiles, validate end-voltage, or demonstrate standards compliance. Factor units are hours and temperatures must use a suitable manufacturer-provided factor.

The Peukert calculation uses the constant-current equation to derive capacity at a specified discharge duration. It remains an approximation, especially for short UPS discharge times.

Run regression tests from the project root with `python -m pytest`.

## Additional engineering progress

`core/discharge.py` sizes a constant-power string against an explicitly supplied, exact manufacturer table row, checks both end-of-discharge and maximum charging string voltages against user-supplied inverter limits, and reports assumptions. Correction factors used on power are screening assumptions requiring manufacturer approval. No interpolation is performed and no end-of-life runtime is guaranteed.

Output kVA current and input power-factor handling were corrected; undersized frame selection now fails rather than silently returning the largest frame. A redundancy overload window is not inferred from generic topology. Ventilation current is no longer guessed from Ah, and its preliminary arithmetic is not labeled a compliant design. Reference information and gaps are documented in `research/engineering_notes.md`.

## Latest engineering progress

A partial, source-linked datasheet extract contains CSB HR1234W, GS Yuasa SWL750, EnerSys 12HX1000F-FR and Panasonic LC-P127R2P. These are not full catalogs. The new Pydantic-validated loader preserves the reference temperature and source revision; the Panasonic entry has no extracted power table and therefore cannot be used for constant-power sizing. Archived datasheets may no longer describe currently available products. Existing legacy catalog files are unverified and raise a warning when loaded.

The preliminary energy estimate now requires an explicitly supplied manufacturer temperature factor instead of applying the unverified table. Dual-bus screening accounts for uneven load sharing and records transfer capability as unknown without evidence. Transfer timing, device ratings and protection coordination are still not verified.

## DC protection and recharge screening

`core/protection.py` compares supplied, installation-specific DC device voltage,
continuous current, interrupting and equipment SCCR ratings with supplied system
values. It records minimum-fault clearing, pole/polarity suitability, and
selectivity as unknown unless supported by evidence. A screened result is not a
design approval; fault contributions, current/time curves, conductor thermal
withstand, installation rules and product listings require a qualified engineer.

`core/recharge.py` computes an optimistic charge-time lower bound after
simultaneous DC loads and charge-current limits; it reports actual time as
unknown without matching manufacturer evidence. `core/charger.py` is an older,
simplified estimate and must not be mistaken for vendor data. The two screening
modules are not yet integrated into the GUI or reports.

## Manufacturer UPS operating-point screening

`core/performance.py` compares continuous operating and overload conditions
against explicitly supplied, source-identified product data. It does not
interpolate or extrapolate and rejects unmatched steady-state load points or
unconfirmed conditions. Harmonic compliance remains a site-level study; an
input THDi figure is not itself an IEEE 519 compliance verdict. Data in tests
is synthetic and does not represent a vendor product.

Discharge and charge plots now require supplied voltage/time points and a
source, rather than fabricating voltage traces from autonomy. A plotted
requirement marker does not verify that runtime is achieved. The legacy
simulated efficiency and pulse charts remain illustrative and are not product
ratings. Topology alone no longer yields an overload capability. Configuration
validation requires an explicit DC window and blocks post-failure operation
above continuous rating; it does not yet incorporate the product overload
screen. These performance modules remain unintegrated with the GUI and reports.

## GUI prototype status

A PySide6 prototype integrates the sourced, constant-power screening for exact
available datasheet points, a conceptual diagram, PDF/Excel/CSV export, themes,
and project save/load. It does not implement the complete requested feature
set. Diagram is conceptual and its topology is not validated for wiring.
The packaged Windows executable and shortcut have not been built or tested.
`packaging/ups_sizer.spec` is an unverified Windows build specification.
