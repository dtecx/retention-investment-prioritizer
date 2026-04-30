from __future__ import annotations

from dataclasses import replace
import random
from pathlib import Path
from statistics import mean
from typing import Any

import pandas as pd

from flood_decision.data_io import load_rainfall_scenario, load_river_network
from flood_decision.domain import CatchmentNode, RainfallScenario, RiverNetwork
from flood_decision.model.ranking import RetentionPolicy, best_result_per_node, rank_retention_candidates


def _clamp(value: float, lower: float, upper: float) -> float:
    return max(lower, min(value, upper))


def _perturb_scenario(
    scenario: RainfallScenario,
    *,
    rainfall_factor: float,
    soil_delta: float,
) -> RainfallScenario:
    return replace(
        scenario,
        name=f"{scenario.name} uncertainty sample",
        rain_mm_120h=scenario.rain_mm_120h * rainfall_factor,
        rain_mm_72h=scenario.rain_mm_72h * rainfall_factor,
        soil_saturation=_clamp(scenario.soil_saturation + soil_delta, 0.02, 0.98),
        node_rain_mm_120h={
            node_id: value * rainfall_factor
            for node_id, value in scenario.node_rain_mm_120h.items()
        },
        node_rain_mm_72h={
            node_id: value * rainfall_factor
            for node_id, value in scenario.node_rain_mm_72h.items()
        },
        node_soil_saturation={
            node_id: _clamp(value + soil_delta, 0.02, 0.98)
            for node_id, value in scenario.node_soil_saturation.items()
        },
    )


def _perturb_network(
    network: RiverNetwork,
    *,
    peak_factor: float,
) -> RiverNetwork:
    nodes: dict[str, CatchmentNode] = {}
    for node_id, node in network.nodes.items():
        nodes[node_id] = replace(
            node,
            peak_calibration_factor=_clamp(
                node.peak_calibration_factor * peak_factor,
                0.05,
                20.0,
            ),
        )
    return replace(network, nodes=nodes)


def _perturb_policy(
    policy: RetentionPolicy,
    *,
    cost_factor: float,
) -> RetentionPolicy:
    return replace(
        policy,
        base_site_cost_m_eur=policy.base_site_cost_m_eur * cost_factor,
        storage_cost_m_eur_per_mcm=policy.storage_cost_m_eur_per_mcm * cost_factor,
    )


def _percentile(values: list[float], q: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    position = (len(ordered) - 1) * q
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    fraction = position - lower
    return ordered[lower] * (1.0 - fraction) + ordered[upper] * fraction


def analyze_ranking_uncertainty(
    *,
    network_path: str | Path,
    scenario_path: str | Path,
    output_dir: str | Path,
    storage_options: list[float],
    samples: int = 200,
    seed: int = 42,
    rainfall_uncertainty_fraction: float = 0.15,
    soil_uncertainty_delta: float = 0.08,
    peak_uncertainty_fraction: float = 0.20,
    cost_uncertainty_fraction: float = 0.25,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Replay candidate ranking under coarse MVP input uncertainty.

    This is a screening confidence check. The perturbations represent plausible
    satellite forcing, calibration, and cost spread, not a hydrological ensemble.
    """

    network = load_river_network(network_path)
    scenario = load_rainfall_scenario(scenario_path)
    base_policy = RetentionPolicy.from_network(network)
    rng = random.Random(seed)

    sample_rows: list[dict[str, Any]] = []
    by_node: dict[str, list[dict[str, Any]]] = {}

    for sample_id in range(samples):
        rainfall_factor = rng.uniform(
            1.0 - rainfall_uncertainty_fraction,
            1.0 + rainfall_uncertainty_fraction,
        )
        soil_delta = rng.uniform(-soil_uncertainty_delta, soil_uncertainty_delta)
        peak_factor = rng.uniform(
            1.0 - peak_uncertainty_fraction,
            1.0 + peak_uncertainty_fraction,
        )
        cost_factor = rng.uniform(
            1.0 - cost_uncertainty_fraction,
            1.0 + cost_uncertainty_fraction,
        )

        perturbed_network = _perturb_network(network, peak_factor=peak_factor)
        perturbed_scenario = _perturb_scenario(
            scenario,
            rainfall_factor=rainfall_factor,
            soil_delta=soil_delta,
        )
        perturbed_policy = _perturb_policy(base_policy, cost_factor=cost_factor)
        best = best_result_per_node(
            rank_retention_candidates(
                perturbed_network,
                perturbed_scenario,
                storage_options_mcm=storage_options,
                policy=perturbed_policy,
            )
        )

        top_node = best[0].node_id if best else ""
        for rank, result in enumerate(best, start=1):
            row = {
                "sample_id": sample_id,
                "rank": rank,
                "node_id": result.node_id,
                "node_name": result.node_name,
                "storage_mcm": result.storage_mcm,
                "priority_score": result.priority_score,
                "risk_reduction": result.risk_reduction,
                "estimated_cost_m_eur": result.estimated_cost_m_eur,
                "protected_settlement_count": result.protected_settlement_count,
                "protected_population": result.protected_population,
                "is_top_candidate": result.node_id == top_node,
                "rainfall_factor": rainfall_factor,
                "soil_delta": soil_delta,
                "peak_factor": peak_factor,
                "cost_factor": cost_factor,
            }
            sample_rows.append(row)
            by_node.setdefault(result.node_id, []).append(row)

    summary_rows: list[dict[str, Any]] = []
    for node_id, rows in by_node.items():
        scores = [float(row["priority_score"]) for row in rows]
        reductions = [float(row["risk_reduction"]) for row in rows]
        ranks = [int(row["rank"]) for row in rows]
        storages = [float(row["storage_mcm"]) for row in rows]
        top_count = sum(1 for row in rows if row["is_top_candidate"])
        summary_rows.append(
            {
                "node_id": node_id,
                "node_name": str(rows[0]["node_name"]),
                "top_candidate_share": top_count / max(samples, 1),
                "mean_rank": mean(ranks),
                "best_rank": min(ranks),
                "worst_rank": max(ranks),
                "mean_priority_score": mean(scores),
                "priority_score_p10": _percentile(scores, 0.10),
                "priority_score_p90": _percentile(scores, 0.90),
                "mean_risk_reduction": mean(reductions),
                "risk_reduction_p10": _percentile(reductions, 0.10),
                "risk_reduction_p90": _percentile(reductions, 0.90),
                "mean_selected_storage_mcm": mean(storages),
                "samples_present": len(rows),
            }
        )

    samples_df = pd.DataFrame(sample_rows)
    summary_df = pd.DataFrame(summary_rows).sort_values(
        ["top_candidate_share", "mean_rank", "mean_priority_score"],
        ascending=[False, True, False],
    )

    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    samples_df.to_csv(out / "uncertainty_samples.csv", index=False)
    summary_df.to_csv(out / "uncertainty_summary.csv", index=False)
    return summary_df, samples_df
