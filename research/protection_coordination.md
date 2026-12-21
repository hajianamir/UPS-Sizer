# Research Dossier — Protective Device Coordination (Relay & Breaker Sizing)

**Module key:** `protection_coordination`  
**Status:** Complete — ready for implementation  
**Date:** 2026-12-20  
**Scope disclaimer:** *Preliminary engineering screen – not for installation, procurement, protection settings, or certification.*

---

## 1. Primary Standards & Reference Currency

| Standard | Scope | Currency / Access Note |
|---|---|---|
| **IEEE Std 242-2001 (Buff Book)** | Recommended Practice for Protection and Coordination of Industrial and Commercial Power Systems — Table 15-2 CTI components & Table 15-3 minimum CTI matrix | Paywalled; Table 15-3 values independently verified across four open engineering sources below. |
| **IEC 60255-151** | Measuring relays and protection equipment — functional requirements for over/under current protection (IDMT curves: SI, VI, EI, LTI) | Paywalled; exact curve constants verified across three independent sources. |
| **IEEE C37.112** | Standard Inverse-Time Characteristic Equations for Overcurrent Relays (MI, VI, EI) | Paywalled; exact constants verified across open engineering reference. |

---

## 2. Extracted Formulas & Decision Rules

### 2.1 IEC 60255-151 IDMT Relay Operating Time

Let $M = I / I_{\text{pickup}}$ (plug setting multiplier, dimensionless; valid for $M > 1.0$; does not trip for $M \le 1.0$):

$$t(I) = TMS \cdot \frac{k}{M^\alpha - 1} \quad [\text{s}]$$

| Curve | Code | $k$ | $\alpha$ | Typical TMS range |
|---|---|---:|---:|---|
| Standard / Normal Inverse | `IEC_SI` | 0.14 | 0.02 | 0.05 – 1.5 |
| Very Inverse | `IEC_VI` | 13.5 | 1.0 | 0.05 – 1.5 |
| Extremely Inverse | `IEC_EI` | 80.0 | 2.0 | 0.05 – 1.5 |
| Long-Time Inverse | `IEC_LTI` | 120.0 | 1.0 | 0.05 – 1.5 |

### 2.2 IEEE C37.112 Inverse-Time Relay Operating Time

$$t(I) = TD \cdot \left(B + \frac{A}{M^p - 1}\right) \quad [\text{s}]$$

| Curve | Code | $A$ | $p$ | $B$ | Typical TD range |
|---|---|---:|---:|---:|---|
| Moderately Inverse | `IEEE_MI` | 0.0515 | 0.02 | 0.114 | 0.05 – 1.0 (or 0.5–15 legacy) |
| Very Inverse | `IEEE_VI` | 19.61 | 2.0 | 0.491 | 0.05 – 1.0 |
| Extremely Inverse | `IEEE_EI` | 28.2 | 2.0 | 0.1217 | 0.05 – 1.0 |

### 2.3 Definite-Time / Instantaneous & Generic Thermal-Magnetic Screening

- **Definite Time (`DEFINITE_TIME`):** $t(I) = t_{\text{delay}}$ for $M > 1.0$.
- **Optional instantaneous stage (50):** if $I_{\text{inst}} > 0$ and $I \ge I_{\text{inst}}$, $t(I) = \min(t_{\text{curve}}(I), t_{\text{inst}})$ (typical $t_{\text{inst}} = 0.02\text{–}0.05\text{ s}$).
- **Generic LV breaker / fuse screening band** (when exact manufacturer TCC curve is absent — flagged as illustrative):
  - `LV_BREAKER` / `FUSE`: modeled via inverse $I^2 t$-like screen $t(I) = TMS \cdot 80 / (M^2 - 1)$ bounded by a minimum clearing floor ($0.01\text{ s}$ for fuse, $0.02\text{ s}$ for LV breaker), explicitly labeled **generic screening curve — substitute manufacturer TCC band**.

### 2.4 Minimum Coordination Time Interval — IEEE 242 Table 15-3 (5-cycle breaker)

