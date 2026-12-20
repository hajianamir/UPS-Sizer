# Additional power-sizing modules: source and model notes

Scope references checked before implementation (2026-12-09):

- IEC 60364-5-52:2009 and AMD1:2024 (wiring systems, current capacity, voltage drop): https://webstore.iec.ch/en/publication/1878 and https://webstore.iec.ch/en/publication/71254
- NEC Article 310 (conductor ampacity), local adopted edition required; official NFPA access is edition/jurisdiction dependent.
- IEC 60076 family (power transformers): https://webstore.iec.ch/en/publication/65962 (example part); IEEE C57.110-2018 (nonsinusoidal transformer capability): https://standards.ieee.org/ieee/C57.110/5948/
- UL 1008 (transfer switch equipment): https://ulstandards.ul.com/access-standards/featured-standards/ . WCR is equipment/OCPD-combination-specific and must be taken from the listed manufacturer.
- IEEE 18 (shunt power capacitors), IEEE 1036 (application), IEC 60831 (self-healing shunt capacitors): https://standards.ieee.org/wp-content/uploads/import/documents/interpretations/18-2002_interp.pdf
- IEEE 519-2022 (harmonic control at PCC): https://standards.ieee.org/about/sasb/sba/may2022/ . Current distortion uses TDD referenced to maximum demand current; limits must be assessed at the PCC.

## Important implementation boundary

Catalog entries marked screening/interpolated/synthetic are not reproductions of IEC/NEC tables or certified manufacturer data. Cable ampacity rows are smooth engineering screening values, transformer/ATS ratings are generic selection lists, and ATS WCR envelopes are not UL 1008 ratings. Harmonic spectra are illustrative. This application performs preliminary design screening, not code compliance, equipment certification, protection coordination, or procurement approval. Validate every selection against the adopted code, the complete standard, site study, and manufacturer literature. IEC tables and UL combination data require exact construction, conductor count, arrangement, device, voltage, and test conditions; do not infer certification from these calculations.

## Equations implemented

- Cable: derated ampacity is tabulated screening current times temperature, grouping, and soil factors; voltage drop uses conductor R/X and AC/DC circuit topology. Inconsistent or missing catalog coverage is reported, never silently promoted to compliant.
- Transformer: demand-weighted kVA plus growth divided by thermal/altitude capacity factors; harmonic K = sum(Ih² h²)/sum(Ih²) including fundamental order 1. Simplified rule-of-thumb derating is configurable and must be confirmed by manufacturer thermal data.
- ATS: rounded-up ampere frame and a generic WCR envelope keyed by frame and upstream device. Actual WCR and short-time coordination must be confirmed for the exact listed product/protection combination.
- Capacitor: Q = P(tan acos PF1 − tan acos PF2); Q scales with V² and f. Parallel resonance h = sqrt(Ssc/Qc), and series detuning tunes at h=1/sqrt(p). IEEE 18 limits are screening thresholds, not normal design targets.
- Harmonic: simplified series-branch impedance scan and current division between source Thevenin impedance and filter branch. Resulting THD/TDD are estimates, not a time-domain/network harmonic study. High-pass sizing is a screening approximation.
