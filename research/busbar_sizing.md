# Research Dossier — Busbar Sizing

**Module key:** `busbar`  
**Status:** Complete — ready for implementation  
**Date:** 2026-12-20  
**Scope disclaimer:** *Preliminary engineering screen – not for installation, procurement, protection settings, or certification.*

---

## 1. Primary Standards & Reference Currency

| Standard | Scope | Currency / Access Note |
|---|---|---|
| **IEC 61439-1** (Cl. 10.9 & 10.10, Table 6) | Low-voltage switchgear and controlgear assemblies — temperature-rise limits, short-circuit withstand ($I_{cw}$, $I_{pk}$), ambient reference 35 °C | Paywalled; open secondary engineering references cited below. |
| **IEC 60865-1:2011** | Short-circuit currents — calculation of effects on rigid/flexible busbar systems (electrodynamic force, bending stress) | Paywalled; open secondary engineering references cited below. |
| **IEC 60909-0** | Peak factor $\kappa$ as a function of $X/R$ ratio | Open formula summary cited below. |
| **DIN 43671 / DIN 43670** | Reference continuous current-carrying capacity of bare rectangular copper (43671) and aluminium (43670) busbars at 35 °C ambient / 65 °C bar (30 K rise) | Publicly tabulated in multiple manufacturer guides cited below. |

---

## 2. Extracted Formulas & Decision Rules

### 2.1 Continuous Current Capacity & Derating

Using tabulated single-bar AC ratings $I_{\text{base}}$ (DIN 43671 at 35 °C ambient, 65 °C bar = 30 K rise, vertical-edge orientation in still air) with parallel-bar factor $k_n$, temperature-rise correction $k_T$, orientation factor $k_o$, and enclosure/ventilation factor $k_e$:

$$I_{\text{derated}} = n_{\text{bars}} \cdot k_n \cdot I_{\text{base}} \cdot k_T \cdot k_o \cdot k_e \quad [\text{A}]$$

- **Temperature correction factor** (relative to $\Delta T_{\text{ref}} = 65 - 35 = 30\text{ K}$):
  $$k_T = \sqrt{\frac{\theta_{\text{max}} - \theta_{\text{amb}}}{30}}$$
  (clamped conservatively at $\le 1.35$ for very low ambient / high allowed temperature rise; note IEC 61439-1 Table 6 caps bolted joints at **70 K** rise and bare copper busbars at **105 K** rise above 35 °C — lowest connected terminal limit governs!).
- **Parallel bars per phase factor** $k_n$ (screening approximation for AC skin/proximity cooling with spacing = bar thickness):
  - 1 bar: `1.00`, 2 bars: `0.85` (1.70×), 3 bars: `0.77` (2.31×), 4 bars: `0.70` (2.80×).
- **Orientation factor** $k_o$: edge/vertical `1.00`, flat/horizontal `0.85`.
- **Enclosure factor** $k_e$: open air `1.00`, ventilated enclosure `0.85`, sealed/IP54+ enclosure `0.75`.
- **Aluminium scaling** (when exact DIN 43670 row not listed): $I_{\text{Al}} \approx 0.78 \cdot I_{\text{Cu}}$ (illustrative screening ratio).

### 2.2 Short-Circuit Thermal Withstand (Adiabatic)

Minimum total physical cross-sectional area per phase (all parallel bars share the fault current):

$$A_{\text{min,sc}} = \frac{I_{\text{sc}} \cdot \sqrt{t_f}}{k} \quad [\text{mm}^2]$$

where $I_{\text{sc}}$ is RMS symmetrical short-circuit current (A), $t_f$ is fault clearing duration (s, valid up to **5 s**; warn if $t_f > 5\text{ s}$).

Adiabatic material constant $k$:

$$k = \sqrt{\frac{Q_c}{\alpha_{20} \cdot \rho_{20}} \ln\!\left(\frac{1 + \alpha_{20} \theta_f}{1 + \alpha_{20} \theta_i}\right)}$$

Standard constants:
- **Copper:** $Q_c = 3.45\times 10^6\ \text{J}/(\text{m}^3\cdot\text{K})$, $\alpha_{20} = 0.00393\ \text{K}^{-1}$, $\rho_{20} = 1.724\times 10^{-8}\ \Omega\cdot\text{m}$ → at $\theta_i = 90\ ^\circ\text{C}, \theta_f = 250\ ^\circ\text{C}$: $k \approx \mathbf{139}$ (commonly tabulated screening value **$k = 143$** for bare copper).
- **Aluminium:** $Q_c = 2.50\times 10^6\ \text{J}/(\text{m}^3\cdot\text{K})$, $\alpha_{20} = 0.00403\ \text{K}^{-1}$, $\rho_{20} = 2.826\times 10^{-8}\ \Omega\cdot\text{m}$ → at $\theta_i = 90\ ^\circ\text{C}, \theta_f = 200\ ^\circ\text{C}$: $k \approx \mathbf{78}$ (and at $\theta_f = 250\ ^\circ\text{C}$: $k \approx \mathbf{91}$).

