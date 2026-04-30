from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pandas as pd

from flood_decision.data_io import save_river_network
from flood_decision.domain import RiverNetwork


LAND_COVER_FIELDS = (
    "impervious_fraction",
    "permeability_score",
    "curve_number_delta",
)


def apply_land_cover_to_network(
    *,
    network: RiverNetwork,
    land_cover_csv: str | Path,
    output_json: str | Path | None = None,
) -> RiverNetwork:
    df = pd.read_csv(land_cover_csv)
    if "node_id" not in df.columns:
        raise ValueError("land_cover_csv must contain node_id")

    nodes = dict(network.nodes)
    applied: list[str] = []
    for _, row in df.iterrows():
        node_id = str(row["node_id"])
        if node_id not in nodes:
            continue
        updates = {}
        for field in LAND_COVER_FIELDS:
            if field in row and pd.notna(row[field]):
                updates[field] = float(row[field])
        if updates:
            nodes[node_id] = replace(nodes[node_id], **updates)
            applied.append(node_id)

    metadata = dict(network.metadata)
    metadata.setdefault("land_cover_runs", []).append(
        {
            "land_cover_csv": str(land_cover_csv),
            "applied_node_count": len(applied),
            "fields": list(LAND_COVER_FIELDS),
            "note": (
                "Case 3 land-cover/permeability summaries attached to nodes; "
                "the runoff model converts these fields into curve-number adjustments."
            ),
        }
    )
    updated = RiverNetwork(
        nodes=nodes,
        reservoirs=network.reservoirs,
        metadata=metadata,
    )
    if output_json:
        save_river_network(output_json, updated)
    return updated
