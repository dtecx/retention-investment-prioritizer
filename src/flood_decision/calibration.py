from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import pandas as pd

from flood_decision.data_io import save_river_network
from flood_decision.domain import RainfallScenario, RiverNetwork
from flood_decision.model.network import run_network, topological_order
from flood_decision.model.runoff import clamp


def _first_existing_column(df: pd.DataFrame, candidates: tuple[str, ...]) -> str | None:
    for candidate in candidates:
        if candidate in df.columns:
            return candidate
    return None


def read_peak_targets(
    path: str | Path,
    *,
    source: str,
) -> dict[str, dict[str, Any]]:
    df = pd.read_csv(path)
    if "catchment_id" in df.columns and "node_id" not in df.columns:
        df = df.rename(columns={"catchment_id": "node_id"})
    if "node_id" not in df.columns:
        raise ValueError(f"{path} must contain node_id or catchment_id")

    peak_col = _first_existing_column(
        df,
        (
            "observed_peak_m3s",
            "observed_peak_flow_m3s",
            "peak_flow_m3s",
            "peak_dis24_m3s",
            "discharge_m3s",
        ),
    )
    if peak_col is None:
        raise ValueError(f"{path} does not contain a recognized peak-flow column")

    out: dict[str, dict[str, Any]] = {}
    for _, row in df.iterrows():
        node_id = str(row["node_id"])
        peak = pd.to_numeric(row.get(peak_col), errors="coerce")
        if pd.isna(peak) or float(peak) <= 0:
            continue
        previous = out.get(node_id)
        if previous is None or float(peak) > float(previous["target_peak_m3s"]):
            out[node_id] = {
                "target_peak_m3s": float(peak),
                "source": source,
                "column": peak_col,
            }
    return out


def read_flood_evidence(path: str | Path) -> dict[str, dict[str, float]]:
    df = pd.read_csv(path)
    if "node_id" not in df.columns:
        raise ValueError(f"{path} must contain node_id")
    out: dict[str, dict[str, float]] = {}
    for _, row in df.iterrows():
        node_id = str(row["node_id"])
        out[node_id] = {
            "max_flooded_area_ha": float(row.get("max_flooded_area_ha", 0) or 0),
            "max_flood_extent_ha": float(row.get("max_flood_extent_ha", 0) or 0),
            "max_affected_population": float(
                row.get("max_affected_population", 0) or 0
            ),
            "evidence_score": float(row.get("evidence_score", 0) or 0),
        }
    return out


def _evidence_multipliers(
    flood_evidence: dict[str, dict[str, float]],
) -> dict[str, float]:
    if not flood_evidence:
        return {}
    max_area = max(
        (
            max(item.get("max_flooded_area_ha", 0), item.get("max_flood_extent_ha", 0))
            for item in flood_evidence.values()
        ),
        default=0.0,
    )
    max_population = max(
        (item.get("max_affected_population", 0) for item in flood_evidence.values()),
        default=0.0,
    )

    multipliers: dict[str, float] = {}
    for node_id, item in flood_evidence.items():
        if item.get("evidence_score", 0) > 0:
            score = clamp(item["evidence_score"], 0.0, 1.0)
        else:
            area = max(item.get("max_flooded_area_ha", 0), item.get("max_flood_extent_ha", 0))
            area_score = area / max(max_area, 1.0)
            population_score = item.get("max_affected_population", 0) / max(
                max_population,
                1.0,
            )
            score = clamp(0.65 * area_score + 0.35 * population_score, 0.0, 1.0)
        multipliers[node_id] = 1.0 + 0.35 * score
    return multipliers