Also compute adiabatic temperature rise check:

$$\Delta \theta_{\text{sc}} = \frac{I_{\text{sc}}^2 \cdot t_f}{(k \cdot A_{\text{phys}})^2} \cdot (\theta_f - \theta_i) \quad \text{or exact exponential inversion:}$$

$$\theta_{\text{final}} = \frac{(1 + \alpha_{20}\theta_i) \exp\!\left(\dfrac{\alpha_{20}\rho_{20}}{Q_c} \cdot \dfrac{I_{\text{sc}}^2 t_f}{(A_{\text{phys}}\times 10^{-6})^2}\right) - 1}{\alpha_{20}}$$

### 2.3 Peak Short-Circuit Current & Electrodynamic Force (IEC 60909-0 / IEC 60865-1)

Peak factor $\kappa$ from $X/R$ ratio (IEC 60909-0):

$$\kappa = 1.02 + 0.98 \cdot e^{-3 / (X/R)}$$

Peak short-circuit current:

$$i_p = \kappa \cdot \sqrt{2} \cdot I_{\text{sc}} \quad [\text{A}]$$

Electromagnetic force per unit length (with $i_{p,\text{kA}}$ in kA and phase centre-to-centre spacing $a$ in m):
- **Two-phase (line-to-line):**
  $$F'_{2\text{p}} = \frac{\mu_0}{2\pi} \cdot \frac{i_p^2}{a} = 0.2 \cdot \frac{i_{p,\text{kA}}^2}{a} \quad [\text{N/m}]$$
- **Three-phase worst-case main conductor:**
  $$F'_{3\text{p}} = \frac{\sqrt{3}}{2} \cdot F'_{2\text{p}} = 0.1732 \cdot \frac{i_{p,\text{kA}}^2}{a} \quad [\text{N/m}]$$

Total force per support span $l$ (m):

$$F_m = F'_{3\text{p}} \cdot l \quad [\text{N}]$$

### 2.4 Mechanical Bending Stress Screening (IEC 60865-1 Simplified Beam)

For rectangular busbar(s) of width $w$ (mm) and thickness $t$ (mm) standing on edge (force perpendicular to wide face $w$, bending about weak axis):

Section modulus per bar:

$$W_{\text{bar}} = \frac{w \cdot t^2}{6} \quad [\text{mm}^3]$$

For $n_{\text{bars}}$ mechanically clamped/shared bars (conservative screen uses $W_{\text{eff}} = n_{\text{bars}} \cdot W_{\text{bar}}$ assuming uniform load sharing via spacers; note unclamped bars must be braced independently):

$$\sigma_m = \beta \cdot \frac{F_m \cdot l}{8 \cdot W_{\text{eff}}} \quad [\text{N/mm}^2 = \text{MPa}]$$

where $l$ is converted to mm for stress in MPa (or $F_m$ in N, $l$ in m, $W_{\text{eff}}$ in $\text{m}^3$ → Pa).  
$\beta = 1.0$ (single-span simply supported, conservative) or $\beta = 0.73$ (continuous multi-span).

Allowable stress screening ($R_{p0.2}$ yield strength):
- Copper (E-Cu F25 / F30): $R_{p0.2} \approx 200\text{–}250\text{ MPa}$ (default conservative **200 MPa**).
- Aluminium (EN AW-6063 / EC): $R_{p0.2} \approx 110\text{–}160\text{ MPa}$ (default conservative **110 MPa**).
- Note IEC 60865-1 allows $q \cdot R_{p0.2}$ with plasticity factor $q \approx 1.5$ for rectangular bars, so comparing $\sigma_m \le R_{p0.2}$ is **conservative**.

Maximum allowable support span for stress limit $R_{p0.2}$:

