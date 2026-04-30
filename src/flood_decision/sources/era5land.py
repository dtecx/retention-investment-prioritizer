from __future__ import annotations

import zipfile
from pathlib import Path

import pandas as pd


def _read_member(zip_path: Path, contains: str) -> pd.DataFrame | None:
    with zipfile.ZipFile(zip_path) as zf:
        for name in zf.namelist():
            if contains in name and name.endswith(".csv"):
                return pd.read_csv(zf.open(name))
    return None


def build_normalized_era5land_csvs(
    *,
    raw_dir: str | Path,
    output_dir: str | Path,
    start: str = "2024-09-11T00:00:00Z",
    end: str = "2024-09-16T23:00:00Z",
    fallback_soil_csv: str | Path | None = None,
) -> tuple[Path, Path, Path]:
    """Normalize manually downloaded ERA5-Land time-series ZIPs.

    Each node folder in `raw_dir` should contain one CDS ZIP with precipitation
    CSV and, if available, soil-water CSV. If soil water is absent, the function
    falls back to `fallback_soil_csv`.
    """

    raw = Path(raw_dir)
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    start_ts = pd.Timestamp(start, tz="UTC")
    end_ts = pd.Timestamp(end, tz="UTC")

    precip_rows: list[pd.DataFrame] = []
    soil_rows: list[pd.DataFrame] = []
    inventory_rows: list[dict[str, object]] = []

    fallback_soil = None
    if fallback_soil_csv and Path(fallback_soil_csv).exists():
        fallback_soil = pd.read_csv(fallback_soil_csv)
        fallback_soil["time"] = pd.to_datetime(fallback_soil["time"], utc=True, errors="coerce")

    for node_dir in sorted(item for item in raw.iterdir() if item.is_dir()):
        node_id = node_dir.name
        zip_files = sorted(node_dir.glob("*.zip"))
        if not zip_files:
            continue
        zip_path = zip_files[0]
        precip = _read_member(zip_path, "precipitation")
        if precip is None or "tp" not in precip.columns:
            inventory_rows.append(
                {
                    "node_id": node_id,
                    "zip_path": str(zip_path),
                    "precipitation": "missing",
                    "soil": "not_checked",
                }
            )
            continue

        precip["time"] = pd.to_datetime(precip["valid_time"], utc=True, errors="coerce")
        precip = precip[(precip["time"] >= start_ts) & (precip["time"] <= end_ts)].copy()
        precip_rows.append(
            pd.DataFrame(
                {
                    "time": precip["time"].dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "catchment_id": node_id,
                    "precip_mm": pd.to_numeric(precip["tp"], errors="coerce") * 1000.0,
                    "source": "CDS ERA5-Land time-series",
                }
            )
        )

        soil = _read_member(zip_path, "soil")
        soil_source = "missing"
        if soil is not None and {"swvl1", "swvl2", "swvl3", "swvl4"}.issubset(soil.columns):
            soil["time"] = pd.to_datetime(soil["valid_time"], utc=True, errors="coerce")
            soil = soil[(soil["time"] >= start_ts) & (soil["time"] <= end_ts)].copy()
            mean_vwc = soil[["swvl1", "swvl2", "swvl3", "swvl4"]].apply(
                pd.to_numeric, errors="coerce"
            ).mean(axis=1)
            soil_rows.append(
                pd.DataFrame(
                    {
                        "time": soil["time"].dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
                        "catchment_id": node_id,
                        "soil_saturation": (mean_vwc / 0.45).clip(0, 1),
                        "soil_moisture_mean_m3m3": mean_vwc,
                        "source": "CDS ERA5-Land soil water",
                    }
                )
            )
            soil_source = "ERA5-Land soil water"
        elif fallback_soil is not None:
            fallback_node = fallback_soil[fallback_soil["catchment_id"] == node_id].copy()
            fallback_node = fallback_node[
                (fallback_node["time"] >= start_ts) & (fallback_node["time"] <= end_ts)
            ]
            if not fallback_node.empty:
                soil_rows.append(
                    pd.DataFrame(
                        {
                            "time": fallback_node["time"].dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
                            "catchment_id": node_id,
                            "soil_saturation": fallback_node["soil_saturation"],
                            "source": "Fallback soil wetness; CDS ZIP had no swvl fields",
                        }
                    )
                )
                soil_source = "fallback soil wetness"

        inventory_rows.append(
            {
                "node_id": node_id,
                "zip_path": str(zip_path),
                "precipitation": "ok",
                "precip_rows": len(precip),
                "precip_total_mm": float(pd.to_numeric(precip["tp"], errors="coerce").sum() * 1000.0),
                "soil": soil_source,
            }
        )

    precip_path = out / "era5land_precipitation.csv"
    soil_path = out / "era5land_soil_moisture.csv"
    inventory_path = out / "era5land_inventory.csv"

    pd.concat(precip_rows, ignore_index=True).to_csv(precip_path, index=False)
    if soil_rows:
        pd.concat(soil_rows, ignore_index=True).to_csv(soil_path, index=False)
    else:
        pd.DataFrame(columns=["time", "catchment_id", "soil_saturation"]).to_csv(
            soil_path, index=False
        )
    pd.DataFrame(inventory_rows).to_csv(inventory_path, index=False)
    return precip_path, soil_path, inventory_path
