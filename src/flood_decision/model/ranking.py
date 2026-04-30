from __future__ import annotations

from dataclasses import dataclass
import math

from flood_decision.domain import CatchmentNode
from flood_decision.domain import RainfallScenario, RankingResult, RiverNetwork, VirtualRetention
from flood_decision.model.network import (
    contributing_area,
    downstream_closure,
    downstream_exposure,
    downstream_settlements,
    run_network,
    total_risk,
)


@dataclass(frozen=True)
class RetentionPolicy:
    """Screening weights for settlement-aware retention prioritisation."""

    base_site_cost_m_eur: float = 7.5
    storage_cost_m_eur_per_mcm: float = 2.85
    large_storage_threshold_mcm: float = 35.0
    large_storage_penalty: float = 0.24
    headwater_large_reservoir_penalty: float = 0.28
    settlement_weight: float = 0.22
    population_weight: float = 0.16
    coverage_weight: float = 0.06
    min_node_risk_delta_for_settlement: float = 0.25
    max_release_fraction: float = 0.9

    @classmethod
    def from_network(cls, network: RiverNetwork) -> "RetentionPolicy":
        raw = network.metadata.get("retention_policy", {})
        allowed = {field.name for field in cls.__dataclass_fields__.values()}
        values = {key: float(value) for key, value in raw.items() if key in allowed}
        return cls(**values)


def _site_complexity_multiplier(node: CatchmentNode) -> float:
    tags = set(node.tags)
    multiplier = 1.0 + min(max(node.slope_m_per_km, 0.0), 14.0) * 0.018
    if "mountain" in tags:
        multiplier += 0.18
    if "tributary_source" in tags:
        multiplier += 0.10
    if "tributary" in tags:
        multiplier += 0.07
    if "confluence" in tags:
        multiplier += 0.10
    if "urban_constraint" in tags:
        multiplier += 0.24
    if "candidate_valley" in tags:
        multiplier -= 0.12
    if "existing_retention" in tags:
        multiplier -= 0.08
    return max(multiplier, 0.78)


def _oversize_penalty(
    *,
    node: CatchmentNode,
    storage_mcm: float,
    policy: RetentionPolicy,
) -> float:
    threshold = max(policy.large_storage_threshold_mcm, 1.0)
    large_storage = max(0.0, storage_mcm / threshold - 1.0)
    penalty = 1.0 + policy.large_storage_penalty * (large_storage**1.25)

    tags = set(node.tags)
    is_headwater = not node.upstream_ids or "tributary_source" in tags or "mountain" in tags
    if is_headwater and storage_mcm > 0:
        penalty *= 1.0 + policy.headwater_large_reservoir_penalty * (
            storage_mcm / threshold
        ) ** 1.10
    return penalty


def estimate_retention_cost_m_eur(
    *,
    node: CatchmentNode,
    storage_mcm: float,
    policy: RetentionPolicy,
) -> tuple[float, float]:
    complexity = _site_complexity_multiplier(node)
    oversize = _oversize_penalty(node=node, storage_mcm=storage_mcm, policy=policy)
    base_cost = policy.base_site_cost_m_eur + storage_mcm * policy.storage_cost_m_eur_per_mcm
    return base_cost * complexity * oversize, oversize


def _protected_settlement_nodes(
    *,
    affected_nodes: list[str],
    baseline_states,
    simulated_states,
    min_delta: float,
) -> list[str]:
    protected: list[str] = []
    for node_id in affected_nodes:
        delta = baseline_states[node_id].risk_score - simulated_states[node_id].risk_score
        if delta >= min_delta:
            protected.append(node_id)
    return protected