$$l_{\max} = \sqrt{\frac{8 \cdot W_{\text{eff}} \cdot R_{p0.2}}{\beta \cdot F'_{3\text{p}}}} \quad [\text{m}]$$

---

## 3. Cross-Check & Source Discrepancies

1. **Adiabatic constant $k = 143$ vs. exact temperature-based $k$:**
   - Source A (ECalPro / Scribd IEC guide) states **$k = 143$** for bare copper.
   - Source B (GetZenQuery) derives $k = 139$ from $\theta_i = 90\ ^\circ\text{C}, \theta_f = 250\ ^\circ\text{C}$.
   - Source C (PayaPress) lists $k = 159$ for normal conditions, $138$ for fire risk, $228$ for bare visible/restricted.
   - **Decision (conservative):** Provide selectable `k_mode` (`iec_143` vs. `calculated`), compute exact physics-based $k_{\text{calc}}$ for audit visibility, and default to `min(143, k_calc)` when initial/final temperatures are entered!

2. **Three-phase factor $\sqrt{3}/2$ vs. $\sqrt{3}$:**
   - PayaPress (citing IEC 60865-1) correctly states the three-phase factor relative to $F'_{2\text{p}} = 0.2 i_p^2 / a$ is **$\sqrt{3}/2 = 0.866$**.
   - GetZenQuery writes $\sqrt{3} \cdot F$ (which is 2× higher, likely confusing RMS vs peak or 2-phase factor).
   - **Decision:** Follow IEC 60865-1 ($\sqrt{3}/2 = 0.866$) for the primary calculation, explicitly document the formula, and keep mechanical bending stress conservative by checking against $R_{p0.2}$ without plasticity credit ($q = 1.0$).

3. **Known-answer verification checks:**
   - DIN 43671 base ratings cross-checked identically between EAE B-Series Guide and ILF Products: `40×5` = 482 A, `60×10` = 985 A, `80×10` = 1240 A, `100×10` = 1490 A, `120×10` = 1740 A.
   - Thermal check: $I_{\text{sc}} = 50\text{ kA}$, $t = 1\text{ s}$, $k = 143$ → $A_{\min} = 50{,}000 / 143 = \mathbf{349.7\text{ mm}^2}$.
   - Force check: $i_p = 100\text{ kA}$, $a = 0.10\text{ m}$ → $F'_{2\text{p}} = 0.2 \times 100^2 / 0.10 = 20{,}000\text{ N/m}$; $F'_{3\text{p}} = 0.866 \times 20{,}000 = \mathbf{17{,}321\text{ N/m}}$.

---

## 4. Assumptions & Limitations

- Tabulated DIN 43671 ampacity values assume bare copper in still indoor air, 35 °C ambient, 65 °C bar temperature. Type-tested assembly ratings under **IEC 61439-1/-2** always supersede generic calculations.
- Resonance / dynamic amplification factor ($V_f$) and insulator cantilever strength are NOT analyzed dynamically — verify with IEC 60865-1 full method or manufacturer type tests.
- Skin/proximity effect AC resistance increase for very thick/multi-bar stacks ($> 2$ bars) is approximated via $k_n$.
- Valid adiabatic duration limit: $t_f \le 5\text{ s}$.
- **Screening only – not for final design.**

---

## 5. References

1. ECalPro, *Busbar Calculator — Current Rating, Temperature Rise, IEC 61439*: https://ecalpro.com/en/calc/busbar
2. Powerfabric, *IEC 61439 Busbar Sizing for LV Switchboards*: https://powerfabric.org/blog/iec-61439-busbar-sizing-for-lv-switchboards-how-to-calculate-thermal-limits-short-circuit-withstand-and-spacing
3. GetZenQuery, *Bus Bar Sizing Calculator*: https://www.getzenquery.com/tools/bus-bar-sizing-calculator/
4. PayaPress, *Busbar Short-Circuit Withstand and Mechanical Strength (IEC 60865-1)*: https://payapress.com/busbar-short-circuit-withstand-and-mechanical-strength/
5. ILF Products, *Copper Busbar Current Rating Chart (DIN 43671)*: https://ilfproducts.co.uk/copper-busbar-current-rating-chart/
6. EAE E-Kabin B-Series Guide, *DIN 43671 Copper Busbar Ratings*: https://techniq.hu/wp-content/uploads/2024/06/EAE-E-Kabin-B-szeria-elosztoszekreny.pdf
7. MEP Calculators, *Busbar Sizing Calculator (CDA / DIN 43671)*: https://mepcalculators.com/calculators/busbar-sizing-calculator/

---

## 6. Standards Audit Addendum (2026-12-20 — Gate G4)

- **Confirmed via four independent DIN 43671 manufacturer catalogs** (`druseidt.de`, `celsamessgerate-spain.com`, `ampacremscheid.de`, `bronmetal.com`): bare-copper AC base ratings (35 °C ambient, 65 °C bar, 30 K rise, vertical edge). **Corrections applied:** `50 × 5 mm` `585 → 583 A`, `160 × 10 mm` `2230 → 2220 A`, `200 × 10 mm` `2700 → 2690 A`.
- **Illustrative, pending licensed verification:** `aluminium` ampacity scale (`0.78`), `k_tab` (`143`/`91`), parallel-bar factors, and yield strengths (`R_p0.2`). Type-tested IEC 61439-1/-2 assembly ratings always govern.

