from __future__ import annotations

from collections import deque

from flood_decision.domain import (
    HydroState,
    RainfallScenario,
    Reservoir,
    RiverNetwork,
    VirtualRetention,
)
from flood_decision.model.runoff import (
    adjusted_curve_number,
    clamp,
    effective_base_curve_number,
    peak_flow_m3s,
    runoff_volume_mcm,
    saturating_score,
    scs_runoff_mm,
    time_of_concentration_hours,
)


def topological_order(network: RiverNetwork) -> list[str]:
    remaining = set(network.nodes)
    order: list[str] = []
    while remaining:
        ready = [
            node_id
            for node_id in sorted(remaining)
            if all(upstream_id in order for upstream_id in network.nodes[node_id].upstream_ids)
        ]
        if not ready:
            raise ValueError("River network contains a cycle or references unknown upstream nodes")
        order.extend(ready)
        remaining.difference_update(ready)
    return order


def downstream_closure(network: RiverNetwork, node_id: str) -> list[str]:
    downstream = network.downstream_index()
    seen: set[str] = set()
    ordered: list[str] = []
    queue: deque[str] = deque([node_id])
    while queue:
        current = queue.popleft()
        if current in seen:
            continue
        seen.add(current)
        ordered.append(current)
        queue.extend(downstream.get(current, []))
    return ordered


def downstream_exposure(network: RiverNetwork, node_id: str) -> tuple[float, float]:
    protected = downstream_closure(network, node_id)
    population = sum(network.nodes[item].exposure_population for item in protected)
    assets = sum(network.nodes[item].exposure_asset_m_eur for item in protected)
    return population, assets


def downstream_settlements(network: RiverNetwork, node_ids: list[str]) -> tuple[str, ...]:
    settlements: dict[str, None] = {}
    for node_id in node_ids:
        node_settlements = network.nodes[node_id].settlements or (network.nodes[node_id].name,)
        for settlement in node_settlements:
            settlements[str(settlement)] = None
    return tuple(settlements)


def upstream_closure(network: RiverNetwork, node_id: str) -> list[str]:
    seen: set[str] = set()
    queue: deque[str] = deque([node_id])
    while queue:
        current = queue.popleft()
        if current in seen:
            continue
        seen.add(current)
        queue.extend(network.nodes[current].upstream_ids)
    return list(seen)


def contributing_area(network: RiverNetwork, node_id: str) -> float:
    return sum(network.nodes[item].area_km2 for item in upstream_closure(network, node_id))


def _apply_retention(
    volume_mcm: float,
    peak_m3s: float,
    reservoirs: list[Reservoir],
    virtual: VirtualRetention | None,
    *,
    peak_reduction_factor: float = 0.88,
    min_outflow_peak_fraction: float = 0.08,
) -> tuple[float, float, float]:
    available_storage = sum(item.available_storage_mcm for item in reservoirs)
    release_caps = [item.max_release_m3s for item in reservoirs if item.max_release_m3s is not None]
    if virtual is not None:
        available_storage += virtual.storage_mcm
        if virtual.max_release_m3s is not None:
            release_caps.append(virtual.max_release_m3s)

    if available_storage <= 0 or volume_mcm <= 0:
        return 0.0, volume_mcm, peak_m3s

    retained = min(volume_mcm, available_storage)
    outflow_volume = max(volume_mcm - retained, 0.0)
    retained_fraction = retained / max(volume_mcm, 1e-9)
    outflow_peak = peak_m3s * max(
        min_outflow_peak_fraction,
        1.0 - peak_reduction_factor * retained_fraction,
    )

    if release_caps:
        outflow_peak = min(outflow_peak, sum(release_caps))

    return retained, outflow_volume, max(outflow_peak, 0.0)


def _risk_for_node(
    *,
    outflow_volume_mcm: float,
    outflow_peak_m3s: float,
    safe_peak_m3s: float,
    exposure_population: float,
    exposure_asset_m_eur: float,
    max_population: float,
    max_assets_m_eur: float,
    vulnerability: float,
    soil_saturation: float,
    duration_hours: float,
    safe_volume_factor: float = 0.38,
) -> tuple[float, float, float]:
    safe_peak = max(safe_peak_m3s, 1.0)
    safe_volume_mcm = (
        safe_peak * duration_hours * 3600.0 / 1_000_000.0 * safe_volume_factor
    )

    peak_exceedance = max(0.0, outflow_peak_m3s - safe_peak) / safe_peak
    volume_exceedance = max(0.0, outflow_volume_mcm - safe_volume_mcm) / max(
        safe_volume_mcm, 1.0
    )
    hazard = (
        0.58 * peak_exceedance
        + 0.24 * volume_exceedance
        + 0.18 * max(soil_saturation, 0.0)
    )

    population_score = exposure_population / max(max_population, 1.0)
    asset_score = exposure_asset_m_eur / max(max_assets_m_eur, 1.0)
    exposure = 0.58 * population_score + 0.42 * asset_score
    raw_risk = hazard * exposure * max(vulnerability, 0.1)
    return saturating_score(raw_risk, scale=0.9), hazard, exposure


