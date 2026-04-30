from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from urllib.request import Request, urlopen

import pandas as pd


HSAF_PRODUCT_PORTAL = "https://hsaf.meteoam.it/"
EUMETSAT_HSAF_OVERVIEW = "https://www.eumetsat.int/h-saf"


@dataclass(frozen=True)
class HSAFTimeSeries:
    """A normalized H SAF-derived time series for one catchment or point."""

    dataframe: pd.DataFrame
    value_col: str
    time_col: str = "time"
    source: str = "H SAF"

    def accumulated_between(self, start: str, end: str) -> float:
        df = self.dataframe.copy()
        df[self.time_col] = pd.to_datetime(df[self.time_col], utc=True, errors="coerce")
        mask = (df[self.time_col] >= pd.Timestamp(start, tz="UTC")) & (
            df[self.time_col] <= pd.Timestamp(end, tz="UTC")
        )
        return float(pd.to_numeric(df.loc[mask, self.value_col], errors="coerce").sum())


def read_precipitation_csv(
    path: str | Path,
    *,
    time_col: str = "time",
    value_col: str = "precip_mm",
) -> HSAFTimeSeries:
    """Read a normalized H SAF precipitation export.

    Expected minimal columns:
    - time: timestamp
    - precip_mm: precipitation amount for the timestep

    The official H SAF portal distributes products in several formats. For the
    hackathon MVP we keep ingestion normalized: convert the chosen product to
    this small CSV shape once, then feed it into the risk engine.
    """

    df = pd.read_csv(path)
    missing = {time_col, value_col}.difference(df.columns)
    if missing:
        raise ValueError(f"Missing H SAF precipitation columns: {sorted(missing)}")
    return HSAFTimeSeries(dataframe=df, value_col=value_col, time_col=time_col)


def read_soil_moisture_csv(
    path: str | Path,
    *,
    time_col: str = "time",
    value_col: str = "soil_saturation",
) -> HSAFTimeSeries:
    """Read a normalized H SAF soil-moisture export.

    `soil_saturation` should be scaled to 0..1 before it reaches the model.
    """

    df = pd.read_csv(path)
    missing = {time_col, value_col}.difference(df.columns)
    if missing:
        raise ValueError(f"Missing H SAF soil moisture columns: {sorted(missing)}")
    df[value_col] = pd.to_numeric(df[value_col], errors="coerce").clip(0, 1)
    return HSAFTimeSeries(dataframe=df, value_col=value_col, time_col=time_col)


def download_to_cache(url: str, cache_dir: str | Path, filename: str | None = None) -> Path:
    """Download a public product URL to cache.

    Many H SAF workflows require a registered user session, so this function is
    intentionally simple: use it for public URLs or pre-signed download links.
    """

    target_dir = Path(cache_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / (filename or Path(url.split("?")[0]).name or "hsaf_product.bin")
    req = Request(url, headers={"User-Agent": "flood-decision-hackathon/0.1"})
    with urlopen(req, timeout=60) as response:
        target.write_bytes(response.read())
    return target


def source_notes() -> dict[str, str]:
    return {
        "H SAF portal": HSAF_PRODUCT_PORTAL,
        "EUMETSAT H SAF overview": EUMETSAT_HSAF_OVERVIEW,
        "use_in_model": "precipitation accumulation, antecedent soil saturation, snow conditions",
    }
