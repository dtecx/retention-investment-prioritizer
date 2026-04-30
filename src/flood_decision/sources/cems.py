from __future__ import annotations

from pathlib import Path

import pandas as pd

from flood_decision.model.runoff import clamp


def _match_rows(summary: pd.DataFrame, mapping_row: pd.Series) -> pd.DataFrame:
    if "aoi_number" in mapping_row and pd.notna(mapping_row.get("aoi_number")):
        return summary[summary["aoi_number"] == int(mapping_row["aoi_number"])]
    aoi_name = str(mapping_row.get("aoi_name", "")).strip().casefold()
    if not aoi_name:
        return summary.iloc[0:0]
    return summary[
        summary["aoi_name"].astype(str).str.casefold().str.contains(aoi_name, regex=False)
    ]


def build_flood_evidence_from_cems_summary(
    *,
    cems_summary_csv: str | Path,
    node_map_csv: str | Path,
    output_csv: str | Path,
) -> pd.DataFrame:
    """Aggregate Copernicus EMS flood evidence to model nodes.

    `node_map_csv` supports columns:
    - node_id
    - aoi_name and/or aoi_number
    """

    summary = pd.read_csv(cems_summary_csv)
    node_map = pd.read_csv(node_map_csv)
    if "node_id" not in node_map.columns:
        raise ValueError("node_map_csv must contain node_id")

    rows: list[dict[str, object]] = []
    for _, mapping_row in node_map.iterrows():
        matched = _match_rows(summary, mapping_row)
        numeric = matched.copy()
        for column in (
            "flooded_area_ha",
            "max_flood_extent_ha",
            "flood_trace_ha",
            "estimated_population_affected",
        ):
            if column in numeric.columns:
                numeric[column] = pd.to_numeric(numeric[column], errors="coerce")
        rows.append(
            {
                "node_id": mapping_row["node_id"],
                "aoi_name": mapping_row.get("aoi_name", ""),
                "aoi_number": mapping_row.get("aoi_number", ""),
                "observation_count": len(matched),
                "max_flooded_area_ha": numeric.get(
                    "flooded_area_ha",
                    pd.Series(dtype=float),
                ).max(),
                "max_flood_extent_ha": numeric.get(
                    "max_flood_extent_ha",
                    pd.Series(dtype=float),
                ).max(),
                "max_flood_trace_ha": numeric.get(
                    "flood_trace_ha",
                    pd.Series(dtype=float),
                ).max(),
                "max_affected_population": numeric.get(
                    "estimated_population_affected",
                    pd.Series(dtype=float),
                ).max(),
            }
        )

    evidence = pd.DataFrame(rows).fillna(0)
    max_area = max(
        evidence[["max_flooded_area_ha", "max_flood_extent_ha"]].max().max(),
        1.0,
    )
    max_population = max(evidence["max_affected_population"].max(), 1.0)
    evidence["evidence_score"] = evidence.apply(
        lambda row: clamp(
            0.65
            * max(row["max_flooded_area_ha"], row["max_flood_extent_ha"])
            / max_area
            + 0.35 * row["max_affected_population"] / max_population,
            0.0,
            1.0,
        ),
        axis=1,
    )
    target = Path(output_csv)
    target.parent.mkdir(parents=True, exist_ok=True)
    evidence.to_csv(target, index=False)
    return evidence
