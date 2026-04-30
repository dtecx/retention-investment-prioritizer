from __future__ import annotations

from pathlib import Path

import pandas as pd

from flood_decision.model.runoff import clamp


def _score(value: object, low: float, high: float) -> float:
    numeric = pd.to_numeric(value, errors="coerce")
    if pd.isna(numeric):
        return 0.0
    return clamp((float(numeric) - low) / max(high - low, 1e-9), 0.0, 1.0) * 100.0


def score_water_quality_timeseries(
    *,
    input_csv: str | Path,
    output_csv: str | Path,
    summary_csv: str | Path | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Score normalized satellite-derived water-quality indicators.

    Expected columns are flexible. Useful columns include:
    `time`, `site_id`, `node_id`, `turbidity_ntu`, `ndti`, `chlorophyll_a_ug_l`,
    `ndci`, `water_temperature_c`, and `thermal_anomaly_c`.
    """

    df = pd.read_csv(input_csv)
    if "site_id" not in df.columns and "node_id" not in df.columns:
        raise ValueError("input_csv must contain site_id or node_id")
    site_col = "site_id" if "site_id" in df.columns else "node_id"
    if "time" in df.columns:
        df["time"] = pd.to_datetime(df["time"], utc=True, errors="coerce")

    scored = df.copy()
    scored["turbidity_score"] = scored.apply(
        lambda row: max(
            _score(row.get("turbidity_ntu"), 20.0, 80.0),
            _score(row.get("ndti"), 0.15, 0.45),
        ),
        axis=1,
    )
    scored["algae_score"] = scored.apply(
        lambda row: max(
            _score(row.get("chlorophyll_a_ug_l"), 10.0, 50.0),
            _score(row.get("chlorophyll_a"), 10.0, 50.0),
            _score(row.get("ndci"), 0.05, 0.25),
        ),
        axis=1,
    )
    scored["thermal_score"] = scored.apply(
        lambda row: max(
            _score(row.get("thermal_anomaly_c"), 2.0, 5.0),
            _score(row.get("water_temperature_c"), 24.0, 30.0),
        ),
        axis=1,
    )
    scored["water_quality_risk_score"] = scored[
        ["turbidity_score", "algae_score", "thermal_score"]
    ].max(axis=1)
    scored["dominant_threat"] = scored[
        ["turbidity_score", "algae_score", "thermal_score"]
    ].idxmax(axis=1).str.replace("_score", "", regex=False)

    out = Path(output_csv)
    out.parent.mkdir(parents=True, exist_ok=True)
    scored.to_csv(out, index=False)

    summary = (
        scored.groupby(site_col, dropna=False)
        .agg(
            observations=(site_col, "count"),
            max_water_quality_risk_score=("water_quality_risk_score", "max"),
            mean_water_quality_risk_score=("water_quality_risk_score", "mean"),
            max_turbidity_score=("turbidity_score", "max"),
            max_algae_score=("algae_score", "max"),
            max_thermal_score=("thermal_score", "max"),
        )
        .reset_index()
        .sort_values("max_water_quality_risk_score", ascending=False)
    )
    if summary_csv:
        target = Path(summary_csv)
        target.parent.mkdir(parents=True, exist_ok=True)
        summary.to_csv(target, index=False)
    return scored, summary
