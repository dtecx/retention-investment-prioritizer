from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pandas as pd


EFAS_FORECAST_DATASET = "https://ewds.climate.copernicus.eu/datasets/efas-forecast"


@dataclass(frozen=True)
class EFASForecast:
    dataframe: pd.DataFrame
    time_col: str = "time"
    discharge_col: str = "discharge_m3s"
    source: str = "Copernicus EFAS"

    def peak_between(self, start: str, end: str) -> float:
        df = self.dataframe.copy()
        df[self.time_col] = pd.to_datetime(df[self.time_col], utc=True, errors="coerce")
        mask = (df[self.time_col] >= pd.Timestamp(start, tz="UTC")) & (
            df[self.time_col] <= pd.Timestamp(end, tz="UTC")
        )
        return float(pd.to_numeric(df.loc[mask, self.discharge_col], errors="coerce").max())


def read_discharge_forecast_csv(
    path: str | Path,
    *,
    time_col: str = "time",
    discharge_col: str = "discharge_m3s",
) -> EFASForecast:
    """Read a normalized EFAS river-discharge forecast export."""

    df = pd.read_csv(path)
    missing = {time_col, discharge_col}.difference(df.columns)
    if missing:
        raise ValueError(f"Missing EFAS forecast columns: {sorted(missing)}")
    return EFASForecast(dataframe=df, time_col=time_col, discharge_col=discharge_col)


def cds_request_template(
    *,
    area_north: float,
    area_west: float,
    area_south: float,
    area_east: float,
    start_date: str,
    leadtime_hours: list[int] | None = None,
) -> dict[str, object]:
    """Return an auditable EFAS request template.

    This is deliberately a template, not a live downloader. The EWDS/CDS API
    setup requires user credentials and may differ by event/product. Store the
    exact request used by the team next to downloaded files for reproducibility.
    """

    return {
        "dataset": "efas-forecast",
        "documentation": EFAS_FORECAST_DATASET,
        "variable": ["river_discharge_in_the_last_6_hours"],
        "model_levels": ["surface_level"],
        "date": start_date,
        "leadtime_hour": leadtime_hours or [24, 48, 72, 96, 120],
        "area": [area_north, area_west, area_south, area_east],
        "format": "grib",
    }


def source_notes() -> dict[str, str]:
    return {
        "EFAS forecast dataset": EFAS_FORECAST_DATASET,
        "use_in_model": "forecast river discharge, runoff, hydrological context",
    }
