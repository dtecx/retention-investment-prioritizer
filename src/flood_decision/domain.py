from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class CatchmentNode:
    """A local catchment/reach in a directed river network."""

    id: str
    name: str
    upstream_ids: tuple[str, ...]
    area_km2: float
    river_length_km: float
    slope_m_per_km: float
    base_curve_number: float
    safe_peak_m3s: float
    exposure_population: float
    exposure_asset_m_eur: float
    vulnerability: float = 1.0
    candidate_allowed: bool = True
    tags: tuple[str, ...] = ()
    settlements: tuple[str, ...] = ()
    impervious_fraction: float = 0.0
    permeability_score: float = 0.5
    curve_number_delta: float = 0.0
    peak_calibration_factor: float = 1.0


@dataclass(frozen=True)
class Reservoir:
    id: str
    name: str
    node_id: str
    flood_storage_mcm: float
    initial_fill_fraction: float = 0.0
    max_release_m3s: float | None = None
    source_note: str = "fixture"

    @property
    def available_storage_mcm(self) -> float:
        fill = min(max(self.initial_fill_fraction, 0.0), 1.0)
        return self.flood_storage_mcm * (1.0 - fill)


@dataclass(frozen=True)
class RainfallScenario:
    name: str
    rain_mm_120h: float
    rain_mm_72h: float
    duration_hours: float
    soil_saturation: float
    source_note: str
    satellite_sources: tuple[str, ...] = ()
    node_rain_mm_120h: dict[str, float] = field(default_factory=dict)
    node_rain_mm_72h: dict[str, float] = field(default_factory=dict)
    node_soil_saturation: dict[str, float] = field(default_factory=dict)

    @property
    def design_rain_mm(self) -> float:
        """Rainfall used by the simplified runoff model."""

        return max(self.rain_mm_120h, self.rain_mm_72h)

    def rain_mm_for(self, node_id: str, window_hours: int = 120) -> float:
        if window_hours == 72:
            return self.node_rain_mm_72h.get(node_id, self.rain_mm_72h)
        return self.node_rain_mm_120h.get(node_id, self.rain_mm_120h)

    def design_rain_mm_for(self, node_id: str) -> float:
        return max(self.rain_mm_for(node_id, 120), self.rain_mm_for(node_id, 72))

    def soil_saturation_for(self, node_id: str) -> float:
        return self.node_soil_saturation.get(node_id, self.soil_saturation)


@dataclass(frozen=True)
class VirtualRetention:
    node_id: str
    storage_mcm: float
    max_release_m3s: float | None = None


@dataclass(frozen=True)
class HydroState:
    node_id: str
    local_runoff_mcm: float
    local_peak_m3s: float
    inflow_volume_mcm: float
    inflow_peak_m3s: float
    retained_mcm: float
    outflow_volume_mcm: float
    outflow_peak_m3s: float
    risk_score: float
    hazard_score: float
    exposure_score: float


@dataclass(frozen=True)
class RankingResult:
    node_id: str
    node_name: str
    storage_mcm: float
    baseline_risk: float
    simulated_risk: float
    risk_reduction: float
    priority_score: float
    contributing_area_km2: float
    protected_population: float
    protected_assets_m_eur: float
    protected_settlement_count: int = 0
    protected_settlements: tuple[str, ...] = ()
    estimated_cost_m_eur: float = 0.0
    benefit_cost_ratio: float = 0.0
    settlement_efficiency: float = 0.0
    storage_cost_efficiency: float = 0.0
    oversize_penalty: float = 1.0
    is_validation_target: bool = False


@dataclass(frozen=True)
class RiverNetwork:
    nodes: dict[str, CatchmentNode]
    reservoirs: tuple[Reservoir, ...] = ()
    metadata: dict[str, Any] = field(default_factory=dict)

    def downstream_index(self) -> dict[str, list[str]]:
        downstream: dict[str, list[str]] = {node_id: [] for node_id in self.nodes}
        for node in self.nodes.values():
            for upstream_id in node.upstream_ids:
                downstream.setdefault(upstream_id, []).append(node.id)
        return downstream

    def reservoirs_by_node(self) -> dict[str, list[Reservoir]]:
        grouped: dict[str, list[Reservoir]] = {}
        for reservoir in self.reservoirs:
            grouped.setdefault(reservoir.node_id, []).append(reservoir)
        return grouped
