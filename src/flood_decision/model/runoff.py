from __future__ import annotations

import math


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def adjusted_curve_number(base_curve_number: float, soil_saturation: float) -> float:
    """Adjust curve number for antecedent wetness.

    This is a lightweight MVP approximation. In the next iteration we can swap
    it for calibrated SCS antecedent-moisture classes.
    """

    wetness_bonus = (clamp(soil_saturation, 0.0, 1.0) - 0.5) * 22.0
    return clamp(base_curve_number + wetness_bonus, 35.0, 98.0)


def land_cover_curve_number_delta(
    *,
    impervious_fraction: float = 0.0,
    permeability_score: float = 0.5,
    explicit_delta: float = 0.0,
) -> float:
    """Translate Case 3 land-cover/permeability signals into a CN adjustment.

    `impervious_fraction` is 0..1. `permeability_score` is 0..1 where higher
    means better infiltration. Defaults are neutral, so existing fixtures keep
    their previous behavior unless land-cover data is attached.
    """

    impervious_delta = clamp(impervious_fraction, 0.0, 1.0) * 18.0
    permeability_delta = (0.5 - clamp(permeability_score, 0.0, 1.0)) * 16.0
    return explicit_delta + impervious_delta + permeability_delta


def effective_base_curve_number(
    *,
    base_curve_number: float,
    impervious_fraction: float = 0.0,
    permeability_score: float = 0.5,
    explicit_delta: float = 0.0,
) -> float:
    return clamp(
        base_curve_number
        + land_cover_curve_number_delta(
            impervious_fraction=impervious_fraction,
            permeability_score=permeability_score,
            explicit_delta=explicit_delta,
        ),
        35.0,
        98.0,
    )


def scs_runoff_mm(rain_mm: float, curve_number: float) -> float:
    """SCS-CN effective rainfall/runoff depth in mm."""

    if rain_mm <= 0:
        return 0.0
    cn = clamp(curve_number, 1.0, 99.0)
    storage_mm = (25400.0 / cn) - 254.0
    initial_abstraction_mm = 0.2 * storage_mm
    if rain_mm <= initial_abstraction_mm:
        return 0.0
    return ((rain_mm - initial_abstraction_mm) ** 2) / (
        rain_mm - initial_abstraction_mm + storage_mm
    )


def runoff_volume_mcm(runoff_mm: float, area_km2: float) -> float:
    """Convert mm over km2 to million cubic metres."""

    return max(runoff_mm, 0.0) * max(area_km2, 0.0) * 0.001


def time_of_concentration_hours(river_length_km: float, slope_m_per_km: float) -> float:
    """Kirpich-style concentration time with coarse guardrails."""

    length_m = max(river_length_km, 0.1) * 1000.0
    slope_m_per_m = max(slope_m_per_km / 1000.0, 0.0001)
    minutes = 0.0195 * (length_m**0.77) * (slope_m_per_m**-0.385)
    return clamp(minutes / 60.0, 1.0, 36.0)


def peak_flow_m3s(volume_mcm: float, concentration_hours: float) -> float:
    """Approximate event peak from runoff volume and catchment response time."""

    seconds = max(concentration_hours, 1.0) * 3600.0
    triangular_hydrograph_factor = 0.62
    return (volume_mcm * 1_000_000.0 / seconds) * triangular_hydrograph_factor


def saturating_score(raw: float, scale: float = 1.0) -> float:
    """Map non-negative raw risk to 0..100."""

    return 100.0 * (1.0 - math.exp(-max(raw, 0.0) / max(scale, 1e-9)))
