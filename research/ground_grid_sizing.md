# Research Dossier — Ground Grid Sizing

**Module key:** `ground_grid`  
**Status:** Complete — ready for implementation  
**Date:** 2026-12-20  
**Scope disclaimer:** *Preliminary engineering screen – not for installation, procurement, protection settings, or certification.*

---

## 1. Primary Standards & Reference Currency

| Standard | Scope | Currency / Access Note |
|---|---|---|
| **IEEE Std 80-2013** (and 2000 edition) | Guide for Safety in AC Substation Grounding — tolerable touch/step voltage, surface layer derating, Sverak resistance, conductor thermal sizing, mesh/step voltage | Paywalled; equations and Table 1 constants cross-checked across four independent open engineering sources below. |
| **IEC 61936-1** | Power installations exceeding 1 kV AC — earthing context, minimum burial depth (≥ 0.5 m) | Cross-referenced via secondary summary. |

---

## 2. Extracted Formulas & Decision Rules

### 2.1 Surface Layer Derating Factor (IEEE 80 Cl. 7.4)

If a high-resistivity surface layer (e.g., crushed rock) of thickness $h_s$ (m) and resistivity $\rho_s$ ($\Omega\cdot\text{m}$) is present over soil of resistivity $\rho$ ($\Omega\cdot\text{m}$):

$$C_s = 1 - \frac{0.09 \left(1 - \dfrac{\rho}{\rho_s}\right)}{2 h_s + 0.09}$$

If no protective surface layer is installed ($h_s = 0$ or $\rho_s = \rho$), $C_s = 1.0$.

### 2.2 Tolerable Touch & Step Voltages (IEEE 80 Cl. 8.3)

For shock duration $t_s$ (s) and body weight class ($k_B = 0.116$ for **50 kg**, $k_B = 0.157$ for **70 kg**):

$$E_{\text{touch}} = (1000 + 1.5 \cdot C_s \cdot \rho_s) \cdot \frac{k_B}{\sqrt{t_s}} \quad [\text{V}]$$

$$E_{\text{step}} = (1000 + 6.0 \cdot C_s \cdot \rho_s) \cdot \frac{k_B}{\sqrt{t_s}} \quad [\text{V}]$$

- **50 kg default** ($k_B = 0.116$) is ~26 % lower (more conservative) than 70 kg and is recommended where public access or uncertainty exists.

### 2.3 Decrement Factor & Maximum Grid Current (IEEE 80 Cl. 15)

Subtransient DC time constant:

$$T_a = \frac{X/R}{2 \pi f} \quad [\text{s}]$$

Asymmetry decrement factor over fault duration $t_f$ (s):

$$D_f = \sqrt{1 + \frac{T_a}{t_f}\left(1 - e^{-2 t_f / T_a}\right)}$$

Maximum grid current flowing to remote earth (with fault current division / split factor $S_f \in (0, 1]$ and projection factor $C_p \ge 1.0$):

$$I_g = S_f \cdot I_f \cdot C_p \quad [\text{A}]$$

$$I_G = D_f \cdot I_g \quad [\text{A}]$$

### 2.4 Minimum Conductor Cross-Section (IEEE 80 Eq. 37 / Table 1)

Thermal adiabatic equation (for fault current $I_{f,\text{cond}}$ in **kA** and fault duration $t_c$ in **s**):

$$A_{\text{mm}^2} = I_{f,\text{cond}} \cdot \frac{1}{\sqrt{\left(\dfrac{TCAP \times 10^{-4}}{t_c \cdot \alpha_r \cdot \rho_r}\right) \ln\!\left(\dfrac{K_0 + T_m}{K_0 + T_a}\right)}}$$

Equivalent in kcmil: $A_{\text{kcmil}} = A_{\text{mm}^2} / 0.5067$ ($\approx 1.974 \cdot A_{\text{mm}^2}$).

| Material (IEEE 80 Table 1) | $\alpha_r$ at 20 °C (1/°C) | $K_0$ (°C) | $\rho_r$ at 20 °C ($\mu\Omega\cdot\text{cm}$) | $TCAP$ ($\text{J}/(\text{cm}^3\cdot^\circ\text{C})$) | $T_m$ fusing (°C) |
|---|---:|---:|---:|---:|---:|
| Copper, annealed soft-drawn (100 %) | 0.00393 | 234 | 1.72 | 3.42 | 1083 |
| Copper, commercial hard-drawn (97 %) | 0.00381 | 242 | 1.78 | 3.42 | 1084 |
| Copper-clad steel wire (40 %) | 0.00378 | 245 | 4.40 | 3.85 | 1084 |
| Copper-clad steel wire (30 %) | 0.00378 | 245 | 5.86 | 3.85 | 1084 |
| Aluminium, EC grade (61 %) | 0.00403 | 228 | 2.86 | 2.56 | 657 |
| Stainless steel 304 (2.4 %) | 0.00130 | 749 | 72.00 | 4.03 | 1400 |

