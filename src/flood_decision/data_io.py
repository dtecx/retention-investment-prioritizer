from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pandas as pd

from flood_decision.domain import CatchmentNode, RainfallScenario, Reservoir, RiverNetwork


def load_json(path: str | Path) -> dict[str, Any]:
    with Path(path).open("r", encoding="utf-8") as fh:
        return json.load(fh)


def save_json(path: str | Path, payload: Any) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, ensure_ascii=False)


def load_river_network(path: str | Path) -> RiverNetwork:
    payload = load_json(path)
    nodes = {
        item["id"]: CatchmentNode(
            id=item["id"],
            name=item["name"],
            upstream_ids=tuple(item.get("upstream_ids", [])),
            area_km2=float(item["area_km2"]),
            river_length_km=float(item["river_length_km"]),
            slope_m_per_km=float(item["slope_m_per_km"]),
            base_curve_number=float(item["base_curve_number"]),
            safe_peak_m3s=float(item["safe_peak_m3s"]),
            exposure_population=float(item.get("exposure_population", 0.0)),
            exposure_asset_m_eur=float(item.get("exposure_asset_m_eur", 0.0)),
            vulnerability=float(item.get("vulnerability", 1.0)),
            candidate_allowed=bool(item.get("candidate_allowed", True)),
            tags=tuple(item.get("tags", [])),
            settlements=tuple(item.get("settlements", [])),
            impervious_fraction=float(item.get("impervious_fraction", 0.0)),
            permeability_score=float(item.get("permeability_score", 0.5)),
            curve_number_delta=float(item.get("curve_number_delta", 0.0)),
            peak_calibration_factor=float(item.get("peak_calibration_factor", 1.0)),
        )
        for item in payload["nodes"]
    }
    reservoirs = tuple(
        Reservoir(
            id=item["id"],
            name=item["name"],
            node_id=item["node_id"],
            flood_storage_mcm=float(item["flood_storage_mcm"]),
            initial_fill_fraction=float(item.get("initial_fill_fraction", 0.0)),
            max_release_m3s=(
                float(item["max_release_m3s"])
                if item.get("max_release_m3s") is not None
                else None
            ),
            source_note=item.get("source_note", "fixture"),
        )
        for item in payload.get("reservoirs", [])
    )
    return RiverNetwork(nodes=nodes, reservoirs=reservoirs, metadata=payload.get("metadata", {}))


def river_network_to_dict(network: RiverNetwork) -> dict[str, Any]:
    nodes: list[dict[str, Any]] = []
    for node in network.nodes.values():
        nodes.append(
            {
                "id": node.id,
                "name": node.name,
                "upstream_ids": list(node.upstream_ids),
                "area_km2": node.area_km2,
                "river_length_km": node.river_length_km,
                "slope_m_per_km": node.slope_m_per_km,
                "base_curve_number": node.base_curve_number,
                "safe_peak_m3s": node.safe_peak_m3s,
                "exposure_population": node.exposure_population,
                "exposure_asset_m_eur": node.exposure_asset_m_eur,
                "vulnerability": node.vulnerability,
                "candidate_allowed": node.candidate_allowed,
                "tags": list(node.tags),
                "settlements": list(node.settlements),
                "impervious_fraction": node.impervious_fraction,
                "permeability_score": node.permeability_score,
                "curve_number_delta": node.curve_number_delta,
                "peak_calibration_factor": node.peak_calibration_factor,
            }
        )

    reservoirs = [
        {
            "id": reservoir.id,
            "name": reservoir.name,
            "node_id": reservoir.node_id,
            "flood_storage_mcm": reservoir.flood_storage_mcm,
            "initial_fill_fraction": reservoir.initial_fill_fraction,
            "max_release_m3s": reservoir.max_release_m3s,
            "source_note": reservoir.source_note,
        }
        for reservoir in network.reservoirs
    ]
    return {"metadata": network.metadata, "nodes": nodes, "reservoirs": reservoirs}


def save_river_network(path: str | Path, network: RiverNetwork) -> None:
    save_json(path, river_network_to_dict(network))


def load_rainfall_scenario(path: str | Path) -> RainfallScenario:
    item = load_json(path)
    return RainfallScenario(
        name=item["name"],
        rain_mm_120h=float(item["rain_mm_120h"]),
        rain_mm_72h=float(item["rain_mm_72h"]),
        duration_hours=float(item.get("duration_hours", 120)),
        soil_saturation=float(item["soil_saturation"]),
        source_note=item.get("source_note", "fixture"),
        satellite_sources=tuple(item.get("satellite_sources", [])),
        node_rain_mm_120h={
            key: float(value) for key, value in item.get("node_rain_mm_120h", {}).items()
        },
        node_rain_mm_72h={
            key: float(value) for key, value in item.get("node_rain_mm_72h", {}).items()
        },
        node_soil_saturation={
            key: float(value) for key, value in item.get("node_soil_saturation", {}).items()
        },
    )


def read_rpt_measurements(path: str | Path) -> pd.DataFrame:
    """Parse MPWiK-like fixed-width .rpt files from the provided data folder."""

    pattern = re.compile(
        r"^([0-9A-Fa-f-]{36})\s+"
        r"(\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2}(?:\.\d+)?)\s+"
        r"([-+]?\d+(?:[,.]\d+)?)"
    )
    rows: list[dict[str, object]] = []
    with Path(path).open("r", encoding="utf-8-sig") as fh:
        for line in fh:
            match = pattern.match(line.strip())
            if not match:
                continue
            tag_uid, timestamp, value = match.groups()
            rows.append(
                {
                    "TagUID": tag_uid,
                    "Timestamp": timestamp,
                    "ValueFloat": float(value.replace(",", ".")),
                }
            )

    df = pd.DataFrame(rows, columns=["TagUID", "Timestamp", "ValueFloat"])
    df["Timestamp"] = pd.to_datetime(df["Timestamp"], errors="coerce")
    return df.dropna(subset=["Timestamp", "ValueFloat"]).reset_index(drop=True)


def read_measurement_description(path: str | Path) -> pd.DataFrame:
    df = pd.read_excel(path)
    expected = {"ID", "Location", "Parameter", "Unit"}
    missing = expected.difference(df.columns)
    if missing:
        raise ValueError(f"Missing columns in measurement description: {sorted(missing)}")
    return df


def read_waterly_csv(path: str | Path) -> pd.DataFrame:
    df = pd.read_csv(path, sep=";")
    if "Czas (GMT+0)" in df.columns:
        df["timestamp"] = pd.to_datetime(df["Czas (GMT+0)"], errors="coerce")
    return df


def write_rankings_csv(path: str | Path, rows: list[dict[str, Any]]) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(target, index=False)
