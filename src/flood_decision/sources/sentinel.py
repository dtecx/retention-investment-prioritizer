from __future__ import annotations

import json
from pathlib import Path
from typing import Any


SENTINEL_1_OVERVIEW = "https://www.esa.int/Applications/Observing_the_Earth/Copernicus/Sentinel-1"
COPERNICUS_EMS = "https://emergency.copernicus.eu/"


def read_flood_extent_geojson(path: str | Path) -> dict[str, Any]:
    """Read a Sentinel-1/CEMS flood extent GeoJSON without GIS dependencies."""

    with Path(path).open("r", encoding="utf-8") as fh:
        payload = json.load(fh)
    if payload.get("type") != "FeatureCollection":
        raise ValueError("Expected a GeoJSON FeatureCollection")
    return payload


def area_proxy_from_geojson(path: str | Path) -> dict[str, float]:
    """Estimate flooded area from properties if the provider included area fields.

    A true polygon area calculation needs a GIS library. For the MVP, prefer
    Copernicus EMS products with an `area_km2`, `area_ha`, or similar property.
    """

    payload = read_flood_extent_geojson(path)
    area_km2 = 0.0
    feature_count = 0
    for feature in payload.get("features", []):
        feature_count += 1
        props = feature.get("properties") or {}
        if "area_km2" in props:
            area_km2 += float(props["area_km2"])
        elif "area_ha" in props:
            area_km2 += float(props["area_ha"]) / 100.0
        elif "area_m2" in props:
            area_km2 += float(props["area_m2"]) / 1_000_000.0
    return {"feature_count": float(feature_count), "area_km2": area_km2}


def source_notes() -> dict[str, str]:
    return {
        "Sentinel-1 overview": SENTINEL_1_OVERVIEW,
        "Copernicus EMS": COPERNICUS_EMS,
        "use_in_model": "observed flood extent validation and event replay",
    }
