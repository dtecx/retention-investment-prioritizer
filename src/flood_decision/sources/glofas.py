from __future__ import annotations

from contextlib import contextmanager
import os
import sys
from pathlib import Path

import pandas as pd


def _enable_workspace_deps() -> None:
    root = Path(__file__).resolve().parents[3]
    deps = root / ".codex_deps"
    if deps.exists() and str(deps) not in sys.path:
        sys.path.insert(0, str(deps))


@contextmanager
def _suppress_ecodes_stderr():
    """Hide noisy ecCodes metadata warnings while opening small local GRIB exports."""

    saved = os.dup(2)
    try:
        with open(os.devnull, "w") as devnull:
            os.dup2(devnull.fileno(), 2)
            yield
    finally:
        os.dup2(saved, 2)
        os.close(saved)


def extract_glofas_at_nodes(
    *,
    grib_path: str | Path,
    coordinates_csv: str | Path,
    output_dir: str | Path,
) -> tuple[Path, Path, Path]:
    """Extract nearest-grid GloFAS/CEMS values for model nodes."""

    _enable_workspace_deps()
    import xarray as xr

    coords = pd.read_csv(coordinates_csv)
    with _suppress_ecodes_stderr():
        ds = xr.open_dataset(
            grib_path,
            engine="cfgrib",
            backend_kwargs={"indexpath": ""},
        ).load()
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)

    rows: list[dict[str, object]] = []
    for _, node in coords.iterrows():
        node_id = node["node_id"]
        point = ds.sel(
            latitude=float(node["latitude"]),
            longitude=float(node["longitude"]),
            method="nearest",
        )
        for idx, timestamp in enumerate(pd.to_datetime(ds["time"].values)):
            row = {
                "time": pd.Timestamp(timestamp).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "catchment_id": node_id,
                "requested_latitude": float(node["latitude"]),
                "requested_longitude": float(node["longitude"]),
                "grid_latitude": float(point["latitude"].values),
                "grid_longitude": float(point["longitude"].values),
            }
            for var in ["dis24", "swir", "sd"]:
                if var in point:
                    row[var] = float(point[var].isel(time=idx).values)
            rows.append(row)

    extracted = pd.DataFrame(rows)
    raw_path = out / "glofas_node_timeseries.csv"
    soil_path = out / "glofas_soil_wetness.csv"
    discharge_path = out / "glofas_discharge_summary.csv"

    extracted.to_csv(raw_path, index=False)
    pd.DataFrame(
        {
            "time": extracted["time"],
            "catchment_id": extracted["catchment_id"],
            "soil_saturation": extracted["swir"].clip(0, 1),
            "source": "CEMS GloFAS soil wetness index root zone",
        }
    ).to_csv(soil_path, index=False)

    extracted.groupby("catchment_id", dropna=False).agg(
        peak_dis24_m3s=("dis24", "max"),
        mean_dis24_m3s=("dis24", "mean"),
        peak_swir=("swir", "max"),
        mean_swir=("swir", "mean"),
        snow_depth_we_max=("sd", "max"),
        grid_latitude=("grid_latitude", "first"),
        grid_longitude=("grid_longitude", "first"),
    ).reset_index().to_csv(discharge_path, index=False)
    return raw_path, soil_path, discharge_path
