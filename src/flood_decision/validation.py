from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from flood_decision.data_io import (
    load_rainfall_scenario,
    load_river_network,
    write_rankings_csv,
)
from flood_decision.model.network import run_network, total_risk
from flood_decision.model.ranking import best_result_per_node, rank_retention_candidates


def _resolve_path(value: object, *, base_dir: Path) -> Path | None:
    if value is None or pd.isna(value) or str(value).strip() == "":
        return None
    path = Path(str(value))
    if path.is_absolute():
        return path
    return (base_dir / path).resolve()


def _parse_storage_options(raw: str) -> list[float]:
    return [float(item.strip()) for item in raw.split(",") if item.strip()]


def _observed_peak_rows(
    *,
    observed_csv: Path | None,
    states,
) -> list[dict[str, Any]]:
    if observed_csv is None or not observed_csv.exists():
        return []
    observed = pd.read_csv(observed_csv)
    if "catchment_id" in observed.columns and "node_id" not in observed.columns:
        observed = observed.rename(columns={"catchment_id": "node_id"})
    if "node_id" not in observed.columns:
        return []
    peak_col = None
    for column in ("observed_peak_m3s", "observed_peak_flow_m3s", "peak_flow_m3s"):
        if column in observed.columns:
            peak_col = column
            break
    if peak_col is None:
        return []

    rows: list[dict[str, Any]] = []
    for _, item in observed.iterrows():
        node_id = str(item["node_id"])
        if node_id not in states:
            continue
        observed_peak = pd.to_numeric(item.get(peak_col), errors="coerce")
        if pd.isna(observed_peak) or float(observed_peak) <= 0:
            continue
        model_peak = states[node_id].outflow_peak_m3s
        rows.append(
            {
                "node_id": node_id,
                "observed_peak_m3s": float(observed_peak),
                "model_peak_m3s": model_peak,
                "absolute_error_m3s": abs(model_peak - float(observed_peak)),
                "absolute_percent_error": abs(model_peak - float(observed_peak))
                / max(float(observed_peak), 1.0),
            }
        )
    return rows


def validate_event_catalog(
    *,
    network_path: str | Path,
    events_csv: str | Path,
    output_dir: str | Path,
    storage_options: str = "10,25,50,100",
    limit: int = 10,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    network = load_river_network(network_path)
    events_path = Path(events_csv)
    base_dir = events_path.parent
    events = pd.read_csv(events_path)
    storage = _parse_storage_options(storage_options)

    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)

    summary_rows: list[dict[str, Any]] = []
    peak_rows: list[dict[str, Any]] = []

    for _, event in events.iterrows():
        event_id = str(event.get("event_id", "event")).strip()
        scenario_path = _resolve_path(event.get("scenario_path"), base_dir=base_dir)
        if scenario_path is None:
            raise ValueError(f"Event {event_id} has no scenario_path")
        observed_path = _resolve_path(event.get("observed_peaks_csv"), base_dir=base_dir)
        expected_top = str(event.get("expected_top_node_id", "") or "").strip()

        scenario = load_rainfall_scenario(scenario_path)
        states = run_network(network, scenario)
        all_results = rank_retention_candidates(
            network,
            scenario,
            storage_options_mcm=storage,
        )
        best_results = best_result_per_node(all_results)
        top = best_results[0] if best_results else None
        event_dir = out / event_id
        event_dir.mkdir(parents=True, exist_ok=True)
        write_rankings_csv(
            event_dir / "ranking_best_by_node.csv",
            [item.__dict__ for item in best_results[:limit]],
        )

        event_peak_rows = _observed_peak_rows(
            observed_csv=observed_path,
            states=states,
        )
        for row in event_peak_rows:
            row["event_id"] = event_id
        peak_rows.extend(event_peak_rows)
        mean_peak_ape = (
            sum(row["absolute_percent_error"] for row in event_peak_rows)
            / len(event_peak_rows)
            if event_peak_rows
            else None
        )

        summary_rows.append(
            {
                "event_id": event_id,
                "scenario_path": str(scenario_path),
                "scenario_name": scenario.name,
                "baseline_total_risk": total_risk(states),
                "top_node_id": top.node_id if top else "",
                "top_node_name": top.node_name if top else "",
                "top_storage_mcm": top.storage_mcm if top else None,
                "top_priority_score": top.priority_score if top else None,
                "expected_top_node_id": expected_top,
                "expected_top_match": bool(expected_top and top and top.node_id == expected_top),
                "observed_peak_nodes": len(event_peak_rows),
                "mean_peak_absolute_percent_error": mean_peak_ape,
            }
        )

    pd.DataFrame(summary_rows).to_csv(out / "event_summary.csv", index=False)
    pd.DataFrame(peak_rows).to_csv(out / "event_peak_validation.csv", index=False)
    return summary_rows, peak_rows
