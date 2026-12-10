# UPS product evidence catalog

UPS Sizer does not bundle manufacturer UPS performance data. The **UPS products** tab imports a JSON catalog whose records identify the manufacturer source and exact operating conditions. Without eligible records, the application returns a mathematical frame screen rather than a product recommendation.

## File shape

Use either a JSON array or an object with a `products` array:

```json
{
  "products": []
}
```

An empty catalog is valid as a template but cannot produce a product-backed selection.

## Required fields

| Field | Meaning |
|---|---|
| `manufacturer`, `model` | Exact product identity and configuration |
| `evidence` | Controlled datasheet title/number, revision, page/table and source URL or document reference |
| `conditions` | Temperature, mode, voltage, PF, load balance and other test conditions |
| `topology` | `transformerless`, `transformer-based`, `line-interactive` or `offline` |
| `iec_class` | Declared IEC 62040-3 `VFI`, `VI` or `VFD` class |
| `iec_dynamic_class` | Declared dynamic class `1`, `2` or `3` |
| `pulses` | Rectifier pulse count: `6`, `12` or `18` |
| `rating_kva`, `rating_kw` | Continuous output ratings at the stated conditions |
| `input_phases`, `output_phases` | `1` or `3` |
| `input_voltage`, `output_voltage`, `frequency_hz` | Nominal interface values |
| `max_ambient_c`, `max_altitude_m` | Documented environmental limits |
| `operating_points` | One or more exact manufacturer operating points |
| `battery_dc_min_v`, `battery_dc_max_v` | Optional, but required when the design specifies a DC window |

Each operating point requires:

```json
{
  "load_percent": 50,
  "efficiency": 0.96,
  "input_power_factor": 0.99,
  "input_thdi_percent": 4
}
```

`efficiency` and `input_power_factor` are ratios from 0 to 1. `input_thdi_percent` is a percentage.

Each overload point requires:

```json
{
  "load_percent": 150,
  "duration_seconds": 60
}
```

Optional overload field `load_kw_percent` may be added to an overload point. It records the manufacturer's exact maximum overload percentage of continuous rated kW at that point. When supplied, the application checks both required kVA and required kW against the point; required kW above the published kW capability is rejected. It is required whenever a transient exceeds surviving continuous kW: without it, a kVA overload point does not establish independent kW overload capability and the product is rejected with an explicit unknown-kW-evidence reason.

Optional ranking fields are `footprint_m2`, `weight_kg`, `acquisition_cost` and `currency`. Cost requires a currency. Missing optional values remain unknown and are not guessed.

## Evidence rules

- The calculated normal load percentage must match an operating point. The application does not interpolate or extrapolate efficiency, PF or THDi.
- Every peak and startup/inrush duty must match an overload point whose duration is at least the requested duration. Startup current is converted to kVA/kW and screened like other transient duties; no input-current, PF or efficiency curve is inferred for overload operation.
- Optional overload `load_kw_percent`, when present, must cover the required kW load. Missing values remain unknown rather than being guessed from the kVA rating.
- Manufacturer conditions must be recorded. Confirm that they match the actual site before procurement.
- A product is rejected if any mandatory requirement lacks evidence. Rejection reasons appear in the candidate table and reports.
- The example values in the help are schema illustrations only. Never treat them as manufacturer data.

The imported catalog is saved as `ups_products.json` in the UPS Sizer user-data folder. Project files store the requirements and calculation results; retain the controlled product catalog alongside the project for a complete audit trail.
