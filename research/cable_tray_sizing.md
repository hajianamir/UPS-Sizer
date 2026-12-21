# Research Dossier — Cable Tray / Ladder Sizing

**Module key:** `cable_tray`  
**Status:** Complete — ready for implementation  
**Date:** 2026-12-20  
**Scope disclaimer:** *Preliminary engineering screen – not for installation, procurement, protection settings, or certification.*

---

## 1. Primary Standards & Reference Currency

| Standard | Scope | Currency / Access Note |
|---|---|---|
| **IEC 61537:2023** (BS EN 61537) | Cable management — cable tray systems and cable ladder systems: mechanical SWL tests, deflection limits, safety factor 1.7 | Paywalled; current edition confirmed as 2023 via secondary source. Open summaries cited below. |
| **NEMA VE 1** | Metal cable tray systems: load classes A/B/C (50/75/100 lb/ft), spans (8/12/16/20 ft), safety factor 1.5 | Paywalled; open secondary summaries cited below. |
| **NEC Article 392** | US installation fill rules (single-layer for large power cables, ventilated/solid-bottom fill allowances) | Referenced via open secondary guides for comparison. |
| **IEC 60364-5-52** | Grouping / thermal ampacity derating factors for cables installed in trays and ladders | Paywalled; cross-referenced conceptually to Phylax **Cable Sizing** module. |

---

## 2. Extracted Formulas & Decision Rules

### 2.1 Cable Cross-Sectional Area & Total Load Weight

For each cable entry $i$ with quantity $n_i$, outside diameter $OD_i$ (mm), and linear mass $w_i$ (kg/m):

$$A_{\text{total}} = \sum_{i} n_i \cdot \frac{\pi \cdot OD_i^2}{4} \quad [\text{mm}^2]$$

$$\text{Sum of ODs (single-layer width)} = \sum_{i} n_i \cdot OD_i \quad [\text{mm}]$$

$$\text{Cable weight} = \sum_{i} n_i \cdot w_i \quad [\text{kg/m}]$$

Design distributed linear load (including future spare allowance $s_{\text{spare}}$ fraction, tray self-weight / cover / accessories $w_{\text{tray}}$ in kg/m):

$$W_{\text{design}} = \left(w_{\text{cables}} \cdot (1 + s_{\text{spare}})\right) + w_{\text{tray}} \quad [\text{kg/m}]$$

$$q_{\text{design}} = W_{\text{design}} \cdot g \quad [\text{N/m}], \quad g = 9.80665\text{ m/s}^2$$

### 2.2 Usable Tray Cross-Sectional Area & Fill Ratio

Nominal tray width $W_{\text{nom}}$ is reduced by side-rail flange deduction $\delta_{\text{rail}}$ (default $25\text{ mm}$ = 12.5 mm per side rail for perforated/ladder trays):

$$W_{\text{usable}} = W_{\text{nom}} - \delta_{\text{rail}} \quad [\text{mm}]$$

$$A_{\text{usable}} = W_{\text{usable}} \cdot H_{\text{depth}} \quad [\text{mm}^2]$$

$$\text{Fill Ratio (\%)} = \frac{A_{\text{total}} \cdot (1 + s_{\text{spare}})}{A_{\text{usable}}} \times 100\%$$

Minimum required usable area:

$$A_{\text{req}} = \frac{A_{\text{total}} \cdot (1 + s_{\text{spare}})}{F_r} \quad [\text{mm}^2]$$

### 2.3 Fill Ratio & Single-Layer Rules

| Arrangement / Cable Class | Recommended Max Fill $F_r$ | Additional Check |
|---|---:|---|
| **Multi-layer / mixed power** (default) | **0.40 (40 %)** | Conservative thermal & future-headroom limit. |
| **Single-layer power (perforated / ladder)** | **0.50 (50 %)** | Must also satisfy $W_{\text{usable}} \ge \sum n_i \cdot OD_i \cdot (1 + s_{\text{spare}})$ (plus optional spacing factor). |
| **Control / instrumentation (ventilated)** | **0.50 (50 %)** | Solid-bottom drops to 0.40. |
| **Solid-bottom tray (any)** | **0.40 (40 %)** | Reduced natural convection; warn on power-cable ampacity derating. |

### 2.4 Structural Safe Working Load (SWL) & Deflection Screening

For a candidate tray/ladder class with rated SWL $SWL_{\text{ref}}$ (kg/m) at reference span $L_{\text{ref}}$ (m), the approximate bending-governed allowable SWL at user support span $L$ (m) scales inversely with the square of span (uniformly distributed load bending moment $M = q L^2 / 8$):

$$SWL_{\text{est}}(L) = SWL_{\text{ref}} \cdot \left(\frac{L_{\text{ref}}}{L}\right)^2 \quad [\text{kg/m}]$$

*(Screened only when manufacturer span-specific table entry is not directly tabulated; exact manufacturer load-span tables ALWAYS govern.)*

Structural utilization:

$$U_{\text{SWL}} = \frac{W_{\text{design}}}{SWL_{\text{avail}}} \times 100\% \le 100\%$$

Safety factor against collapse (informational check):
- **IEC 61537:** collapse load $\ge 1.7 \times SWL$.
- **NEMA VE 1:** collapse load $\ge 1.5 \times SWL$.

Longitudinal and transverse deflection limits (IEC 61537:2023):
- Longitudinal: $\delta_{\text{long,max}} = L / 100$ (conservative project spec limit: $L / 200$).
- Transverse: $\delta_{\text{trans,max}} = W_{\text{nom}} / 20$.