Connection maximum temperature limits (overrides fusing $T_m$ when specified):
- Exothermic weld: **1050 °C** (or fusing limit, whichever is lower)
- Crimped / brazed underground: **450 °C**
- Bolted connection: **250 °C** (most conservative)

### 2.5 Preliminary Grid Resistance — Sverak Equation (IEEE 80 Cl. 14.2)

For a rectangular grid of area $A = L_x \cdot L_y$ ($\text{m}^2$), burial depth $h$ (m), conductor spacing $D$ (m):

- Horizontal conductor counts: $n_x = \text{round}(L_x / D) + 1$, $n_y = \text{round}(L_y / D) + 1$
- Total horizontal conductor length: $L_C = n_x L_y + n_y L_x$ (m)
- Total ground rod length: $L_R = n_R \cdot L_r$ (m)
- Total buried length: $L_T = L_C + L_R$ (m)

$$R_g = \rho \left[\frac{1}{L_T} + \frac{1}{\sqrt{20 A}}\left(1 + \frac{1}{1 + h \sqrt{20 / A}}\right)\right] \quad [\Omega]$$

Ground Potential Rise:

$$GPR = I_G \cdot R_g \quad [\text{V}]$$

Note: IEEE 80 states that if $GPR \le E_{\text{touch}}$, the grid satisfies touch voltage automatically without needing mesh voltage analysis (still report $E_m$ and $E_s$ for transparency).

### 2.6 Mesh & Step Voltages (IEEE 80 Cl. 16.5)

For a rectangular grid with perimeter $L_p = 2(L_x + L_y)$:
- $n_a = 2 L_C / L_p$
- $n_b = \sqrt{L_p / (4 \sqrt{A})}$ ($= 1$ for square grid)
- $n_c = 1$, $n_d = 1$ (exact for rectangular grids per IEEE 80 Cl. 16.5.1)
- $n = n_a \cdot n_b \cdot n_c \cdot n_d$
- $K_h = \sqrt{1 + h / 1.0}$
- $K_{ii} = 1.0$ if perimeter/corner rods are present ($n_R > 0$), else $1 / (2 n)^{2/n}$
- $K_i = 0.644 + 0.148 \cdot n$

Mesh spacing factor $K_m$ (with conductor diameter $d$ in metres):

$$K_m = \frac{1}{2\pi}\left[\ln\!\left(\frac{D^2}{16 h d} + \frac{(D + 2h)^2}{8 D d} - \frac{h}{4 d}\right) + \frac{K_{ii}}{K_h} \ln\!\left(\frac{8}{\pi (2 n - 1)}\right)\right]$$

Step spacing factor $K_s$:

$$K_s = \frac{1}{\pi}\left[\frac{1}{2h} + \frac{1}{D + h} + \frac{1}{D}\left(1 - 0.5^{n - 2}\right)\right]$$

Effective buried lengths:
- If rods along perimeter/corners ($n_R > 0$):
  $$L_M = L_C + \left[1.55 + 1.22 \frac{L_r}{\sqrt{L_x^2 + L_y^2}}\right] L_R$$
- If no rods ($n_R = 0$): $L_M = L_C$
- Step effective length: $L_S = 0.75 L_C + 0.85 L_R$

Calculated worst-case mesh and step voltages:

$$E_m = \frac{\rho \cdot K_m \cdot K_i \cdot I_G}{L_M} \quad [\text{V}], \qquad E_s = \frac{\rho \cdot K_s \cdot K_i \cdot I_G}{L_S} \quad [\text{V}]$$

**Pass / fail criteria:**
1. $A_{\text{selected}} \ge A_{\text{min,thermal}}$
2. $E_m \le E_{\text{touch}}$ (or $GPR \le E_{\text{touch}}$)
3. $E_s \le E_{\text{step}}$

(Note: IEEE 80 sets **no** mandatory resistance threshold; typical guidance is $\le 1\ \Omega$ for large transmission substations and $1\text{–}5\ \Omega$ for distribution substations.)

---

## 3. Cross-Check & Source Discrepancies

1. **Body weight 50 kg vs. 70 kg:**
   - IEEE 80 provides both $0.116$ (50 kg) and $0.157$ (70 kg).
   - **Decision (conservative):** Default to **50 kg ($0.116$)**, allow switching to 70 kg with an explicit assumption note.

2. **Connection temperature vs. fusing temperature:**
   - Fusing temperature for annealed copper is 1083 °C (exothermic), while bolted joints are limited to 250 °C and crimped to 450 °C.
   - **Decision (conservative):** Expose `connection_type` (`bolted`, `crimped`, `exothermic`), defaulting to **crimped (450 °C)** or **exothermic (1050 °C)** with explicit note; warn when bolted (250 °C) increases required conductor area dramatically.

