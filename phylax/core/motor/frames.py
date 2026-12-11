"""Compact IEC/NEMA frame reference lookup for screening only.

Frame/power combinations vary by machine construction, mounting, efficiency,
frequency and manufacturer. These mappings are educational reference bands,
not dimensional interchangeability or a procurement specification.
"""

from __future__ import annotations

from typing import Any

STANDARD_RATINGS_KW = [
    0.12,
    0.18,
    0.25,
    0.37,
    0.55,
    0.75,
    1.1,
    1.5,
    2.2,
    3,
    4,
    5.5,
    7.5,
    11,
    15,
    18.5,
    22,
    30,
    37,
    45,
    55,
    75,
    90,
    110,
    132,
    160,
    200,
    250,
    315,
]
IEC_FRAMES = [
    "63M",
    "63M",
    "71M",
    "71M",
    "80M",
    "80M",
    "90S",
    "90L",
    "100L",
    "100L",
    "112M",
    "132S",
    "132M",
    "160M",
    "160L",
    "180M",
    "180L",
    "200L",
    "225S",
    "225M",
    "250M",
    "280S",
    "280M",
    "315S",
    "315M",
    "315L",
    "355M",
    "355L",
    "355L",
]
NEMA_FRAMES = [
    "56C",
    "56C",
    "56C",
    "56C",
    "143T",
    "145T",
    "182T",
    "184T",
    "213T",
    "215T",
    "254T",
    "256T",
    "284T",
    "286T",
    "324T",
    "326T",
    "364T",
    "365T",
    "404T",
    "405T",
    "444T",
    "445T",
    "447T",
    "449T",
    "449T",
    "449T",
    "449T",
    "449T",
    "449T",
]


def frame_for_rating(
    rated_kw: float, poles: int, preferred: str = "Both"
) -> dict[str, Any]:
    if poles not in (2, 4, 6, 8):
        raise ValueError("Pole count must be 2, 4, 6 or 8")
    index = next(
        (
            i
            for i, rating in enumerate(STANDARD_RATINGS_KW)
            if rating + 1e-9 >= rated_kw
        ),
        None,
    )
    if index is None:
        raise ValueError(
            "No IEC/NEMA frame reference above 315 kW; obtain manufacturer data"
        )
    # Low-speed machines are generally longer/larger for equal output. This
    # simple frame-step allowance is a screening band, not a standard table.
    step = {2: 0, 4: 0, 6: 1, 8: 2}[poles]
    i = min(len(STANDARD_RATINGS_KW) - 1, index + step)
    return {
        "iec": IEC_FRAMES[i] if preferred in ("Both", "IEC") else None,
        "nema": NEMA_FRAMES[i] if preferred in ("Both", "NEMA") else None,
        "reference_note": "Indicative frame mapping only; confirm dimensions, shaft, mounting, thermal and hazardous-area details with the motor manufacturer.",
    }


def standard_rating(required_kw: float) -> float:
    """Snap required rating upward to the next listed standard motor output."""
    return next(
        (rating for rating in STANDARD_RATINGS_KW if rating + 1e-12 >= required_kw), 0.0
    )
