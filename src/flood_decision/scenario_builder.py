from __future__ import annotations

from dataclasses import asdict
from pathlib import Path

import pandas as pd

from flood_decision.data_io import save_json
from flood_decision.domain import RainfallScenario
from flood_decision.model.runoff import clamp


def _read_timeseries(path: str | Path, time_col: str, value_col: str) -> pd.DataFrame:
    df = pd.read_csv(path)
    missing = {time_col, value_col}.difference(df.columns)
    if missing:
        raise ValueError(f"Missing required columns in {path}: {sorted(missing)}")
    if "catchment_id" not in df.columns and "node_id" in df.columns:
        df = df.rename(columns={"node_id": "catchment_id"})
    if "catchment_id" not in df.columns:
        df["catchment_id"] = "__global__"
    df[time_col] = pd.to_datetime(df[time_col], utc=True, errors="coerce")
    df[value_col] = pd.to_numeric(df[value_col], errors="coerce")
    return df.dropna(subset=[time_col, value_col]).copy()


def _accumulate_by_catchment(
    df: pd.DataFrame,
    *,
    event_end: pd.Timestamp,
    window_hours: int,
    time_col: str,
    value_col: str,
) -> dict[str, float]:
    start = event_end - pd.Timedelta(hours=window_hours)
    window = df[(df[time_col] > start) & (df[time_col] <= event_end)]
    values = window.groupby("catchment_id")[value_col].sum().to_dict()
    return {str(key): float(value) for key, value in values.items()}


def _soil_by_catchment(
    df: pd.DataFrame,
    *,
    event_start: pd.Timestamp,
    time_col: str,
    value_col: str,
    lookback_hours: int = 48,
) -> dict[str, float]:
    start = event_start - pd.Timedelta(hours=lookback_hours)
    window = df[(df[time_col] >= start) & (df[time_col] <= event_start)]
    if window.empty:
        window = df[df[time_col] <= event_start]
    values = window.groupby("catchment_id")[value_col].mean().to_dict()
    return {str(key): clamp(float(value), 0.0, 1.0) for key, value in values.items()}


def _global_from_node_values(values: dict[str, float], fallback: float = 0.0) -> float:
    if not values:
        return fallback
    return float(sum(values.values()) / len(values))


def build_scenario_from_satellite_timeseries(
    *,
    precipitation_csv: str | Path,
    soil_moisture_csv: str | Path | None,
    event_end: str,
    output_json: str | Path,
    name: str = "Satellite-derived event scenario",
    duration_hours: int = 120,
    precip_time_col: str = "time",
    precip_value_col: str = "precip_mm",
    soil_time_col: str = "time",
    soil_value_col: str = "soil_saturation",
    source_note: str | None = None,
    satellite_sources: tuple[str, ...] | None = None,
) -> RainfallScenario:
    """Build a model scenario from normalized H SAF-like catchment time series."""

    end = pd.Timestamp(event_end, tz="UTC")
    start = end - pd.Timedelta(hours=duration_hours)
    precip = _read_timeseries(precipitation_csv, precip_time_col, precip_value_col)
    node_rain_120 = _accumulate_by_catchment(
        precip,
        event_end=end,
        window_hours=120,
        time_col=precip_time_col,
        value_col=precip_value_col,
    )
    node_rain_72 = _accumulate_by_catchment(
        precip,
        event_end=end,
        window_hours=72,
        time_col=precip_time_col,
        value_col=precip_value_col,
    )

    node_soil: dict[str, float] = {}
    if soil_moisture_csv:
        soil = _read_timeseries(soil_moisture_csv, soil_time_col, soil_value_col)
        node_soil = _soil_by_catchment(
            soil,
            event_start=start,
            time_col=soil_time_col,
            value_col=soil_value_col,
        )

    scenario = RainfallScenario(
        name=name,
        rain_mm_120h=_global_from_node_values(node_rain_120),
        rain_mm_72h=_global_from_node_values(node_rain_72),
        duration_hours=float(duration_hours),
        soil_saturation=_global_from_node_values(node_soil, fallback=0.75),
        source_note=source_note
        or (
            "Built from normalized satellite time series. Expected H SAF inputs: "
            "P-AC precipitation accumulation/rates and soil-moisture products converted "
            "to catchment_id,time,value CSV."
        ),
        satellite_sources=satellite_sources
        or (
            "H SAF precipitation",
            "H SAF soil moisture" if soil_moisture_csv else "Soil moisture fallback",
        ),
        node_rain_mm_120h={k: v for k, v in node_rain_120.items() if k != "__global__"},
        node_rain_mm_72h={k: v for k, v in node_rain_72.items() if k != "__global__"},
        node_soil_saturation={k: v for k, v in node_soil.items() if k != "__global__"},
    )
    save_json(output_json, asdict(scenario))
    return scenario
