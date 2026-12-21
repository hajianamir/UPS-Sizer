# Research Dossier — Conduit / Flexible Conduit Sizing

**Module key:** `conduit`  
**Status:** Complete — ready for implementation  
**Date:** 2026-12-20  
**Scope disclaimer:** *Preliminary engineering screen – not for installation, procurement, protection settings, or certification.*

---

## 1. Primary Standards & Reference Currency

| Standard | Scope | Currency / Access Note |
|---|---|---|
| **IEC 60364-5-52** (Cl. 522.8) | Low-voltage electrical installations — selection and erection of wiring systems, conduit space factor / installation damage prevention | Paywalled; open secondary engineering references cited below. |
| **IEC 61386-1, -21, -22, -23, -24** | Conduit systems for cable management — rigid (-21), pliable (-22), flexible (-23), buried (-24); metric designating sizes & internal diameters | Paywalled; representative dimensions from open secondary sources. Verify exact manufacturer IDs before procurement. |
| **NFPA 70 (NEC) Chapter 9, Tables 1, 2, 4, 5 & Articles 348/350/356** | US raceway fill (53 % / 31 % / 40 %), bend radius ("Other Bends"), 360° max bends between pull points, FMC/LFMC/LFNC rules | Publicly summarized in open educational/engineering guides cited below. |
| **AS/NZS 3000 Appendix C** | Alternative comparison benchmark: 50 % (1 cable), 33 % (2 cables), 40 % (3+ cables) | Referenced via open secondary source for cross-checking. |

---

## 2. Extracted Formulas & Decision Rules

### 2.1 Cable Cross-Sectional Area (Overall Diameter Basis)

For each cable/conductor $i$ (including line, neutral, PE/EGC, and control/auxiliary cables sharing the conduit):

$$A_i = \frac{\pi \cdot OD_i^2}{4} \quad [\text{mm}^2]$$

- $OD_i$: overall external diameter including insulation, inner sheath, bedding, armour, and outer sheath (mm). Valid range: $(0, 500]\text{ mm}$.
- For non-circular (flat/elliptical) cables, the equivalent circular diameter uses the major axis or profile area: $OD_{\text{eq}} = \sqrt{4 A_{\text{profile}} / \pi}$. (NEC Chapter 9 Note 9 uses the major diameter of an elliptical cable as a circle diameter — more conservative.)

Total cable cross-sectional area:

$$A_{\text{total}} = \sum_{i=1}^{N} n_i \cdot A_i \quad [\text{mm}^2]$$

where $N_{\text{total}} = \sum n_i$ is the total number of individual conductors/cables in the conduit.

### 2.2 Conduit Internal Area & Space Factor

$$A_{\text{conduit}} = \frac{\pi \cdot ID^2}{4} \quad [\text{mm}^2]$$

$$\text{Space Factor (\%)} = \frac{A_{\text{total}}}{A_{\text{conduit}}} \times 100\%$$

Minimum required internal diameter for fill limit $F_{\text{fill}}$ (decimal, e.g. $0.40$):

$$ID_{\min} = 2 \sqrt{\frac{A_{\text{total}}}{\pi \cdot F_{\text{fill}}}} \quad [\text{mm}]$$

Selection rule: choose the smallest standard conduit of the requested type with $ID \ge ID_{\min}$ (equivalently $\text{Space Factor} \le F_{\text{fill}} \times 100\%$).

### 2.3 Fill Ratio Limits by Standard Mode

| Mode | 1 cable | 2 cables | 3+ cables | Nipple (≤ 600 mm) |
|---|---:|---:|---:|---:|
| **`iec_60364_40`** (default) | 40 % | 40 % | 40 % | 40 % (conservative) |
| **`nec_ch9`** | 53 % | 31 % | 40 % | 60 % (when `is_nipple=True` and `length_m ≤ 0.60`) |
| **`as_nzs_3000`** | 50 % | 33 % | 40 % | 40 % |