def calibrate_network(
    *,
    network: RiverNetwork,
    scenario: RainfallScenario,
    observed_peaks_csv: str | Path | None = None,
    glofas_summary_csv: str | Path | None = None,
    flood_evidence_csv: str | Path | None = None,
    safe_peak_fraction: float = 0.72,
    min_peak_factor: float = 0.10,
    max_peak_factor: float = 8.0,
) -> tuple[RiverNetwork, list[dict[str, Any]]]:
    """Calibrate a screening network against gauges, GloFAS, and flood evidence.

    Ground gauges are preferred for peak calibration. GloFAS fills gaps where no
    gauge target is available. Flood evidence adjusts vulnerability/exposure
    sensitivity, not hydrological routing.
    """

    states = run_network(network, scenario)
    targets: dict[str, dict[str, Any]] = {}
    if observed_peaks_csv:
        targets.update(read_peak_targets(observed_peaks_csv, source="observed"))
    if glofas_summary_csv:
        for node_id, target in read_peak_targets(
            glofas_summary_csv,
            source="glofas",
        ).items():
            targets.setdefault(node_id, target)

    flood_evidence = (
        read_flood_evidence(flood_evidence_csv) if flood_evidence_csv else {}
    )
    vulnerability_multipliers = _evidence_multipliers(flood_evidence)

    new_nodes = {}
    report: list[dict[str, Any]] = []
    for node_id, node in network.nodes.items():
        target = targets.get(node_id)
        safe_peak = node.safe_peak_m3s

        if target:
            if str(target["source"]) == "observed":
                safe_peak = max(1.0, float(target["target_peak_m3s"]) * safe_peak_fraction)

        vulnerability_multiplier = vulnerability_multipliers.get(node_id, 1.0)
        new_nodes[node_id] = replace(
            node,
            safe_peak_m3s=safe_peak,
            vulnerability=node.vulnerability * vulnerability_multiplier,
        )

    # Peak factors must be calibrated upstream-to-downstream. A factor on an
    # upstream gauge changes all downstream inflows, so downstream corrections
    # need to see the already-adjusted network.
    for node_id in topological_order(network):
        target = targets.get(node_id)
        if not target:
            continue
        current_network = RiverNetwork(
            nodes=new_nodes,
            reservoirs=network.reservoirs,
            metadata=network.metadata,
        )
        current_state = run_network(current_network, scenario)[node_id]
        target_peak = float(target["target_peak_m3s"])
        current_factor = new_nodes[node_id].peak_calibration_factor
        correction = target_peak / max(current_state.outflow_peak_m3s, 1e-6)
        new_factor = clamp(
            current_factor * correction,
            min_peak_factor,
            max_peak_factor,
        )
        new_nodes[node_id] = replace(
            new_nodes[node_id],
            peak_calibration_factor=new_factor,
        )

    final_states = run_network(
        RiverNetwork(nodes=new_nodes, reservoirs=network.reservoirs, metadata=network.metadata),
        scenario,
    )
    for node_id, node in network.nodes.items():
        target = targets.get(node_id)
        target_peak = float(target["target_peak_m3s"]) if target else None
        target_source = str(target["source"]) if target else None
        state = states[node_id]
        final_state = final_states[node_id]
        report.append(
            {
                "node_id": node_id,
                "node_name": node.name,
                "target_source": target_source or "",
                "target_peak_m3s": target_peak,
                "model_peak_before_m3s": state.outflow_peak_m3s,
                "model_peak_after_m3s": final_state.outflow_peak_m3s,
                "peak_calibration_factor": new_nodes[node_id].peak_calibration_factor,
                "safe_peak_m3s_before": node.safe_peak_m3s,
                "safe_peak_m3s_after": new_nodes[node_id].safe_peak_m3s,
                "vulnerability_before": node.vulnerability,
                "vulnerability_after": new_nodes[node_id].vulnerability,
                "flood_evidence_multiplier": vulnerability_multipliers.get(node_id, 1.0),
            }
        )

    metadata = dict(network.metadata)
    calibration_runs = list(metadata.get("calibration_runs", []))
    calibration_runs.append(
        {
            "scenario": scenario.name,
            "observed_peaks_csv": str(observed_peaks_csv) if observed_peaks_csv else None,
            "glofas_summary_csv": str(glofas_summary_csv) if glofas_summary_csv else None,
            "flood_evidence_csv": str(flood_evidence_csv) if flood_evidence_csv else None,
            "safe_peak_fraction": safe_peak_fraction,
            "min_peak_factor": min_peak_factor,
            "max_peak_factor": max_peak_factor,
            "note": (
                "Screening calibration: gauges set peak factors and warning/safe "
                "thresholds; GloFAS fills ungauged nodes; flood evidence adjusts "
                "vulnerability sensitivity."
            ),
        }
    )
    metadata["calibration_runs"] = calibration_runs
    return RiverNetwork(
        nodes=new_nodes,
        reservoirs=network.reservoirs,
        metadata=metadata,
    ), report


def calibrate_network_to_json(
    *,
    network: RiverNetwork,
    scenario: RainfallScenario,
    output_json: str | Path,
    report_csv: str | Path | None = None,
    observed_peaks_csv: str | Path | None = None,
    glofas_summary_csv: str | Path | None = None,
    flood_evidence_csv: str | Path | None = None,
    safe_peak_fraction: float = 0.72,
    min_peak_factor: float = 0.10,
    max_peak_factor: float = 8.0,
) -> tuple[RiverNetwork, list[dict[str, Any]]]:
    calibrated, report = calibrate_network(
        network=network,
        scenario=scenario,
        observed_peaks_csv=observed_peaks_csv,
        glofas_summary_csv=glofas_summary_csv,
        flood_evidence_csv=flood_evidence_csv,
        safe_peak_fraction=safe_peak_fraction,
        min_peak_factor=min_peak_factor,
        max_peak_factor=max_peak_factor,
    )
    save_river_network(output_json, calibrated)
    if report_csv:
        Path(report_csv).parent.mkdir(parents=True, exist_ok=True)
        pd.DataFrame(report).to_csv(report_csv, index=False)
    return calibrated, report