When `W_design` exceeds `SWL_avail`, increasing tray width alone does **not** solve a deflection/SWL problem — recommend stepping up load class (heavier side rails) or reducing support span $L$.

### 2.5 Selection Logic

Choose the smallest standard `(width_mm, depth_mm)` and lightest qualifying `load_class` meeting:
1. $A_{\text{usable}} \ge A_{\text{req}}$ (fill check),
2. $W_{\text{usable}} \ge W_{\text{single-layer}}$ (if single-layer arrangement),
3. $SWL_{\text{avail}}(L) \ge W_{\text{design}}$ (structural load-span check).

---

## 3. Cross-Check & Source Discrepancies

1. **40 % vs. 50 % fill ratio for power cables:**
   - Source A (XMQJ Cable Tray Size Calculation guide) specifies **40 %** for multi-layer/uncertain arrangements and **50 %** only for confirmed single-layer runs, noting 40 % preserves ampacity margin.
   - Source B (Junlu Metal / ATEK Distribution) notes local codes commonly apply **50 %** for open/perforated tray and warns that 40–50 % is a planning rule rather than a universal code value.
   - Source C (TNLab IEC 61537 guide) notes fill above 40–50 % in perforated trays impairs natural convection cooling.
   - **Decision (conservative):** Default to **40 %** for multi-layer/mixed power and solid-bottom trays, and **50 %** only for explicitly selected single-layer or dedicated control trays. Emit an amber thermal-derating warning whenever fill exceeds 40 %.

2. **IEC 61537 vs. NEMA VE 1 safety factor & deflection:**
   - IEC 61537 uses collapse safety factor **1.7** and longitudinal deflection limit **L/100** (short-duration SWL test notes L/200 in some summaries).
   - NEMA VE 1 uses collapse safety factor **1.5** and class labels A/B/C (50/75/100 lb/ft).
   - **Decision (conservative):** Support both standard modes; flag `L/200` as conservative longitudinal deflection reference alongside IEC `L/100`, and show `1.7` (IEC) or `1.5` (NEMA) safety factor explicitly.

3. **Known-answer verification check:**
   - 12 power cables, $OD = 38\text{ mm}$, weight $= 2.5\text{ kg/m}$ each, no spare, multi-layer $F_r = 0.40$:
     - $A_{\text{total}} = 12 \times \pi \times 38^2 / 4 = 13{,}609.4\text{ mm}^2$.
     - $A_{\text{req}} = 13{,}609.4 / 0.40 = 34{,}023.4\text{ mm}^2$.
     - A 400 × 100 mm tray with 25 mm rail deduction has $W_{\text{usable}} = 375\text{ mm}$, $A_{\text{usable}} = 37{,}500\text{ mm}^2 \Rightarrow$ **36.3 %** fill (PASS).
     - Cable weight $= 30.0\text{ kg/m}$ (+ tray self-weight, e.g. 8 kg/m = 38 kg/m ≈ 372.7 N/m).
     - At $L = 2.0\text{ m}$ span, IEC longitudinal deflection limit $= L/100 = 20\text{ mm}$ (conservative $L/200 = 10\text{ mm}$).

---

## 4. Assumptions & Limitations

- Load-span capacities in `phylax/catalogs/cable_trays.json` are **representative illustrative tables** — NOT certified manufacturer test data. Coating (hot-dip galvanised, stainless, aluminium) and splice location (IEC 61537 Type I/II/III) alter real SWL.
- Spare capacity allowance should be explicitly specified by the project; default is 0 % to avoid hidden over-sizing unless requested.
- Thermal ampacity derating is NOT calculated here — verify cable $I_z$ in the **Cable Sizing** module.
- Seismic bracing, wind/snow load (outdoor), concentrated maintenance point loads, and vertical riser clamping are excluded.
- **Screening only – not for final design.**

---

## 5. References

1. Junlu Metal, *Cable Tray Load Capacity Guide — NEMA VE 1 vs IEC 61537*: https://www.junlu-metal.com/article-details/cable-tray-load-capacity-guide/
2. XMQJ, *How to Calculate Cable Tray Size: The Core Method*: https://xmqj.com/cable-tray-size-calculation/
3. TNLab, *IEC 61537: Cable Management — Cable Tray and Cable Ladder Systems*: https://tnlab.org/en/iec-61537-cable-management-cable-tray-and-cable-ladder-systems/
4. ATEK Distribution, *Cable Tray Sizes: A Practical Sizing Reference (IEC 61537:2023 & NEMA VE 1)*: https://atekdistribution.com/cable-tray-sizes/
5. XMQJ, *Cable Tray Sizes 2026: Widths, Depths & Selection Guide*: https://xmqj.com/cable-tray-sizes/

---

## 6. Standards Audit Addendum (2026-12-20 — Gate G4)

- **Confirmed via four independent manufacturer catalogs** (`royalelectric.com` TJ Cope, `scm-tech.com` SCM B-Tray, `sadenco.net` SADENCO, `tristar.com.sg` Tristar): NEMA VE 1 load/span classes 12A/12B/12C (50/75/100 lb/ft at 12 ft = 74.4/111.6/148.8 kg/m at 3.66 m, SF = 1.5). Self-weights and `min_depth_mm` remain illustrative.
- **Illustrative, pending licensed verification:** `iec_61537` Class A–D tiers, self-weights, and `min_depth_mm` (IEC 61537:2023 is paywalled and defines test methods rather than fixed vendor weight classes).