### 2.4 Three-Conductor Jamming Ratio Check

When **exactly 3** conductors of the **same outer diameter** (within ±1 % tolerance) are pulled into a circular conduit:

$$J = \frac{ID}{OD}$$

- Jamming danger zone: $2.8 \le J \le 3.2$.
- When $J \in [2.8, 3.2]$, emit a blocking/high-severity **jamming warning** recommending the next conduit size up (or verifying pull tension and lubrication).
- For mixed sizes or counts $\ne 3$, the jamming ratio is marked not applicable.

### 2.5 Bend Angle & Minimum Bend Radius Checks

- **Maximum cumulative bends between pull points:** $\theta_{\text{total}} \le 360^\circ$ (four 90° quarter-bends; NEC 344.26 / 350.24 / 356.24 / 358.26). If exceeded, emit warning requiring intermediate pull box(es).
- **Flexible conduit / structural joint length estimate** (NEMA bulletin, optional helper when offset/travel is specified):
  - For vertical loop / expansion joint: $L = 8 \cdot TS + 1.57 \cdot A + T/2 + F$ (all in same units, excluding fittings).
- **Practical fill advisory:** For long runs ($> 30\text{ m}$ / $\approx 100\text{ ft}$) or $\theta_{\text{total}} \ge 270^\circ$, warn that target fill should be reduced to 30–35 % to manage pulling tension.
- **Ampacity derating reminder:** Multiple current-carrying conductors inside one conduit require separate thermal/grouping derating (cross-reference Phylax **Cable Sizing** module).
- **Flexible conduit grounding note:** NEC limits FMC/FMT/LFMC in a fault-current path to 6 ft (1.83 m) max unless an equipment grounding conductor is run inside.

---

## 3. Cross-Check & Source Discrepancies

1. **IEC 60364-5-52 flat 40 % vs. no universal percentage:**
   - Source A (ECalPro IEC Conduit Fill guide) states Clause 522.8 applies a flat **40 %** space factor regardless of cable count.
   - Source B (CalculatorsConversion IEC 61386-23 guide) likewise applies **40 %** ($F_{\text{fill}} = 0.40$).
   - Source C (ECalPro NEC mistakes blog) observes that the text of IEC 60364-5-52 leaves exact fill rules to cable manufacturer limits and national annexes (e.g., BS 7671 / AS/NZS 3000 vary by count/bends).
   - **Decision (conservative):** Use **flat 40 %** as the default IEC screening mode, provide explicit **NEC Ch. 9 (53 % / 31 % / 40 %)** and **AS/NZS 3000 (50 % / 33 % / 40 %)** modes, and ALWAYS emit an advisory warning when exactly 2 cables exceed 31 % fill even in IEC mode.

2. **Metric conduit internal diameters (wall thickness variance):**
   - Rigid PVC (light vs. medium vs. heavy duty) and flexible corrugated conduits (IEC 61386-23) have markedly different IDs for the same nominal metric size (e.g. 25 mm nominal: heavy-duty UPVC ≈ 19.9 mm ID vs. medium-duty PVC ≈ 23.4 mm ID vs. flexible ≈ 23.2 mm ID).
   - **Decision (conservative):** Store separate tables in `phylax/catalogs/conduits.json` for `rigid_pvc_iec`, `flexible_iec_61386_23`, `rigid_pvc_heavy_duty`, `emt_nec`, `imc_nec`, `fmc_lfmc_nec`, and default to representative medium/heavy dimensions with an explicit note to confirm manufacturer datasheet ID.