Values in seconds (`None` = "CS" clear space, meaning bands must not overlap / min > 0 s, conservatively recommended $\ge 0.05\text{ s}$ margin or 75 % fuse rule):

| Downstream \ Upstream | `fuse` | `lv_breaker` | `electromechanical_relay` | `static_relay` |
|---|---:|---:|---:|---:|
| **`fuse`** | CS (0.05 s*) | CS (0.05 s*) | **0.22 s** | **0.12 s** |
| **`lv_breaker`** | CS (0.05 s*) | CS (0.05 s*) | **0.22 s** | **0.12 s** |
| **`electromechanical_relay`** | **0.20 s** | **0.20 s** | **0.30 s** | **0.20 s** |
| **`static_relay`** | **0.20 s** | **0.20 s** | **0.30 s** | **0.20 s** |

*\*Note:* For fuse–fuse pairs, IEEE 242 also recommends downstream total clearing $\le 75\%$ of upstream minimum melt to account for pre-loading. Our screening table enforces clear space ($> 0\text{ s}$) and warns that exact manufacturer melting/clearing bands govern.

CTI component breakdown (IEEE 242 Table 15-2, 5-cycle breaker):
- Electromechanical relay: breaker 0.08 s + disc overtravel 0.10 s + tolerance/setting 0.12 s = **0.30 s**
- Static/numerical relay: breaker 0.08 s + overtravel 0.00 s + tolerance/setting 0.12 s = **0.20 s**

### 2.5 Full-Range CTI Sweep, Curve Crossing & Sensitivity Checks

Evaluate across a logarithmic grid of $N_{\text{pts}}$ (default 60) fault currents spanning $[I_{\text{fault,min}}, I_{\text{fault,max}}]$ (where both devices see the fault above pickup):

$$\Delta t(I) = t_{\text{up}}(I) - t_{\text{down}}(I)$$

- **Minimum CTI:** $\Delta t_{\min} = \min_{I \in [I_{\min}, I_{\max}]} \Delta t(I)$, plus exact current $I_{\text{crit}}$ where margin is smallest.
- **Coordination pass:** $\Delta t_{\min} \ge CTI_{\text{req}}$ AND no crossing ($\Delta t(I) \le 0$ anywhere in range).
- **Pickup load margin:** $I_{\text{pickup}} \ge 1.25 \cdot I_{\text{load,max}}$ (warn if $< 1.25$).
- **Fault sensitivity check:** $I_{\text{fault,min}} / I_{\text{pickup}} \ge 1.5$ (warn if $< 1.5$ or if device fails to pick up at $I_{\text{fault,min}}$).
- **Breaker interrupting check:** $I_{\text{fault,max}} \le I_{\text{cu}}$ (when `breaker_icu_ka` is provided).
- **Minimum required upstream TMS/TD helper:** Solve analytically for the minimum upstream `TMS` (or `TD`) needed to achieve $\Delta t(I) \ge CTI_{\text{req}}$ across all evaluated points!

---

## 3. Cross-Check & Source Discrepancies

1. **Checking CTI only at $I_{\text{fault,max}}$ vs. full fault range:**
   - Source A (ProCalcLab) discusses checking at $I_{\text{max}}$.
   - Source B (Voltenertec) proves mathematically that mixed curves (e.g., EI downstream + SI upstream) can pass at $I_{\text{max}}$ yet **cross and miscoordinate** at $I_{\text{min}}$.
   - **Decision (conservative):** Always sweep the full interval $[I_{\text{fault,min}}, I_{\text{fault,max}}]$ and report both $I_{\text{fault,min}}$, $I_{\text{fault,max}}$, and worst-case $I_{\text{crit}}$!

2. **Table 15-3 CTI values (static vs. numerical relays):**
   - IEEE 242-2001 Table 15-3 uses **0.20 s** for static–static and **0.30 s** for EM–EM (with 0.22 s EM over fuse/LV CB and 0.12 s static over fuse/LV CB). Some modern numerical relay guides cite 0.20–0.30 s.
   - **Decision (conservative):** Use exact IEEE 242 Table 15-3 matrix as default, allow user override upward/downward (with warning if user enters a CTI below Table 15-3).

