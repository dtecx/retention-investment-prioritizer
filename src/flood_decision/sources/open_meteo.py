from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import pandas as pd


OPEN_METEO_ARCHIVE_API = "https://archive-api.open-meteo.com/v1/archive"
OPEN_METEO_DOCS = "https://open-meteo.com/en/docs/historical-weather-api"


def download_archive_point(
    *,
    latitude: float,
    longitude: float,
    start_date: str,
    end_date: str,
    model: str = "era5",
) -> dict:
    params = {
        "latitude": latitude,
        "longitude": longitude,
        "start_date": start_date,
        "end_date": end_date,
        "hourly": ",".join(
            [
                "precipitation",
                "rain",
                "soil_moisture_0_to_7cm",
                "soil_moisture_7_to_28cm",
                "soil_moisture_28_to_100cm",
                "soil_moisture_100_to_255cm",
            ]
        ),
        "timezone": "UTC",
        "models": model,
    }
    url = f"{OPEN_METEO_ARCHIVE_API}?{urlencode(params)}"
    req = Request(url, headers={"User-Agent": "flood-decision-hackathon/0.1"})
    with urlopen(req, timeout=60) as response:
        payload = json.loads(response.read().decode("utf-8"))
    payload["_request_url"] = url
    return payload


def download_nodes_archive(
    *,
    coordinates_csv: str | Path,
    start_date: str,
    end_date: str,
    output_dir: str | Path,
    model: str = "era5",
) -> tuple[Path, Path]:
    coords = pd.read_csv(coordinates_csv)
    output = Path(output_dir)
    raw_dir = output / "raw_json"
    raw_dir.mkdir(parents=True, exist_ok=True)

    precip_rows: list[dict[str, object]] = []
    soil_rows: list[dict[str, object]] = []

    for _, row in coords.iterrows():
        node_id = row["node_id"]
        payload = download_archive_point(
            latitude=float(row["latitude"]),
            longitude=float(row["longitude"]),
            start_date=start_date,
            end_date=end_date,
            model=model,
        )
        (raw_dir / f"{node_id}.json").write_text(
            json.dumps(payload, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

        hourly = payload["hourly"]
        for idx, time_value in enumerate(hourly["time"]):
            precip_rows.append(
                {
                    "time": f"{time_value}:00Z" if len(time_value) == 16 else time_value,
                    "catchment_id": node_id,
                    "precip_mm": hourly["precipitation"][idx],
                    "rain_mm": hourly["rain"][idx],
                    "source_model": model,
                }
            )
            moisture_values = [
                hourly.get("soil_moisture_0_to_7cm", [None])[idx],
                hourly.get("soil_moisture_7_to_28cm", [None])[idx],
                hourly.get("soil_moisture_28_to_100cm", [None])[idx],
                hourly.get("soil_moisture_100_to_255cm", [None])[idx],
            ]
            numeric = [float(value) for value in moisture_values if value is not None]
            mean_vwc = sum(numeric) / len(numeric) if numeric else None
            # Convert volumetric water content to a flood-model wetness proxy.
            # Generic mineral-soil porosity is around 0.45 m3/m3; this is a
            # screening approximation until local soil hydraulic properties exist.
            saturation = None if mean_vwc is None else max(0.0, min(1.0, mean_vwc / 0.45))
            soil_rows.append(
                {
                    "time": f"{time_value}:00Z" if len(time_value) == 16 else time_value,
                    "catchment_id": node_id,
                    "soil_saturation": saturation,
                    "soil_moisture_mean_m3m3": mean_vwc,
                    "source_model": model,
                }
            )

    precip_path = output / "open_meteo_precipitation.csv"
    soil_path = output / "open_meteo_soil_moisture.csv"
    pd.DataFrame(precip_rows).to_csv(precip_path, index=False)
    pd.DataFrame(soil_rows).to_csv(soil_path, index=False)
    return precip_path, soil_path


def source_notes() -> dict[str, str]:
    return {
        "Open-Meteo historical API": OPEN_METEO_DOCS,
        "use_in_model": "no-auth ERA5-like precipitation and soil moisture forcing for hackathon prototyping",
        "caveat": "Use official Copernicus CDS/EWDS downloads for final authoritative Copernicus forcing if credentials are available.",
    }
