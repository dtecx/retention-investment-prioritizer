from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from flood_decision.data_io import load_json, save_json, save_river_network
from flood_decision.domain import CatchmentNode, Reservoir, RiverNetwork


LIST_SEPARATOR = ";"


def _is_missing(value: object) -> bool:
    return value is None or (isinstance(value, float) and pd.isna(value))


def _split_list(value: object) -> tuple[str, ...]:
    if _is_missing(value):
        return ()
    return tuple(
        item.strip()
        for item in str(value).split(LIST_SEPARATOR)
        if item and item.strip()
    )


def _float(row: pd.Series, column: str, default: float = 0.0) -> float:
    value = row.get(column, default)
    if _is_missing(value) or value == "":
        return default
    return float(value)


def _bool(row: pd.Series, column: str, default: bool = True) -> bool:
    value = row.get(column, default)
    if _is_missing(value) or value == "":
        return default
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes", "y", "tak"}


def build_network_from_csv(
    *,
    nodes_csv: str | Path,
    reservoirs_csv: str | Path | None = None,
    metadata_json: str | Path | None = None,
) -> RiverNetwork:
    nodes_df = pd.read_csv(nodes_csv)
    required = {
        "id",
        "name",
        "area_km2",
        "river_length_km",
        "slope_m_per_km",
        "base_curve_number",
        "safe_peak_m3s",
    }
    missing = required.difference(nodes_df.columns)
    if missing:
        raise ValueError(f"Missing required node columns: {sorted(missing)}")

    nodes: dict[str, CatchmentNode] = {}
    for _, row in nodes_df.iterrows():
        node_id = str(row["id"]).strip()
        nodes[node_id] = CatchmentNode(
            id=node_id,
            name=str(row["name"]),
            upstream_ids=_split_list(row.get("upstream_ids")),
            area_km2=_float(row, "area_km2"),
            river_length_km=_float(row, "river_length_km"),
            slope_m_per_km=_float(row, "slope_m_per_km"),
            base_curve_number=_float(row, "base_curve_number"),
            safe_peak_m3s=_float(row, "safe_peak_m3s"),
            exposure_population=_float(row, "exposure_population"),
            exposure_asset_m_eur=_float(row, "exposure_asset_m_eur"),
            vulnerability=_float(row, "vulnerability", 1.0),
            candidate_allowed=_bool(row, "candidate_allowed", True),
            tags=_split_list(row.get("tags")),
            settlements=_split_list(row.get("settlements")),
            impervious_fraction=_float(row, "impervious_fraction", 0.0),
            permeability_score=_float(row, "permeability_score", 0.5),
            curve_number_delta=_float(row, "curve_number_delta", 0.0),
            peak_calibration_factor=_float(row, "peak_calibration_factor", 1.0),
        )

    reservoirs: list[Reservoir] = []
    if reservoirs_csv and Path(reservoirs_csv).exists():
        reservoirs_df = pd.read_csv(reservoirs_csv)
        required_reservoir = {"id", "name", "node_id", "flood_storage_mcm"}
        missing_reservoir = required_reservoir.difference(reservoirs_df.columns)
        if missing_reservoir:
            raise ValueError(
                f"Missing required reservoir columns: {sorted(missing_reservoir)}"
            )
        for _, row in reservoirs_df.iterrows():
            reservoirs.append(
                Reservoir(
                    id=str(row["id"]).strip(),
                    name=str(row["name"]),
                    node_id=str(row["node_id"]).strip(),
                    flood_storage_mcm=_float(row, "flood_storage_mcm"),
                    initial_fill_fraction=_float(row, "initial_fill_fraction", 0.0),
                    max_release_m3s=(
                        _float(row, "max_release_m3s")
                        if not _is_missing(row.get("max_release_m3s"))
                        and str(row.get("max_release_m3s")).strip() != ""
                        else None
                    ),
                    source_note=str(row.get("source_note", "csv import")),
                )
            )

    metadata: dict[str, Any] = {}
    if metadata_json and Path(metadata_json).exists():
        metadata = load_json(metadata_json)
    metadata.setdefault("source_schema", "flood_decision_basin_csv_v1")
    metadata.setdefault(
        "schema_note",
        "Nodes/reservoirs imported from CSV so this basin can be swapped for another river.",
    )
    return RiverNetwork(nodes=nodes, reservoirs=tuple(reservoirs), metadata=metadata)


def write_basin_template(output_dir: str | Path) -> tuple[Path, Path, Path]:
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    nodes_path = out / "nodes_template.csv"
    reservoirs_path = out / "reservoirs_template.csv"
    metadata_path = out / "metadata_template.json"

    pd.DataFrame(
        [
            {
                "id": "upper_reach",
                "name": "Upper example reach",
                "upstream_ids": "",
                "area_km2": 120,
                "river_length_km": 25,
                "slope_m_per_km": 4.2,
                "base_curve_number": 72,
                "safe_peak_m3s": 180,
                "exposure_population": 5000,
                "exposure_asset_m_eur": 80,
                "vulnerability": 1.0,
                "candidate_allowed": True,
                "tags": "tributary_source",
                "settlements": "Town A;Town B",
                "impervious_fraction": 0.08,
                "permeability_score": 0.62,
                "curve_number_delta": 0,
                "peak_calibration_factor": 1.0,
            },
            {
                "id": "downstream_reach",
                "name": "Downstream example reach",
                "upstream_ids": "upper_reach",
                "area_km2": 90,
                "river_length_km": 18,
                "slope_m_per_km": 1.6,
                "base_curve_number": 75,
                "safe_peak_m3s": 240,
                "exposure_population": 25000,
                "exposure_asset_m_eur": 500,
                "vulnerability": 1.15,
                "candidate_allowed": False,
                "tags": "urban_downstream",
                "settlements": "City C",
                "impervious_fraction": 0.28,
                "permeability_score": 0.35,
                "curve_number_delta": 0,
                "peak_calibration_factor": 1.0,
            },
        ]
    ).to_csv(nodes_path, index=False)

    pd.DataFrame(
        [
            {
                "id": "existing_reservoir",
                "name": "Existing reservoir",
                "node_id": "downstream_reach",
                "flood_storage_mcm": 12,
                "initial_fill_fraction": 0.25,
                "max_release_m3s": 160,
                "source_note": "example",
            }
        ]
    ).to_csv(reservoirs_path, index=False)

    save_json(
        metadata_path,
        {
            "name": "Example basin",
            "purpose": "Template for importing another river into Retention Investment Prioritizer.",
            "model_parameters": {
                "channel_attenuation": 0.88,
                "retention_peak_reduction_factor": 0.88,
                "min_outflow_peak_fraction": 0.08,
                "safe_volume_factor": 0.38,
            },
        },
    )
    return nodes_path, reservoirs_path, metadata_path


def build_network_json_from_csv(
    *,
    nodes_csv: str | Path,
    output_json: str | Path,
    reservoirs_csv: str | Path | None = None,
    metadata_json: str | Path | None = None,
) -> RiverNetwork:
    network = build_network_from_csv(
        nodes_csv=nodes_csv,
        reservoirs_csv=reservoirs_csv,
        metadata_json=metadata_json,
    )
    save_river_network(output_json, network)
    return network