3. **Known-answer verification checks:**
   - SparkShift example: $\rho_s = 100\ \Omega\cdot\text{m}$, $C_s = 1.0$, $t_s = 0.5\text{ s}$, 50 kg → $E_{\text{touch50}} = (1000 + 150) \times 0.116 / \sqrt{0.5} = 188.65\text{ V}$ (rounds to **189 V**).
   - ZY Power example: $\rho = 200\ \Omega\cdot\text{m}$, $A = 750\text{ m}^2$ ($30 \times 25\text{ m}$, $D = 5\text{ m} \Rightarrow n_x = 7$ bars of $25\text{ m}$ + $n_y = 6$ bars of $30\text{ m} \Rightarrow L_C = 175 + 180 = \mathbf{355\text{ m}}$), $L_R = 6 \times 3 = 18\text{ m}$, $L_T = \mathbf{373\text{ m}}$, $h = 0.6\text{ m}$ → Sverak $R_g = 200 [1/373 + (1/\sqrt{15000})(1 + 1/(1+0.6\sqrt{20/750}))] = \mathbf{3.63\ \Omega}$. *(Note: ZY Power's narrative wrote `~350 m (7×30 m + 6×25 m)` and `~2.1 Ω`, which swapped `Lx`/`Ly` and omitted the depth multiplier; cross-check confirms exact `355 m` / `3.63 Ω`.)*
   - IEEE 80 Eq. 37 annealed Cu, $I_f = 20\text{ kA}$, $t_c = 0.5\text{ s}$, $T_a = 40\ ^\circ\text{C}$, $T_m = 1083\ ^\circ\text{C}$ → $A_{\min} \approx \mathbf{50.2\text{ mm}^2}$ (99.0 kcmil).

---

## 4. Assumptions & Limitations

- Assumes **uniform soil resistivity** $\rho$ (no two-layer Wenner inversion); field Wenner 4-pin measurements are mandatory for final design.
- Simplified rectangular mesh formulas (`Km`, `Ks`) are valid for equal conductor spacing $D$ and regular perimeter/corner rods; L-shaped, T-shaped, or irregular grids require FEM software (e.g., CDEGS / ETAP).
- `R_g` screening ignores local soil moisture/seasonal freezing variation and transferred potentials on fences/pipes/cable sheaths.
- **Screening only – not for final design.**

---

## 5. References

1. Relco Electricals, *IEEE 80 Earthing Grid Design*: https://relcoelectricals.com/ieee-80-earthing-grid-design/
2. EngineeringStuffs, *Substation Grounding Calculator (IEEE 80)*: https://engineeringstuffs.com/substation-grounding-calculator/
3. IEC Calc, *IEEE Std 80-2013 — Safety in AC Substation Grounding*: https://ieccalc.com/standards/ieee-80/
4. SparkShift, *Ground Grid Screening Calculator — IEEE 80*: https://sparkshift.app/calculators/ground-grid
5. ZY Power, *Substation Earthing & Grounding Grid Design — IEEE 80 / IEC 61936-1*: https://ziyaopower.com/en/knowledge/substation-earthing-grounding-grid-design-ieee80-iec61936-1
6. IEEE Std 80-2000 Table 1 transcript (Satcon PDF): https://www.satcon.in/tech_info/1583400418.pdf
7. CIGRE Southern Africa 2021, *Conductor Temperature Limits Table 3*: https://cigresa-events.co.za/cigre_2021_regional_conference/cigre10thfiles/03-Technical-Papers-Papers/Session%201%20Papers/03%2011%20Investigation%20into%208.5mm%20diameter%2040_%20copper-clad%20steel%20rod%20as%20replacement%20for%2010mm%20diameter%20T%20Marais.pdf

---

## 6. Standards Audit Addendum (2026-12-20 — Gate G4)

- **Confirmed via open IEEE Std 80 Table 1 transcriptions** (IEEE PES Resource Center PDF via `nanopdf.com`, `slideshare.net` CCS solar guide, `scribd.com` IEEE 80-2000 calculation sheets): `copper_annealed`, `copper_hard_drawn`, `ccs_40`, `aluminium_ec`, and `stainless_304`.
- **Discrepancy resolved conservatively:** For `ccs_30` (30% conductivity CCS wire), two open IEEE 80-2000 Table 1 transcriptions report `T_m = 700 °C`, whereas the IEEE PES Resource Center / SlideShare transcriptions report `1084 °C`. Catalog adopts the conservative **`700.0 °C`** pending licensed verification of the current IEEE 80 edition.
- **Illustrative, pending licensed verification:** `connection_limits_c` and `standard_conductors_mm2` outer diameters (verify stranding OD against IEC 60228 / ASTM).