3. **Known-answer verification check (Voltenertec example):**
   - Downstream R2: $I_p = 400\text{ A}$, `IEC_EI`, $TMS = 0.2$.
   - Upstream R1: $I_p = 600\text{ A}$, `IEC_SI`, $TMS = 0.15$.
   - $CTI_{\text{req}} = 0.30\text{ s}$.
   - At $I = 6000\text{ A}$: R2 ($M=15$) $\Rightarrow t_2 = 0.2 \times 80 / 224 = 0.0714\text{ s}$; R1 ($M=10$) $\Rightarrow t_1 = 0.15 \times 0.14 / (10^{0.02}-1) = 0.4459\text{ s}$; $\Delta t = 0.374\text{ s} \ge 0.30\text{ s}$ (PASS at max fault).
   - At $I = 1200\text{ A}$: R2 ($M=3$) $\Rightarrow t_2 = 0.2 \times 80 / 8 = 2.000\text{ s}$; R1 ($M=2$) $\Rightarrow t_1 = 0.15 \times 0.14 / (2^{0.02}-1) = 1.504\text{ s}$; $\Delta t = -0.496\text{ s}$ (**CROSSING / FAIL at min fault!**).
   - Minimum upstream `TMS` to satisfy 0.30 s at 1200 A: $(2.000 + 0.30) / (0.14 / (2^{0.02} - 1)) = \mathbf{0.229} \approx \mathbf{0.23}$!

---

## 4. Assumptions & Limitations

- Relays are modeled using ideal IEC 60255-151 / IEEE C37.112 equations without CT saturation, reset time, or digital filter latency.
- Ground-fault (50N/51N / OCGR) coordination depends on transformer winding connections and system earthing; do not mix phase and earth curves on one pair check.
- Fuse and LV breaker curves are **not** certified manufacturer TCC bands; actual coordination studies MUST import exact vendor curves, thermal damage curves (cable/transformer), and arc-flash limits.
- **Screening only – not for final design or issuing protection settings.**

---

## 5. References

1. PAC Basics, *Understanding Time-Current Curves & IEEE 242 Table 15-3*: https://pacbasics.org/understanding-time-current-curves/
2. Consulting-Specifying Engineer, *Following Selective Coordination Best Practices (IEEE 242-2001)*: https://www.csemag.com/articles/following-selective-coordination-best-practices/
3. Qual-Tech Engineers, *Overcurrent Coordination Guidelines (QT-608-0115)*: https://www.qualtecheng.com/docs/arc-flash-ppe/QT-608-0115.pdf
4. Voltenertec, *OCR and OCGR Protection Coordination: Where the Curves Cross*: https://voltenertec.com/en/ocr-ocgr-protection-coordination-curve-crossing-en/
5. ProCalcLab, *Overcurrent Relay Calculation & Setting Tool (IEC 60255-151 & IEEE C37.112)*: https://procalclab.com/overcurrent-relay-calculation-setting-tool
6. Simulations4All, *Relay Coordination & Protection Grading Tool*: https://simulations4all.com/simulations/relay-coordination-protection-grading-tool

---

## 6. Standards Audit Addendum (2026-12-20 — Gate G4)

- **Confirmed via independent open sources:** IEEE 242-2001 Table 15-3 CTI matrix (`0.30/0.20/0.22/0.12 s`, `r5.ieee.org/houston` & `industrialmonitordirect.com`); `IEC_SI`/`VI`/`EI` (IEC 60255-151) and `IEEE_MI`/`VI`/`EI` (IEEE C37.112-2018) across `calcengineer.com`, `sparkycalc.com`, `fesotest.com`, and `kewocorp.com`.
- **Clarification applied:** `IEC_LTI` (`k=120, α=1`) labeled as legacy **IEC 60255-3 / BS 142** curve (not in IEC 60255-151:2009).
- **Illustrative, pending licensed verification:** `GENERIC_FUSE` and `GENERIC_LVCB` generic I²t screening curves.