def run_network(
    network: RiverNetwork,
    scenario: RainfallScenario,
    *,
    virtual_retention: VirtualRetention | None = None,
) -> dict[str, HydroState]:
    order = topological_order(network)
    reservoirs_by_node = network.reservoirs_by_node()
    max_population = max(node.exposure_population for node in network.nodes.values())
    max_assets = max(node.exposure_asset_m_eur for node in network.nodes.values())
    states: dict[str, HydroState] = {}
    model_parameters = network.metadata.get("model_parameters", {})
    channel_attenuation = clamp(
        float(model_parameters.get("channel_attenuation", 0.88)),
        0.0,
        1.0,
    )
    retention_peak_reduction_factor = clamp(
        float(model_parameters.get("retention_peak_reduction_factor", 0.88)),
        0.0,
        1.0,
    )
    min_outflow_peak_fraction = clamp(
        float(model_parameters.get("min_outflow_peak_fraction", 0.08)),
        0.0,
        1.0,
    )
    safe_volume_factor = max(
        float(model_parameters.get("safe_volume_factor", 0.38)),
        0.01,
    )

    for node_id in order:
        node = network.nodes[node_id]
        node_soil_saturation = scenario.soil_saturation_for(node_id)
        base_curve_number = effective_base_curve_number(
            base_curve_number=node.base_curve_number,
            impervious_fraction=node.impervious_fraction,
            permeability_score=node.permeability_score,
            explicit_delta=node.curve_number_delta,
        )
        cn = adjusted_curve_number(base_curve_number, node_soil_saturation)
        local_runoff_mm = scs_runoff_mm(scenario.design_rain_mm_for(node_id), cn)
        local_volume = runoff_volume_mcm(local_runoff_mm, node.area_km2)
        concentration_hours = time_of_concentration_hours(
            node.river_length_km, node.slope_m_per_km
        )
        local_peak = peak_flow_m3s(local_volume, concentration_hours)

        upstream_volume = sum(states[item].outflow_volume_mcm for item in node.upstream_ids)
        upstream_peak = sum(states[item].outflow_peak_m3s for item in node.upstream_ids)
        inflow_volume = local_volume + upstream_volume
        # Coarse channel attenuation prevents all tributary peaks from aligning perfectly.
        inflow_peak = local_peak + upstream_peak * channel_attenuation

        virtual_here = virtual_retention if virtual_retention and virtual_retention.node_id == node_id else None
        retained, outflow_volume, outflow_peak = _apply_retention(
            inflow_volume,
            inflow_peak,
            reservoirs_by_node.get(node_id, []),
            virtual_here,
            peak_reduction_factor=retention_peak_reduction_factor,
            min_outflow_peak_fraction=min_outflow_peak_fraction,
        )
        outflow_peak *= clamp(node.peak_calibration_factor, 0.05, 20.0)

        risk, hazard, exposure = _risk_for_node(
            outflow_volume_mcm=outflow_volume,
            outflow_peak_m3s=outflow_peak,
            safe_peak_m3s=node.safe_peak_m3s,
            exposure_population=node.exposure_population,
            exposure_asset_m_eur=node.exposure_asset_m_eur,
            max_population=max_population,
            max_assets_m_eur=max_assets,
            vulnerability=node.vulnerability,
            soil_saturation=node_soil_saturation,
            duration_hours=scenario.duration_hours,
            safe_volume_factor=safe_volume_factor,
        )

        states[node_id] = HydroState(
            node_id=node_id,
            local_runoff_mcm=local_volume,
            local_peak_m3s=local_peak,
            inflow_volume_mcm=inflow_volume,
            inflow_peak_m3s=inflow_peak,
            retained_mcm=retained,
            outflow_volume_mcm=outflow_volume,
            outflow_peak_m3s=outflow_peak,
            risk_score=risk,
            hazard_score=hazard,
            exposure_score=exposure,
        )

    return states


def total_risk(states: dict[str, HydroState], node_ids: list[str] | None = None) -> float:
    selected = node_ids or list(states)
    return sum(states[node_id].risk_score for node_id in selected)