3. **Known-answer verification check:**
   - Example from CalculatorsConversion (IEC 61386-23): $A_{\text{total}} = 108.9\text{ mm}^2$, $F_{\text{fill}} = 0.40 \Rightarrow A_{\text{req}} = 272.25\text{ mm}^2 \Rightarrow ID_{\min} = 2\sqrt{272.25/\pi} = 18.62\text{ mm}$. Size 20 mm ($ID = 18.2\text{ mm}$, $A = 260\text{ mm}^2$) fails; next size 25 mm ($ID = 23.2\text{ mm}$, $A = 422.7\text{ mm}^2$) passes at **25.8 %** fill.
   - Example from NEC Chapter 9: 3× single-core cables of $OD = 8.5\text{ mm}$ ($A_i = 56.75\text{ mm}^2$, $A_{\text{total}} = 170.24\text{ mm}^2$) in 1" EMT ($ID = 26.64\text{ mm}$): $J = 26.64 / 8.5 = 3.13 \in [2.8, 3.2]$ → triggers **jamming warning** despite fill $= 30.5\% < 40\%$.

---

## 4. Assumptions & Limitations

- Circular cables modeled from entered overall OD (not copper conductor cross-section).
- Straight-run fill limits do not compute sidewall bearing pressure or pulling tension (kgf/lbf); verify long/complex pulls with a dedicated cable-pulling calculation.
- Internal diameters in the embedded catalog are **illustrative screening dimensions**; always confirm against the exact manufacturer datasheet and conduit duty class.
- Thermal grouping / ampacity derating is NOT computed in this module — use the **Cable Sizing** module for $I_z$.
- **Screening only – not for final design.**

---

## 5. References

1. ECalPro, *Conduit Fill Calculator — IEC 60364*: https://ecalpro.com/calculators/conduit-fill/iec-60364
2. CalculatorsConversion, *Conduit Accessory Selection Calculator – IEC (IEC 61386-23)*: https://www.calculatorsconversion.com/en/conduit-accessory-selection-calculator-iec/
3. MechCodex, *Conduit Dimensions by Type — EMT, IMC, RMC (NEC Ch. 9 Table 4)*: https://mechcodex.com/reference/conduit-dimensions
4. ScaleSet, *Conduit Fill & Sizing Calculator (AS/NZS 3000)*: https://scaleset.com.au/calculator/conduit-sizing
5. ECalPro, *The Conduit Fill Calculation Everyone Gets Wrong (Jamming Ratio & NEC Ch. 9)*: https://ecalpro.com/blog/conduit-fill-calculation-nec-chapter-9-mistakes
6. NEC Chapter 9 PDF (2017 Edition), Tables 1, 4, FMC/LFNC: https://www.lorisweb.com/CMGT235/DIS26/Chapter%209%20NEC%202017.pdf
7. NEMA Technical Bulletin, *Application of Flexible Conduit for Structural Joints*: https://www.nema.org/docs/default-source/technical-document-library/application-of-flexible-conduit-for-structural-joints.pdf?sfvrsn=1c070ddb_3
8. DesignedWire, *Conduit Fill Calculator — NEC Chapter 9 Complete Guide*: https://designedwire.com/guide/conduit-fill-calculator
9. SparkyReady, *Liquid Tight Conduit: LFMC vs LFNC Rules, Fill and Grounding*: https://www.sparkyready.com/blog/liquidtight-flexible-conduit-350-356

---

## 6. Standards Audit Addendum (2026-12-20 — Gate G4)

- **Confirmed via open NEC Chapter 9 Table 4 summaries** (`wirefillchart.com`, `zing2.app`, `mechcodex.com`, `lorisweb.com`, `conduit.site`, `buildmyowncabin.com`): all 10 EMT sizes (1/2 in–4 in) and all IMC sizes (1/2 in–4 in). **Correction applied:** `4 in` IMC internal diameter updated from `104.34 mm` to **`105.40 mm`** (`4.166 in`).
- **Illustrative, pending licensed verification:** `rigid_pvc_iec`, `rigid_pvc_heavy_duty`, `flexible_iec_61386_23`, and `fmc_lfmc_nec` (paywalled IEC 61386 / vendor-specific wall thicknesses).