def rank_retention_candidates(
    network: RiverNetwork,
    scenario: RainfallScenario,
    *,
    storage_options_mcm: list[float],
    policy: RetentionPolicy | None = None,
) -> list[RankingResult]:
    retention_policy = policy or RetentionPolicy.from_network(network)
    baseline_states = run_network(network, scenario)
    results: list[RankingResult] = []
    validation_targets = set(network.metadata.get("validation_target_node_ids", []))
    candidate_areas = [
        contributing_area(network, node.id)
        for node in network.nodes.values()
        if node.candidate_allowed
    ]
    min_candidate_area = min(candidate_areas) if candidate_areas else 1.0
    max_candidate_area = max(candidate_areas) if candidate_areas else 1.0
    max_protected_population = max(
        (downstream_exposure(network, node.id)[0] for node in network.nodes.values() if node.candidate_allowed),
        default=1.0,
    )

    for node in network.nodes.values():
        if not node.candidate_allowed:
            continue
        affected_nodes = downstream_closure(network, node.id)
        baseline_risk = total_risk(baseline_states, affected_nodes)
        protected_population, protected_assets = downstream_exposure(network, node.id)
        area_km2 = contributing_area(network, node.id)
        coverage_factor = 1.0 + retention_policy.coverage_weight * (
            area_km2 / max(max_candidate_area, min_candidate_area, 1.0)
        ) ** 0.5

        for storage_mcm in storage_options_mcm:
            if storage_mcm <= 0:
                continue
            virtual = VirtualRetention(
                node_id=node.id,
                storage_mcm=storage_mcm,
                max_release_m3s=node.safe_peak_m3s * retention_policy.max_release_fraction,
            )
            simulated_states = run_network(network, scenario, virtual_retention=virtual)
            simulated_risk = total_risk(simulated_states, affected_nodes)
            risk_reduction = max(0.0, baseline_risk - simulated_risk)
            protected_node_ids = _protected_settlement_nodes(
                affected_nodes=affected_nodes,
                baseline_states=baseline_states,
                simulated_states=simulated_states,
                min_delta=retention_policy.min_node_risk_delta_for_settlement,
            )
            materially_protected_settlements = downstream_settlements(network, protected_node_ids)
            protected_settlements = downstream_settlements(network, affected_nodes)
            protected_settlement_count = len(protected_settlements)
            estimated_cost, oversize = estimate_retention_cost_m_eur(
                node=node,
                storage_mcm=storage_mcm,
                policy=retention_policy,
            )
            settlement_signal = 0.7 * math.log1p(protected_settlement_count) + 0.3 * math.log1p(
                len(materially_protected_settlements)
            )
            settlement_multiplier = 1.0 + retention_policy.settlement_weight * settlement_signal
            population_multiplier = 1.0 + retention_policy.population_weight * (
                protected_population / max(max_protected_population, 1.0)
            ) ** 0.5
            benefit_points = (
                risk_reduction
                * settlement_multiplier
                * population_multiplier
                * coverage_factor
            )
            benefit_cost_ratio = benefit_points / max(estimated_cost, 1e-9)
            settlement_efficiency = (
                protected_settlement_count / max(estimated_cost, 1e-9) * 100.0
            )
            storage_cost_efficiency = risk_reduction / max(storage_mcm, 1e-9)
            results.append(
                RankingResult(
                    node_id=node.id,
                    node_name=node.name,
                    storage_mcm=storage_mcm,
                    baseline_risk=baseline_risk,
                    simulated_risk=simulated_risk,
                    risk_reduction=risk_reduction,
                    priority_score=benefit_cost_ratio * 100.0,
                    contributing_area_km2=area_km2,
                    protected_population=protected_population,
                    protected_assets_m_eur=protected_assets,
                    protected_settlement_count=protected_settlement_count,
                    protected_settlements=protected_settlements,
                    estimated_cost_m_eur=estimated_cost,
                    benefit_cost_ratio=benefit_cost_ratio,
                    settlement_efficiency=settlement_efficiency,
                    storage_cost_efficiency=storage_cost_efficiency,
                    oversize_penalty=oversize,
                    is_validation_target=node.id in validation_targets,
                )
            )

    return sorted(
        results,
        key=lambda item: (
            item.priority_score,
            item.risk_reduction,
            item.protected_settlement_count,
            item.protected_population,
        ),
        reverse=True,
    )


def best_result_per_node(results: list[RankingResult]) -> list[RankingResult]:
    best: dict[str, RankingResult] = {}
    for result in results:
        current = best.get(result.node_id)
        if current is None or result.priority_score > current.priority_score:
            best[result.node_id] = result
    return sorted(
        best.values(),
        key=lambda item: (item.priority_score, item.risk_reduction),
        reverse=True,
    )
