from __future__ import annotations

import json
from pathlib import Path
from string import Template
import sys

import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from flood_decision.sources.urzad_statystyczny import build_retention_cost_priors


OUTPUT_DIR = ROOT / "outputs" / "jury_dashboard"
OUTPUT_HTML = OUTPUT_DIR / "risk_dashboard.html"
OUTPUT_JSON = OUTPUT_DIR / "dashboard_data.json"

REAL_VALIDATION_DIR = ROOT / "outputs" / "copernicus_validation_calibrated"
LEGACY_VALIDATION_DIR = ROOT / "outputs" / "copernicus_validation"
COPERNICUS_CACHE_DIR = ROOT / "data" / "cache" / "copernicus_boris"
UNCERTAINTY_SUMMARY = ROOT / "outputs" / "uncertainty_analysis_calibrated" / "uncertainty_summary.csv"
RIVER_GEOMETRY = ROOT / "data" / "fixtures" / "nysa_osm_river_geometry.geojson"
NODE_FLOOD_EVIDENCE = ROOT / "outputs" / "cems" / "nysa_node_flood_evidence.csv"


NODE_NAMES_PL = {
    "upper_nysa": "Górna Nysa Kłodzka",
    "biala_ladecka": "Dopływ Biała Lądecka",
    "klodzko_reach": "Węzeł Kłodzko",
    "bardo_kamieniec_reach": "Kamieniec Ząbkowicki",
    "topola_kozielno_reach": "Kaskada Topola-Kozielno",
    "otmuchow_reach": "Zbiornik Otmuchów",
    "nysa_reach": "Zbiornik Nysa",
    "downstream_lewin_brzeg": "Korytarz Lewin-Brzeg",
}

NODE_SHORT_PL = {
    "upper_nysa": "Górna Nysa",
    "biala_ladecka": "Biała Lądecka",
    "klodzko_reach": "Kłodzko",
    "bardo_kamieniec_reach": "Kamieniec Ząbk.",
    "topola_kozielno_reach": "Topola-Kozielno",
    "otmuchow_reach": "Otmuchów",
    "nysa_reach": "Nysa",
    "downstream_lewin_brzeg": "Lewin-Brzeg",
}

NODE_NAMES_EN = {
    "upper_nysa": "Upper Nysa Kłodzka",
    "biala_ladecka": "Biała Lądecka tributary",
    "klodzko_reach": "Kłodzko junction",
    "bardo_kamieniec_reach": "Kamieniec Ząbkowicki",
    "topola_kozielno_reach": "Topola-Kozielno cascade",
    "otmuchow_reach": "Otmuchów reservoir",
    "nysa_reach": "Nysa reservoir",
    "downstream_lewin_brzeg": "Lewin-Brzeg corridor",
}

NODE_SHORT_EN = {
    "upper_nysa": "Upper Nysa",
    "biala_ladecka": "Biała Lądecka",
    "klodzko_reach": "Kłodzko",
    "bardo_kamieniec_reach": "Kamieniec",
    "topola_kozielno_reach": "Topola-Kozielno",
    "otmuchow_reach": "Otmuchów",
    "nysa_reach": "Nysa",
    "downstream_lewin_brzeg": "Lewin-Brzeg",
}

CEMS_NAMES_PL = {
    "Klodzko": "Kłodzko",
    "Kamieniec Zabkowicki": "Kamieniec Ząbkowicki",
    "Bystrzyca Klodzka": "Bystrzyca Kłodzka",
    "Stronie Slaskie": "Stronie Śląskie",
    "Glucholazy": "Głuchołazy",
    "Nysa city": "Nysa - miasto",
    "Paczkow": "Paczków",
}


def _existing_path(*paths: Path) -> Path:
    for path in paths:
        if path.exists():
            return path
    raise FileNotFoundError(f"None of these files exist: {', '.join(str(path) for path in paths)}")


def _read_csv(path: str | Path) -> pd.DataFrame:
    resolved = Path(path)
    if not resolved.is_absolute():
        resolved = ROOT / resolved
    return pd.read_csv(resolved)


def _read_first_csv(*paths: Path) -> pd.DataFrame:
    return pd.read_csv(_existing_path(*paths))


def _read_optional_csv(path: Path) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame()
    return pd.read_csv(path)


def _num(value, default=0.0) -> float:
    if value is None or pd.isna(value):
        return default
    return float(value)


def _node_name(node_id: str, fallback: str = "") -> str:
    return NODE_NAMES_PL.get(str(node_id), fallback or str(node_id))


def _node_short(node_id: str, fallback: str = "") -> str:
    return NODE_SHORT_PL.get(str(node_id), _node_name(str(node_id), fallback))


def _cems_name(name: str) -> str:
    return CEMS_NAMES_PL.get(str(name), str(name))


def _split_settlements(value: object) -> list[str]:
    return [item.strip() for item in str(value or "").split(";") if item.strip()]


def _load_river_geometry(path: Path = RIVER_GEOMETRY) -> list[dict]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    features = []
    for feature in payload.get("features", []):
        geometry = feature.get("geometry") or {}
        if geometry.get("type") != "MultiLineString":
            continue
        props = feature.get("properties") or {}
        segments = []
        for line in geometry.get("coordinates", []):
            segment = []
            for coordinate in line:
                if len(coordinate) < 2:
                    continue
                lon, lat = coordinate[:2]
                segment.append([round(float(lat), 7), round(float(lon), 7)])
            if len(segment) >= 2:
                segments.append(segment)
        if not segments:
            continue
        features.append(
            {
                "name": props.get("name", ""),
                "kind": props.get("kind", "river"),
                "source": props.get("source", ""),
                "license": props.get("license", ""),
                "osmTimestamp": props.get("osm_timestamp", ""),
                "osmWayCount": int(_num(props.get("osm_way_count"), len(segments))),
                "coordinateCount": int(
                    _num(props.get("coordinate_count"), sum(len(item) for item in segments))
                ),
                "segments": segments,
            }
        )
    if not features:
        raise ValueError(f"No displayable river geometries found in {path}")
    return features


def _metric_from_series(series: pd.Series, default=0.0):
    if series.empty:
        return default
    return _num(series.iloc[0], default)


def build_dashboard_data() -> dict:
    ranking_path = _existing_path(
        REAL_VALIDATION_DIR / "ranking_best_by_node.csv",
        LEGACY_VALIDATION_DIR / "ranking_best_by_node.csv",
    )
    baseline_path = _existing_path(
        REAL_VALIDATION_DIR / "baseline_states.json",
        LEGACY_VALIDATION_DIR / "baseline_states.json",
    )
    imgw_path = _existing_path(
        REAL_VALIDATION_DIR / "model_vs_imgw.csv",
        LEGACY_VALIDATION_DIR / "model_vs_imgw.csv",
        ROOT / "outputs" / "imgw_reference" / "model_vs_imgw.csv",
    )

    ranking = pd.read_csv(ranking_path)
    model_imgw = pd.read_csv(imgw_path)
    cems = _read_csv("outputs/cems/EMSR756_products_summary.csv")
    coords = _read_csv("data/fixtures/nysa_node_coordinates.csv")
    river_geometry = _load_river_geometry()
    baseline = json.loads(baseline_path.read_text(encoding="utf-8"))
    stat_priors = build_retention_cost_priors(ROOT / "data" / "raw" / "urzad_statystyczny")
    era_inventory = _read_optional_csv(
        COPERNICUS_CACHE_DIR / "era5land" / "era5land_inventory.csv"
    )
    glofas_summary = _read_optional_csv(
        COPERNICUS_CACHE_DIR / "glofas" / "glofas_discharge_summary.csv"
    )
    flood_evidence = _read_optional_csv(NODE_FLOOD_EVIDENCE)
    uncertainty = _read_optional_csv(UNCERTAINTY_SUMMARY)
    coords_by_node = coords.set_index("node_id").to_dict("index")
    ranking_by_node = ranking.set_index("node_id").to_dict("index")
    imgw_by_node = model_imgw.set_index("node_id").to_dict("index")
    era_by_node = (
        era_inventory.set_index("node_id").to_dict("index")
        if not era_inventory.empty and "node_id" in era_inventory.columns
        else {}
    )
    glofas_by_node = (
        glofas_summary.set_index("catchment_id").to_dict("index")
        if not glofas_summary.empty and "catchment_id" in glofas_summary.columns
        else {}
    )
    flood_evidence_by_node = (
        flood_evidence.set_index("node_id").to_dict("index")
        if not flood_evidence.empty and "node_id" in flood_evidence.columns
        else {}
    )
    rank_position_by_node = {
        str(row["node_id"]): idx for idx, (_, row) in enumerate(ranking.iterrows(), start=1)
    }

    node_order = [
        "upper_nysa",
        "biala_ladecka",
        "klodzko_reach",
        "bardo_kamieniec_reach",
        "topola_kozielno_reach",
        "otmuchow_reach",
        "nysa_reach",
        "downstream_lewin_brzeg",
    ]
    branch_edges = [
        ["upper_nysa", "klodzko_reach"],
        ["biala_ladecka", "klodzko_reach"],
        ["klodzko_reach", "bardo_kamieniec_reach"],
        ["bardo_kamieniec_reach", "topola_kozielno_reach"],
        ["topola_kozielno_reach", "otmuchow_reach"],
        ["otmuchow_reach", "nysa_reach"],
        ["nysa_reach", "downstream_lewin_brzeg"],
    ]

    top = ranking.iloc[0].to_dict()
    top_node_id = str(top["node_id"])

    nodes = []
    for node_id in node_order:
        coord = coords_by_node[node_id]
        base = baseline[node_id]
        rank = ranking_by_node.get(node_id, {})
        obs = imgw_by_node.get(node_id, {})
        era = era_by_node.get(node_id, {})
        glofas = glofas_by_node.get(node_id, {})
        flood = flood_evidence_by_node.get(node_id, {})
        risk = _num(base.get("risk_score"))
        risk_before = _num(rank.get("baseline_risk"), risk)
        risk_after = _num(rank.get("simulated_risk"), risk)
        risk_reduction = _num(rank.get("risk_reduction"))
        retained = _num(base.get("retained_mcm"))
        if node_id in ranking_by_node:
            site_type = "candidate"
        elif retained > 0:
            site_type = "existing_retention"
        elif obs and obs.get("station"):
            site_type = "gauge_exposure"
        else:
            site_type = "model_node"
        nodes.append(
            {
                "id": node_id,
                "name": _node_name(node_id, coord["name"]),
                "shortName": _node_short(node_id, coord["name"]),
                "lat": _num(coord["latitude"]),
                "lon": _num(coord["longitude"]),
                "risk": round(risk, 1),
                "hazard": round(_num(base.get("hazard_score")), 3),
                "outflowPeak": round(_num(base.get("outflow_peak_m3s")), 1),
                "outflowVolume": round(_num(base.get("outflow_volume_mcm")), 1),
                "retained": round(retained, 1),
                "siteType": site_type,
                "isCandidate": node_id in ranking_by_node,
                "isTopChoice": node_id == top_node_id,
                "candidateRank": rank_position_by_node.get(node_id),
                "isValidationTarget": bool(rank.get("is_validation_target", False)),
                "priorityScore": round(_num(rank.get("priority_score")), 2),
                "riskReduction": round(risk_reduction, 1),
                "riskReductionPct": round(risk_reduction / max(risk_before, 1e-9) * 100.0, 1),
                "protectedPopulation": int(_num(rank.get("protected_population"), 0)),
                "protectedAssetsMEur": round(_num(rank.get("protected_assets_m_eur")), 1),
                "protectedSettlementCount": int(_num(rank.get("protected_settlement_count"), 0)),
                "protectedSettlements": _split_settlements(rank.get("protected_settlements", "")),
                "estimatedCostMEur": round(_num(rank.get("estimated_cost_m_eur")), 1),
                "benefitCostRatio": round(_num(rank.get("benefit_cost_ratio")), 3),
                "settlementEfficiency": round(_num(rank.get("settlement_efficiency")), 2),
                "oversizePenalty": round(_num(rank.get("oversize_penalty"), 1.0), 2),
                "riskBeforeCandidate": round(risk_before, 1),
                "riskAfterCandidate": round(risk_after, 1),
                "station": obs.get("station", ""),
                "observedPeak": round(_num(obs.get("observed_peak_flow_m3s")), 1) if obs else None,
                "safePeak": round(_num(obs.get("safe_peak_m3s")), 1) if obs else None,
                "observedExceedance": round(_num(obs.get("observed_exceedance_ratio")), 3) if obs else None,
                "eraRainMm": round(_num(era.get("precip_total_mm")), 1) if era else None,
                "eraRows": int(_num(era.get("precip_rows"), 0)) if era else 0,
                "soilSource": str(era.get("soil", "")) if era else "",
                "glofasPeakM3s": round(_num(glofas.get("peak_dis24_m3s")), 1)
                if glofas
                else None,
                "glofasMeanM3s": round(_num(glofas.get("mean_dis24_m3s")), 1)
                if glofas
                else None,
                "glofasSoilWetness": round(_num(glofas.get("peak_swir")), 3)
                if glofas
                else None,
                "cemsAoi": _cems_name(flood.get("aoi_name", "")) if flood else "",
                "cemsFloodedAreaHa": round(_num(flood.get("max_flooded_area_ha")), 1)
                if flood
                else None,
                "cemsFloodTraceHa": round(_num(flood.get("max_flood_trace_ha")), 1)
                if flood
                else None,
                "cemsAffectedPopulation": int(_num(flood.get("max_affected_population"), 0))
                if flood
                else 0,
            }
        )

    selected_aois = cems[cems["aoi_number"].isin([3, 13, 15, 16, 17, 19, 20])].copy()
    selected_aois = selected_aois.sort_values(
        ["aoi_number", "monitoring_number"], ascending=[True, False]
    )
    cems_rows = []
    for _, row in selected_aois.iterrows():
        cems_rows.append(
            {
                "aoi": f"AOI{int(row['aoi_number']):02d}",
                "name": _cems_name(row["aoi_name"]),
                "product": f"{row['product_type']} {int(row['monitoring_number'])}",
                "floodedAreaHa": round(_num(row.get("flooded_area_ha")), 1),
                "maxFloodExtentHa": round(_num(row.get("max_flood_extent_ha")), 1),
                "floodTraceHa": round(_num(row.get("flood_trace_ha")), 1),
                "affectedPopulation": int(_num(row.get("estimated_population_affected"))),
            }
        )

    top_uncertainty_share = 0.0
    if not uncertainty.empty and "top_candidate_share" in uncertainty.columns:
        top_uncertainty = uncertainty[uncertainty["node_id"] == top_node_id]
        if not top_uncertainty.empty:
            top_uncertainty_share = _num(top_uncertainty.iloc[0]["top_candidate_share"])

    top_rain_node = ""
    top_rain_node_id = ""
    top_rain_mm = 0.0
    mean_rain_mm = 0.0
    era_node_count = 0
    if not era_inventory.empty and "precip_total_mm" in era_inventory.columns:
        top_rain = era_inventory.sort_values("precip_total_mm", ascending=False).iloc[0]
        top_rain_node_id = str(top_rain["node_id"])
        top_rain_node = _node_short(top_rain_node_id)
        top_rain_mm = _num(top_rain["precip_total_mm"])
        mean_rain_mm = _num(era_inventory["precip_total_mm"].mean())
        era_node_count = len(era_inventory)

    glofas_peak_node = ""
    glofas_peak_node_id = ""
    glofas_peak_m3s = 0.0
    if not glofas_summary.empty and "peak_dis24_m3s" in glofas_summary.columns:
        glofas_peak = glofas_summary.sort_values("peak_dis24_m3s", ascending=False).iloc[0]
        glofas_peak_node_id = str(glofas_peak["catchment_id"])
        glofas_peak_node = _node_short(glofas_peak_node_id)
        glofas_peak_m3s = _num(glofas_peak["peak_dis24_m3s"])

    bardo_peak = model_imgw.loc[
        model_imgw["station"].astype(str).str.casefold() == "bardo",
        "observed_peak_flow_m3s",
    ]
    nysa_peak = model_imgw.loc[
        model_imgw["station"].astype(str).str.casefold() == "nysa",
        "observed_peak_flow_m3s",
    ]
    skorogoszcz_peak = model_imgw.loc[
        model_imgw["station"].astype(str).str.casefold() == "skorogoszcz",
        "observed_peak_flow_m3s",
    ]
    nysa_extent = cems.loc[
        (cems["aoi_number"] == 3) & (cems["max_flood_extent_ha"].notna()),
        "max_flood_extent_ha",
    ]
    glucholazy_population = cems.loc[
        (cems["aoi_name"].astype(str) == "Glucholazy")
        & (cems["estimated_population_affected"].notna()),
        "estimated_population_affected",
    ]
    priors = stat_priors["model_priors"]

    top_settlements = _split_settlements(top.get("protected_settlements", ""))
    top_baseline = _num(top.get("baseline_risk"))
    top_risk_reduction = _num(top.get("risk_reduction"))
    top_risk_reduction_pct = top_risk_reduction / max(top_baseline, 1e-9) * 100.0

    ranking_rows = []
    for _, row in ranking.iterrows():
        baseline_risk = _num(row["baseline_risk"])
        risk_reduction = _num(row["risk_reduction"])
        ranking_rows.append(
            {
                "nodeId": row["node_id"],
                "name": _node_name(row["node_id"], row["node_name"]),
                "shortName": _node_short(row["node_id"], row["node_name"]),
                "priorityScore": round(_num(row["priority_score"]), 2),
                "riskReduction": round(risk_reduction, 1),
                "riskReductionPct": round(risk_reduction / max(baseline_risk, 1e-9) * 100.0, 1),
                "baselineRisk": round(baseline_risk, 1),
                "simulatedRisk": round(_num(row["simulated_risk"]), 1),
                "estimatedCostMEur": round(_num(row.get("estimated_cost_m_eur")), 1),
                "benefitCostRatio": round(_num(row.get("benefit_cost_ratio")), 3),
                "settlementCount": int(_num(row.get("protected_settlement_count"), 0)),
                "settlements": _split_settlements(row.get("protected_settlements", "")),
                "oversizePenalty": round(_num(row.get("oversize_penalty"), 1.0), 2),
                "areaKm2": round(_num(row["contributing_area_km2"]), 1),
                "population": int(_num(row["protected_population"])),
                "validationTarget": bool(row["is_validation_target"]),
            }
        )

    return {
        "meta": {
            "title": "Priorytetyzator inwestycji retencyjnych",
            "scenario": "Niż Boris: Copernicus ERA5-Land + CEMS GloFAS + IMGW + EMSR756",
            "rankingPath": str(ranking_path.relative_to(ROOT)),
            "baselinePath": str(baseline_path.relative_to(ROOT)),
            "imgwPath": str(imgw_path.relative_to(ROOT)),
            "generatedFrom": [
                "data/raw/era5/*.zip",
                "data/raw/cems_floods/data.grib",
                "data/cache/imgw/codz_2024.zip",
                "outputs/cems/EMSR756_products_summary.csv",
                "outputs/uncertainty_analysis_calibrated/uncertainty_summary.csv",
                str(RIVER_GEOMETRY.relative_to(ROOT)),
            ],
        },
        "kpis": {
            "topCandidateId": top_node_id,
            "topCandidate": _node_name(top_node_id, top["node_name"]),
            "priorityScore": round(_num(top["priority_score"]), 2),
            "benefitCostRatio": round(_num(top.get("benefit_cost_ratio")), 3),
            "riskReduction": round(top_risk_reduction, 1),
            "riskReductionPct": round(top_risk_reduction_pct, 1),
            "baselineRisk": round(top_baseline, 1),
            "simulatedRisk": round(_num(top.get("simulated_risk")), 1),
            "protectedPopulation": int(_num(top["protected_population"])),
            "protectedSettlementCount": int(_num(top.get("protected_settlement_count"), 0)),
            "protectedSettlements": top_settlements,
            "estimatedCostMEur": round(_num(top.get("estimated_cost_m_eur")), 1),
            "topCandidateStabilityPct": round(top_uncertainty_share * 100.0, 1),
            "candidateCount": len(ranking_rows),
            "imgwBardoPeak": int(_metric_from_series(bardo_peak)),
            "imgwNysaPeak": int(_metric_from_series(nysa_peak)),
            "imgwSkorogoszczPeak": int(_metric_from_series(skorogoszcz_peak)),
            "maxEraRainMm": round(top_rain_mm, 1),
            "meanEraRainMm": round(mean_rain_mm, 1),
            "maxEraRainNodeId": top_rain_node_id,
            "maxEraRainNode": top_rain_node,
            "eraNodeCount": era_node_count,
            "glofasPeakM3s": round(glofas_peak_m3s, 1),
            "glofasPeakNodeId": glofas_peak_node_id,
            "glofasPeakNode": glofas_peak_node,
            "cemsNysaMaxExtentHa": round(_num(nysa_extent.max()), 1),
            "cemsGlucholazyPopulation": int(_num(glucholazy_population.max())),
            "annualWaterFinancingMPln": round(
                _num(priors.get("annual_water_financing_m_pln")), 1
            ),
            "nysaBasinPrecipMm": round(
                _num(priors.get("nysa_basin_2024_precipitation_mm")), 1
            ),
            "nysaBasinOutflowMcm": round(
                _num(priors.get("nysa_basin_2024_outflow_mcm")), 1
            ),
        },
        "nodes": nodes,
        "edges": branch_edges,
        "riverGeometry": river_geometry,
        "ranking": ranking_rows,
        "cems": cems_rows,
    }


def build_html(data: dict) -> str:
    payload = json.dumps(data, ensure_ascii=False)
    html = Template(
        r"""<!doctype html>
<html lang="pl">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Priorytetyzator inwestycji retencyjnych</title>
  <style>
    :root {
      --bg: #eef3f7;
      --surface: #ffffff;
      --surface-2: #f7fafc;
      --ink: #132026;
      --muted: #63727b;
      --line: #d5dee5;
      --river: #147da2;
      --river-soft: #cdeaf3;
      --green: #238b5f;
      --amber: #cf8a1c;
      --red: #cf4b3c;
      --blue: #205f9f;
      --violet: #5d5ac4;
      --shadow: 0 16px 36px rgba(19, 32, 38, 0.09);
      --tight-shadow: 0 8px 18px rgba(19, 32, 38, 0.12);
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      min-width: 320px;
      background: var(--bg);
      color: var(--ink);
      font-family: Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      font-size: 16px;
      letter-spacing: 0;
    }
    .topbar {
      padding: 16px 24px;
      background: #102833;
      color: #ffffff;
      display: flex;
      align-items: flex-start;
      justify-content: space-between;
      gap: 18px;
      flex-wrap: wrap;
      border-bottom: 1px solid rgba(255,255,255,.12);
    }
    .brand {
      display: flex;
      align-items: flex-start;
      gap: 12px;
      min-width: 0;
      flex: 1 1 560px;
    }
    .brand > div:last-child {
      min-width: 0;
    }
    .mark {
      width: 42px;
      height: 42px;
      border-radius: 8px;
      background: #ffffff;
      position: relative;
      overflow: hidden;
      flex: 0 0 auto;
    }
    .mark::before {
      content: "";
      position: absolute;
      left: 7px;
      right: 7px;
      top: 10px;
      height: 6px;
      border-radius: 99px;
      background: var(--river);
      box-shadow: 8px 8px 0 var(--green), -2px 16px 0 var(--amber);
      transform: rotate(-23deg);
    }
    h1 {
      margin: 0;
      font-size: 22px;
      line-height: 1.15;
      font-weight: 820;
    }
    .tagline {
      margin-top: 3px;
      color: #b9cad2;
      font-size: 15px;
      line-height: 1.32;
      white-space: normal;
      overflow: visible;
      text-overflow: clip;
      max-width: 1120px;
    }
    .header-actions {
      display: flex;
      align-items: center;
      justify-content: flex-end;
      gap: 12px;
      flex-wrap: wrap;
      flex: 0 1 auto;
    }
    .source-row {
      display: flex;
      flex-wrap: wrap;
      justify-content: flex-end;
      gap: 7px;
    }
    .chip {
      border: 1px solid rgba(255,255,255,.22);
      border-radius: 999px;
      padding: 7px 10px;
      color: #e8f1f5;
      font-size: 13px;
      font-weight: 720;
      background: rgba(255,255,255,.07);
    }
    .demo-btn, .data-btn {
      appearance: none;
      border: 1px solid rgba(255,255,255,.30);
      border-radius: 999px;
      min-height: 36px;
      padding: 0 13px;
      display: inline-flex;
      align-items: center;
      gap: 8px;
      background: rgba(255,255,255,.10);
      color: #f7fbfd;
      font: inherit;
      font-size: 13px;
      font-weight: 820;
      cursor: pointer;
      box-shadow: inset 0 0 0 1px rgba(255,255,255,.04);
    }
    .demo-btn::before {
      content: "";
      width: 0;
      height: 0;
      border-top: 6px solid transparent;
      border-bottom: 6px solid transparent;
      border-left: 9px solid currentColor;
    }
    .data-btn::before {
      content: "";
      width: 14px;
      height: 14px;
      border: 1px solid currentColor;
      border-radius: 3px;
      background:
        linear-gradient(currentColor, currentColor) 50% 33% / 70% 1px no-repeat,
        linear-gradient(currentColor, currentColor) 50% 66% / 70% 1px no-repeat,
        linear-gradient(currentColor, currentColor) 33% 50% / 1px 70% no-repeat,
        linear-gradient(currentColor, currentColor) 66% 50% / 1px 70% no-repeat;
      opacity: .95;
    }
    .demo-btn.active, .data-btn.active {
      background: #ffffff;
      color: #102833;
    }
    .demo-btn.active::before {
      width: 9px;
      height: 9px;
      border: 0;
      border-radius: 2px;
      background: currentColor;
    }
    .lang-switch {
      display: inline-grid;
      grid-template-columns: repeat(2, 46px);
      border: 1px solid rgba(255,255,255,.28);
      border-radius: 8px;
      overflow: hidden;
      background: rgba(255,255,255,.08);
    }
    .lang-btn {
      appearance: none;
      border: 0;
      min-height: 32px;
      padding: 0;
      background: transparent;
      color: #dbe8ee;
      font: inherit;
      font-size: 13px;
      font-weight: 860;
      cursor: pointer;
    }
    .lang-btn.active {
      background: #ffffff;
      color: #102833;
    }
    main {
      padding: 22px 24px 30px;
      display: grid;
      gap: 18px;
      transition: padding-top .36s ease;
    }
    body.demo-active main {
      padding-top: 250px;
    }
    .decision-grid {
      display: grid;
      grid-template-columns: minmax(360px, .76fr) minmax(620px, 1.24fr);
      gap: 18px;
      align-items: stretch;
      height: max(650px, calc(100vh - 154px));
    }
    .decision-panel, .panel, .metric {
      background: var(--surface);
      border: 1px solid var(--line);
      border-radius: 8px;
      box-shadow: var(--shadow);
    }
    .decision-panel {
      display: grid;
      grid-template-rows: auto 1fr auto;
      min-height: 0;
      overflow: hidden;
    }
    .raw-panel {
      display: none;
    }
    body.raw-mode-active .algorithm-panel {
      display: none;
    }
    body.raw-mode-active .raw-panel {
      display: grid;
      grid-template-rows: auto auto minmax(0, 1fr);
    }
    body.raw-mode-active .lower-grid {
      display: none;
    }
    .decision-hero {
      padding: 22px 22px 18px;
      background: #ffffff;
      border-bottom: 1px solid var(--line);
    }
    .eyebrow {
      font-size: 13px;
      font-weight: 820;
      color: var(--blue);
      text-transform: uppercase;
      margin-bottom: 9px;
    }
    .winner {
      margin: 0;
      font-size: 42px;
      line-height: 1.02;
      font-weight: 880;
      max-width: 560px;
    }
    .claim {
      margin: 13px 0 0;
      color: #30424b;
      font-size: 17px;
      line-height: 1.45;
      max-width: 590px;
    }
    .decision-metrics {
      padding: 15px;
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 10px;
      align-content: start;
      background: var(--surface-2);
    }
    .raw-metrics {
      align-content: start;
    }
    .metric {
      padding: 13px;
      min-height: 104px;
      box-shadow: none;
      background: #ffffff;
    }
    .metric.big {
      grid-column: 1 / -1;
      display: grid;
      grid-template-columns: 1fr auto;
      align-items: end;
      gap: 12px;
    }
    .label {
      color: var(--muted);
      font-size: 12px;
      font-weight: 820;
      text-transform: uppercase;
      line-height: 1.25;
    }
    .value {
      margin-top: 8px;
      font-size: 34px;
      line-height: 1;
      font-weight: 880;
      font-variant-numeric: tabular-nums;
    }
    .value.small {
      font-size: 23px;
      line-height: 1.12;
    }
    .unit {
      margin-top: 7px;
      color: var(--muted);
      font-size: 13px;
      line-height: 1.35;
    }
    .raw-node-list {
      padding: 12px;
      display: grid;
      gap: 8px;
      max-height: 238px;
      min-height: 0;
      overflow: auto;
      border-top: 1px solid var(--line);
      background: #ffffff;
    }
    body.raw-mode-active .raw-node-list {
      max-height: none;
    }
    .raw-node-row {
      display: grid;
      grid-template-columns: 1fr auto;
      gap: 9px;
      align-items: center;
      padding: 9px 10px;
      border: 1px solid var(--line);
      border-radius: 8px;
      background: #fbfdfe;
      font-size: 13px;
      line-height: 1.28;
    }
    .raw-node-name {
      font-weight: 830;
      color: #1d2d34;
    }
    .raw-node-meta {
      margin-top: 4px;
      color: var(--muted);
    }
    .raw-node-type {
      padding: 5px 7px;
      border-radius: 7px;
      color: #ffffff;
      font-size: 11px;
      font-weight: 840;
      white-space: nowrap;
    }
    .delta-good { color: var(--green); }
    .map-panel {
      min-height: 0;
      overflow: hidden;
      display: grid;
      grid-template-rows: auto 1fr;
    }
    .panel-head {
      padding: 14px 16px;
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 14px;
      border-bottom: 1px solid var(--line);
      background: #ffffff;
    }
    h2 {
      margin: 0;
      font-size: 17px;
      line-height: 1.2;
      font-weight: 820;
    }
    .panel-note {
      color: var(--muted);
      font-size: 14px;
      line-height: 1.3;
      text-align: right;
    }
    .map-wrap {
      position: relative;
      min-height: 590px;
      overflow: hidden;
      background: #dce8ed;
    }
    .tile-layer {
      position: absolute;
      inset: 0;
      z-index: 0;
      overflow: hidden;
      background: #dce8ed;
    }
    .tile-layer img {
      position: absolute;
      width: 256px;
      height: 256px;
      opacity: .96;
      filter: saturate(.92) contrast(.98);
      user-select: none;
      -webkit-user-drag: none;
    }
    .tile-layer::after {
      content: "";
      position: absolute;
      inset: 0;
      background: rgba(255,255,255,.12);
      pointer-events: none;
    }
    #riskMap {
      position: absolute;
      inset: 0;
      z-index: 2;
      width: 100%;
      height: 100%;
    }
    .river-line {
      fill: none;
      stroke: var(--river);
      stroke-width: 7;
      stroke-linecap: round;
      stroke-linejoin: round;
      opacity: .92;
    }
    .river-line.real {
      stroke-width: 8;
    }
    .river-line.shadow {
      stroke: #ffffff;
      stroke-width: 15;
      opacity: .94;
      filter: drop-shadow(0 3px 5px rgba(19,32,38,.25));
    }
    .river-line.shadow.real {
      stroke-width: 17;
    }
    .tributary-line {
      fill: none;
      stroke: #58a9c4;
      stroke-width: 4;
      stroke-linecap: round;
      stroke-linejoin: round;
      opacity: .82;
    }
    .tributary-line.shadow {
      stroke: #ffffff;
      stroke-width: 10;
      opacity: .86;
    }
    .river-corridor {
      fill: none;
      stroke: rgba(20,125,162,.18);
      stroke-width: 26;
      stroke-linecap: round;
      stroke-linejoin: round;
    }
    .catchment-link {
      stroke: #657983;
      stroke-width: 2;
      stroke-dasharray: 4 7;
      fill: none;
      opacity: .34;
    }
    .node {
      cursor: default;
    }
    .node circle.main {
      stroke: #ffffff;
      stroke-width: 3;
      filter: drop-shadow(0 4px 7px rgba(19,32,38,.22));
    }
    .map-label-layer {
      pointer-events: none;
    }
    .map-label {
      fill: #132026;
      font-size: 13px;
      font-weight: 820;
      paint-order: stroke;
      stroke: rgba(255,255,255,.95);
      stroke-width: 4;
      stroke-linejoin: round;
    }
    .candidate-pin {
      fill: #ffffff;
      stroke: var(--violet);
      stroke-width: 2;
      filter: drop-shadow(0 3px 7px rgba(19,32,38,.24));
    }
    .candidate-rank {
      fill: var(--violet);
      font-size: 10px;
      font-weight: 880;
      text-anchor: middle;
      dominant-baseline: central;
      paint-order: normal;
      stroke: none;
    }
    .winner-ring {
      fill: none;
      stroke: var(--green);
      stroke-width: 5;
      opacity: .88;
      filter: drop-shadow(0 4px 8px rgba(35,139,95,.32));
    }
    .winner-card {
      fill: rgba(255,255,255,.97);
      stroke: rgba(35,139,95,.62);
      stroke-width: 2;
      filter: drop-shadow(0 8px 16px rgba(19,32,38,.22));
    }
    .winner-card-accent {
      fill: var(--green);
    }
    .winner-card-title {
      fill: #176b4e;
      stroke: none;
      font-size: 11px;
      font-weight: 880;
      letter-spacing: 0;
      text-transform: uppercase;
    }
    .winner-card-subtitle {
      fill: #132026;
      stroke: none;
      font-size: 12px;
      font-weight: 840;
      letter-spacing: 0;
    }
    .winner-connector {
      stroke: rgba(35,139,95,.72);
      stroke-width: 2;
      stroke-linecap: round;
      stroke-dasharray: 3 4;
    }
    .tooltip {
      position: absolute;
      display: none;
      pointer-events: none;
      min-width: 250px;
      max-width: 320px;
      padding: 12px;
      border-radius: 8px;
      border: 1px solid var(--line);
      background: rgba(255,255,255,.98);
      box-shadow: var(--shadow);
      z-index: 5;
    }
    .tooltip strong {
      display: block;
      margin-bottom: 8px;
      font-size: 14px;
    }
    .tooltip-row {
      display: flex;
      justify-content: space-between;
      gap: 16px;
      padding: 3px 0;
      color: var(--muted);
      font-size: 13px;
    }
    .tooltip-row b {
      color: var(--ink);
      font-variant-numeric: tabular-nums;
    }
    .map-callout {
      position: absolute;
      left: 16px;
      top: 16px;
      z-index: 3;
      width: min(360px, calc(100% - 32px));
      padding: 13px 14px;
      border-radius: 8px;
      border: 1px solid rgba(255,255,255,.82);
      background: rgba(255,255,255,.94);
      box-shadow: var(--tight-shadow);
      color: #263941;
      font-size: 14px;
      line-height: 1.45;
    }
    .map-callout b {
      color: var(--ink);
    }
    body.raw-mode-active .map-callout,
    body.raw-mode-active .legend {
      display: none;
    }
    .raw-map-panel {
      position: absolute;
      right: 16px;
      top: 16px;
      z-index: 4;
      display: none;
      width: min(420px, calc(100% - 32px));
      max-height: calc(100% - 88px);
      overflow: auto;
      border-radius: 8px;
      border: 1px solid rgba(255,255,255,.82);
      background: rgba(255,255,255,.96);
      box-shadow: var(--tight-shadow);
    }
    body.raw-mode-active .raw-map-panel {
      display: block;
    }
    .raw-map-head {
      padding: 12px 13px 10px;
      border-bottom: 1px solid var(--line);
      background: #ffffff;
    }
    .raw-map-title {
      font-weight: 860;
      font-size: 14px;
      line-height: 1.2;
    }
    .raw-map-note {
      margin-top: 5px;
      color: var(--muted);
      font-size: 12px;
      line-height: 1.34;
    }
    .raw-map-list {
      display: grid;
      gap: 0;
    }
    .raw-map-row {
      display: grid;
      grid-template-columns: 10px 1fr auto;
      gap: 9px;
      align-items: center;
      padding: 9px 12px;
      border-bottom: 1px solid #e6eef3;
      font-size: 12px;
      line-height: 1.25;
    }
    .raw-map-row:last-child {
      border-bottom: 0;
    }
    .raw-dot {
      width: 10px;
      height: 10px;
      border-radius: 999px;
    }
    .raw-map-name {
      font-weight: 820;
      color: #1d2d34;
    }
    .raw-map-meta {
      margin-top: 3px;
      color: var(--muted);
    }
    .raw-map-value {
      text-align: right;
      color: #2e3f47;
      font-variant-numeric: tabular-nums;
      font-weight: 760;
    }
    .legend {
      position: absolute;
      left: 16px;
      bottom: 16px;
      z-index: 3;
      display: flex;
      align-items: center;
      gap: 9px;
      padding: 9px 11px;
      border-radius: 8px;
      background: rgba(255,255,255,.92);
      border: 1px solid var(--line);
      box-shadow: var(--tight-shadow);
      color: var(--muted);
      font-size: 14px;
    }
    .scale {
      width: 118px;
      height: 10px;
      border-radius: 99px;
      background: linear-gradient(90deg, var(--green), var(--amber), var(--red));
    }
    .attribution {
      position: absolute;
      right: 10px;
      bottom: 10px;
      z-index: 3;
      padding: 3px 6px;
      background: rgba(255,255,255,.88);
      border-radius: 4px;
      font-size: 11px;
      color: #405057;
    }
    .attribution a {
      color: #245f78;
      text-decoration: none;
    }
    .lower-grid {
      display: grid;
      grid-template-columns: minmax(380px, .95fr) minmax(420px, 1.05fr) minmax(340px, .82fr);
      gap: 18px;
      align-items: start;
    }
    .panel {
      overflow: hidden;
    }
    .rank-list {
      display: grid;
      gap: 10px;
      padding: 12px;
    }
    .rank-item {
      display: grid;
      grid-template-columns: 38px 1fr auto;
      gap: 10px;
      align-items: center;
      padding: 12px;
      border: 1px solid var(--line);
      border-radius: 8px;
      background: #ffffff;
    }
    .rank-item:first-child {
      border-color: rgba(35,139,95,.45);
      background: #f3fbf7;
    }
    .rank-no {
      width: 34px;
      height: 34px;
      border-radius: 8px;
      display: grid;
      place-items: center;
      background: #e4f3eb;
      color: #176b4e;
      font-weight: 880;
    }
    .rank-title {
      font-weight: 820;
      font-size: 14px;
      margin-bottom: 6px;
    }
    .rank-meta {
      display: flex;
      gap: 9px;
      flex-wrap: wrap;
      color: var(--muted);
      font-size: 13px;
      line-height: 1.3;
    }
    .rank-score {
      text-align: right;
      font-size: 23px;
      font-weight: 880;
      font-variant-numeric: tabular-nums;
    }
    .rank-score span {
      display: block;
      margin-top: 3px;
      color: var(--muted);
      font-size: 11px;
      font-weight: 820;
      text-transform: uppercase;
    }
    .winner-word {
      color: var(--green);
      font-weight: 820;
    }
    .bars {
      padding: 14px 16px 16px;
      display: grid;
      gap: 13px;
    }
    .bar-row {
      display: grid;
      grid-template-columns: 118px 1fr 58px;
      align-items: center;
      gap: 10px;
      font-size: 13px;
    }
    .bar-label {
      font-weight: 780;
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
    }
    .track {
      height: 12px;
      border-radius: 999px;
      background: #e5edf2;
      overflow: hidden;
    }
    .fill {
      height: 100%;
      border-radius: inherit;
      background: linear-gradient(90deg, var(--river), var(--green));
    }
    .bar-value {
      text-align: right;
      color: var(--muted);
      font-variant-numeric: tabular-nums;
    }
    .evidence-grid {
      padding: 12px;
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 10px;
    }
    .evidence {
      min-height: 116px;
      padding: 12px;
      border: 1px solid var(--line);
      border-radius: 8px;
      background: #ffffff;
    }
    .evidence-title {
      color: #2c3b43;
      font-weight: 820;
      font-size: 13px;
      margin-bottom: 9px;
    }
    .evidence-number {
      font-size: 27px;
      line-height: 1;
      font-weight: 880;
      font-variant-numeric: tabular-nums;
    }
    .evidence-caption {
      margin-top: 8px;
      color: var(--muted);
      font-size: 13px;
      line-height: 1.35;
    }
    .explain {
      padding: 15px 16px 16px;
      display: grid;
      gap: 12px;
      color: #2e3f47;
      font-size: 14px;
      line-height: 1.48;
    }
    .explain b {
      color: var(--ink);
    }
    .logic-row {
      display: grid;
      grid-template-columns: 28px 1fr;
      gap: 10px;
      align-items: start;
    }
    .logic-no {
      width: 26px;
      height: 26px;
      border-radius: 8px;
      display: grid;
      place-items: center;
      background: #eaf2f8;
      color: var(--blue);
      font-weight: 860;
      font-size: 13px;
    }
    .demo-backdrop {
      position: fixed;
      inset: 0;
      z-index: 15;
      background:
        radial-gradient(circle at 50% 42%, rgba(32,95,159,.10), rgba(16,40,51,.26) 62%),
        rgba(16,40,51,.24);
      opacity: 0;
      pointer-events: none;
      transition: opacity .36s ease;
      backdrop-filter: blur(.35px);
    }
    .demo-backdrop.visible {
      opacity: 1;
    }
    .demo-panel {
      position: fixed;
      left: 50%;
      right: auto;
      top: 88px;
      bottom: auto;
      z-index: 30;
      width: min(640px, calc(100vw - 48px));
      padding: 22px 24px 20px;
      border-radius: 8px;
      border: 1px solid rgba(255,255,255,.58);
      background: linear-gradient(180deg, rgba(255,255,255,.99), rgba(246,251,253,.99));
      box-shadow:
        0 30px 90px rgba(2, 14, 21, .38),
        0 0 0 1px rgba(32,95,159,.16);
      opacity: 0;
      transform: translateX(-50%) translateY(-24px) scale(.96);
      pointer-events: none;
      transition:
        opacity .28s ease,
        transform .42s cubic-bezier(.2,.8,.2,1);
    }
    .demo-panel.visible {
      opacity: 1;
      transform: translateX(-50%) translateY(0) scale(1);
    }
    .demo-panel.visible.switching {
      opacity: .16;
      transform: translateX(-50%) translateY(-10px) scale(.98);
    }
    .demo-kicker {
      color: var(--blue);
      font-size: 13px;
      font-weight: 860;
      text-transform: uppercase;
      margin-bottom: 7px;
    }
    .demo-title {
      font-size: 27px;
      line-height: 1.22;
      font-weight: 860;
      margin-bottom: 8px;
    }
    .demo-body {
      color: #2e3f47;
      font-size: 17px;
      line-height: 1.44;
    }
    .demo-progress {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      margin-top: 16px;
      color: var(--muted);
      font-size: 13px;
      font-weight: 760;
    }
    .demo-track {
      flex: 1;
      height: 8px;
      border-radius: 999px;
      background: #e5edf2;
      overflow: hidden;
    }
    .demo-bar {
      height: 100%;
      width: 0;
      border-radius: inherit;
      background: linear-gradient(90deg, var(--blue), var(--green));
      transition: width .42s ease;
    }
    .demo-highlight {
      position: relative;
      z-index: 24;
      outline: 4px solid rgba(68,155,222,.96);
      outline-offset: 8px;
      box-shadow:
        0 0 0 12px rgba(68,155,222,.22),
        0 28px 76px rgba(2,14,21,.34),
        var(--shadow) !important;
      transform: scale(1.014);
      transform-origin: center;
      transition:
        transform .45s cubic-bezier(.2,.8,.2,1),
        box-shadow .45s ease,
        outline-color .45s ease;
      scroll-margin: 32px;
      animation: demo-focus-in .46s cubic-bezier(.2,.8,.2,1), demo-focus-pulse 2.7s ease-in-out .46s infinite;
    }
    .demo-highlight-exit {
      position: relative;
      z-index: 22;
      transform: scale(1);
      outline: 0 solid transparent;
      box-shadow: 0 0 0 0 rgba(68,155,222,0), var(--shadow) !important;
      transition:
        transform .34s ease,
        box-shadow .34s ease,
        outline-color .34s ease;
    }
    @keyframes demo-focus-in {
      from {
        transform: scale(.986);
        outline-color: rgba(68,155,222,0);
        box-shadow: 0 0 0 0 rgba(68,155,222,0), var(--shadow);
      }
      to {
        transform: scale(1.014);
        outline-color: rgba(68,155,222,.96);
      }
    }
    @keyframes demo-focus-pulse {
      0%, 100% {
        box-shadow:
          0 0 0 12px rgba(68,155,222,.22),
          0 28px 76px rgba(2,14,21,.34),
          var(--shadow);
      }
      50% {
        box-shadow:
          0 0 0 18px rgba(68,155,222,.12),
          0 34px 86px rgba(2,14,21,.38),
          var(--shadow);
      }
    }
    @media (max-width: 1260px) {
      .decision-grid, .lower-grid { grid-template-columns: 1fr; }
      .decision-grid { height: auto; }
      .decision-panel { min-height: auto; }
      .map-panel { min-height: 620px; }
    }
    @media (max-width: 760px) {
      .topbar {
        align-items: flex-start;
        flex-direction: column;
        padding-left: 15px;
        padding-right: 15px;
      }
      .header-actions, .source-row { justify-content: flex-start; }
      main { padding: 15px; }
      body.demo-active main { padding-top: 230px; }
      .tagline { white-space: normal; }
      .winner { font-size: 34px; }
      .decision-metrics, .evidence-grid { grid-template-columns: 1fr; }
      .metric.big { grid-template-columns: 1fr; }
      .map-wrap { min-height: 520px; }
      .panel-head {
        align-items: flex-start;
        flex-direction: column;
      }
      .panel-note { text-align: left; }
      .rank-item { grid-template-columns: 34px 1fr; }
      .rank-score {
        grid-column: 2;
        text-align: left;
      }
      .bar-row { grid-template-columns: 92px 1fr 48px; }
      .demo-panel {
        left: 15px;
        right: 15px;
        top: 15px;
        bottom: auto;
        width: auto;
        padding: 17px 18px 16px;
        transform: translateY(-18px) scale(.96);
      }
      .demo-panel.visible {
        transform: translateY(0) scale(1);
      }
      .demo-panel.visible.switching {
        transform: translateY(-8px) scale(.98);
      }
      .demo-title { font-size: 21px; }
      .demo-body { font-size: 15px; }
      .demo-highlight {
        outline-offset: 5px;
        transform: scale(1.006);
      }
      .raw-map-panel {
        left: 12px;
        right: 12px;
        width: auto;
        max-height: 260px;
      }
      .raw-node-row {
        grid-template-columns: 1fr;
      }
      .raw-node-type {
        justify-self: start;
      }
    }
  </style>
</head>
<body>
  <header class="topbar">
    <div class="brand">
      <div class="mark" aria-hidden="true"></div>
      <div>
        <h1 data-i18n="appTitle"></h1>
        <div class="tagline" data-i18n="tagline"></div>
      </div>
    </div>
    <div class="header-actions">
      <button type="button" class="demo-btn" id="demoButton" data-i18n="demoButton" aria-pressed="false"></button>
      <button type="button" class="data-btn" id="dataModeButton" data-i18n="dataModeButton" aria-pressed="false"></button>
      <div class="source-row">
        <span class="chip">Copernicus ERA5-Land</span>
        <span class="chip">CEMS GloFAS</span>
        <span class="chip">IMGW</span>
        <span class="chip">EMSR756</span>
      </div>
      <div class="lang-switch" role="group" aria-label="Language">
        <button type="button" class="lang-btn active" data-lang="pl" aria-pressed="true">PL</button>
        <button type="button" class="lang-btn" data-lang="en" aria-pressed="false">EN</button>
      </div>
    </div>
  </header>

  <div class="demo-backdrop" id="demoBackdrop" aria-hidden="true"></div>
  <div class="demo-panel" id="demoPanel" aria-live="polite">
    <div class="demo-kicker" id="demoKicker"></div>
    <div class="demo-title" id="demoTitle"></div>
    <div class="demo-body" id="demoBody"></div>
    <div class="demo-progress">
      <span id="demoStepText"></span>
      <div class="demo-track" aria-hidden="true"><div class="demo-bar" id="demoBar"></div></div>
    </div>
  </div>

  <main>
    <section class="decision-grid">
      <article class="decision-panel algorithm-panel">
        <div class="decision-hero">
          <div class="eyebrow" data-i18n="heroEyebrow"></div>
          <h2 class="winner" id="winnerName"></h2>
          <p class="claim" id="winnerClaim"></p>
        </div>
        <div class="decision-metrics">
          <div class="metric big">
            <div>
              <div class="label" data-i18n="metricRiskReduction"></div>
              <div class="value delta-good"><span id="riskReductionPct"></span>%</div>
              <div class="unit" id="riskReductionText"></div>
            </div>
            <div>
              <div class="label" data-i18n="metricStability"></div>
              <div class="value small"><span id="stabilityPct"></span>%</div>
              <div class="unit" data-i18n="metricStabilityUnit"></div>
            </div>
          </div>
          <div class="metric">
            <div class="label" data-i18n="metricSettlements"></div>
            <div class="value"><span id="settlementCount"></span></div>
            <div class="unit" id="settlementNames"></div>
          </div>
          <div class="metric">
            <div class="label" data-i18n="metricCost"></div>
            <div class="value small"><span id="costMEur"></span> <span data-i18n="millionEur"></span></div>
            <div class="unit" data-i18n="metricCostUnit"></div>
          </div>
          <div class="metric">
            <div class="label" data-i18n="metricBenefitCost"></div>
            <div class="value small"><span id="benefitCost"></span></div>
            <div class="unit" data-i18n="metricBenefitCostUnit"></div>
          </div>
        </div>
      </article>

      <article class="decision-panel raw-panel">
        <div class="decision-hero">
          <div class="eyebrow" data-i18n="rawHeroEyebrow"></div>
          <h2 class="winner" data-i18n="rawHeroTitle"></h2>
          <p class="claim" data-i18n="rawHeroClaim"></p>
        </div>
        <div class="decision-metrics raw-metrics">
          <div class="metric">
            <div class="label" data-i18n="rawMetricNodes"></div>
            <div class="value"><span id="rawNodeCount"></span></div>
            <div class="unit" data-i18n="rawMetricNodesUnit"></div>
          </div>
          <div class="metric">
            <div class="label" data-i18n="rawMetricCandidates"></div>
            <div class="value"><span id="rawCandidateCount"></span></div>
            <div class="unit" data-i18n="rawMetricCandidatesUnit"></div>
          </div>
          <div class="metric">
            <div class="label" data-i18n="rawMetricRain"></div>
            <div class="value small"><span id="rawMeanRain"></span> mm</div>
            <div class="unit" data-i18n="rawMetricRainUnit"></div>
          </div>
          <div class="metric">
            <div class="label" data-i18n="rawMetricEvidence"></div>
            <div class="value"><span id="rawEvidenceCount"></span></div>
            <div class="unit" data-i18n="rawMetricEvidenceUnit"></div>
          </div>
        </div>
        <div class="raw-node-list" id="rawNodeList"></div>
      </article>

      <article class="panel map-panel">
        <div class="panel-head">
          <h2 data-i18n="mapTitle"></h2>
          <div class="panel-note" data-i18n="mapNote"></div>
        </div>
        <div class="map-wrap" id="mapWrap">
          <div class="tile-layer" id="tileLayer" aria-hidden="true"></div>
          <svg id="riskMap" role="img"></svg>
          <div class="map-callout" id="mapCallout"></div>
          <div class="raw-map-panel" id="rawMapPanel"></div>
          <div class="tooltip" id="tooltip"></div>
          <div class="legend"><span data-i18n="legendLow"></span><div class="scale"></div><span data-i18n="legendHigh"></span></div>
          <div class="attribution">© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> © <a href="https://carto.com/attributions">CARTO</a></div>
        </div>
      </article>
    </section>

    <section class="lower-grid">
      <article class="panel">
        <div class="panel-head">
          <h2 data-i18n="rankingTitle"></h2>
          <div class="panel-note" data-i18n="rankingNote"></div>
        </div>
        <div class="rank-list" id="rankingList"></div>
      </article>

      <article class="panel">
        <div class="panel-head">
          <h2 data-i18n="whyTitle"></h2>
          <div class="panel-note" data-i18n="whyNote"></div>
        </div>
        <div class="bars" id="riskBars"></div>
        <div class="explain" id="decisionExplain"></div>
      </article>

      <article class="panel">
        <div class="panel-head">
          <h2 data-i18n="evidenceTitle"></h2>
          <div class="panel-note" data-i18n="evidenceNote"></div>
        </div>
        <div class="evidence-grid" id="evidenceGrid"></div>
      </article>
    </section>
  </main>

  <script>
    const DATA = $payload;
    const I18N = {
      pl: {
        locale: "pl-PL",
        documentTitle: "Priorytetyzator inwestycji retencyjnych",
        appTitle: "Priorytetyzator inwestycji retencyjnych",
        tagline: "Ranking pierwszej analizy wykonalności retencji dla zarządców wód, oparty o Copernicus, IMGW, CEMS GloFAS i EMSR756.",
        demoButton: "Demo",
        demoStop: "Stop",
        dataModeButton: "Dane punktów",
        dataModeStop: "Widok decyzji",
        demoKicker: "Tryb prezentacji",
        demoStep: "Krok",
        heroEyebrow: "Rekomendacja algorytmu",
        rawHeroEyebrow: "Widok przed rekomendacją",
        rawHeroTitle: "Punkty i dane wejściowe",
        rawHeroClaim: "Ten widok pokazuje dostępne dane dla punktów w modelu bez wyboru najlepszego miejsca, rankingu i warstwy ryzyka.",
        rawMetricNodes: "Punkty modelu",
        rawMetricNodesUnit: "węzły rzeki i punkty obserwacji",
        rawMetricCandidates: "Korytarze kandydackie",
        rawMetricCandidatesUnit: "miejsca, gdzie można rozważyć dodatkową retencję",
        rawMetricRain: "Średni opad 120h",
        rawMetricRainUnit: "Copernicus ERA5-Land, 11-16.09.2024",
        rawMetricEvidence: "Punkty z EMSR756",
        rawMetricEvidenceUnit: "powiązane z oficjalnym śladem powodzi",
        rawMapTitle: "Surowe dane przy punktach",
        rawMapNote: "Bez zwycięzcy i bez ryzyka: tylko lokalizacja, opad, wilgotność, GloFAS i dowód EMS.",
        rawNoData: "brak danych",
        rawRain: "opad",
        rawSoil: "wilgotność",
        rawGlofas: "GloFAS",
        rawCems: "EMS",
        rawRetained: "retencja",
        rawCoords: "współrzędne",
        rawSiteTypes: {
          candidate: "kandydat",
          existing_retention: "retencja istniejąca",
          gauge_exposure: "wodowskaz",
          model_node: "węzeł"
        },
        metricRiskReduction: "Redukcja ryzyka w korytarzu poniżej",
        metricStability: "Stabilność decyzji",
        metricStabilityUnit: "próbek uncertainty z tym samym zwycięzcą",
        metricSettlements: "Chronione miejscowości",
        metricCost: "Koszt screeningowy",
        metricCostUnit: "porównywalny proxy kosztu, nie kosztorys budowlany",
        metricBenefitCost: "Efekt / koszt",
        metricBenefitCostUnit: "ważone punkty redukcji na mln EUR",
        millionEur: "mln EUR",
        mapTitle: "Mapa decyzji: gdzie interweniować",
        mapNote: "kolor = ryzyko bazowe, numer = ranking lokalizacji",
        rawMapPanelTitle: "Mapa danych: co wiemy o punktach",
        rawMapPanelNote: "kolor = typ punktu, bez rankingu i warstwy ryzyka",
        mapAria: "Mapa ryzyka i rekomendowanej lokalizacji",
        legendLow: "niższe",
        legendHigh: "wyższe ryzyko",
        rankingTitle: "Ranking lokalizacji",
        rankingNote: "",
        whyTitle: "Dlaczego ta lokalizacja wygrywa",
        whyNote: "",
        evidenceTitle: "Podstawa dowodowa decyzji",
        evidenceNote: "",
        winnerClaim: "Algorytm wskazuje ten punkt jako najlepszy bilans redukcji ryzyka, liczby miejscowości poniżej i kosztu screeningowego.",
        mapCalloutPrefix: "Najlepszy punkt: ",
        mapCalloutBody: "Ranking powstaje przed mapą: z opadu ERA5-Land, wilgotności GloFAS, kalibracji IMGW i dowodu zalania EMSR756.",
        mapWinnerBadge: "Wybór #1",
        riskReductionText: "pkt z",
        baselineRiskText: "pkt ryzyka bazowego",
        protectedTownSuffix: "pierwsze z listy chronionych miejscowości",
        rankingWinner: "wybór #1",
        rankingReduction: "redukcji",
        rankingSettlements: "miejscowości",
        rankingMcm: "mln m³",
        rankingScore: "score",
        tooltipRisk: "Ryzyko bazowe",
        tooltipPeak: "Szczyt odpływu",
        tooltipVolume: "Objętość odpływu",
        tooltipRanking: "Ranking lokalizacji",
        tooltipRiskReduction: "Redukcja ryzyka",
        tooltipSettlements: "Miejscowości chronione",
        evidenceEraCaption: "najwyższa suma 120h: ",
        evidenceEraMean: "; średnia po węzłach ",
        evidenceImgwCaption: "zaobserwowany szczyt na stacji BARDO podczas 11-20.09.2024",
        evidenceEmsCaption: "maksymalny zasięg zalania AOI03 Nysa w produktach EMS",
        evidenceGlofasCaption: "najwyższy wyekstrahowany dis24: ",
        evidenceFinanceTitle: "Kontekst finansowania",
        evidenceFinanceCaption: "wydatki 2024 na gospodarkę ściekową i ochronę wód",
        explainRealInput: "<b>Realne wejście:</b> opad 120h i wilgotność gleby są liczone per węzeł z Copernicus ERA5-Land oraz CEMS GloFAS, a nie z ręcznie wpisanej burzy demo.",
        explainValidationStart: "<b>Walidacja zdarzenia:</b> IMGW pokazuje BARDO ",
        explainValidationNysa: " m³/s, NYSA ",
        explainValidationSkorogoszcz: " m³/s i SKOROGOSZCZ ",
        explainValidationEnd: " m³/s.",
        explainDecisionStart: "<b>Decyzja przestrzenna:</b> ",
        explainDecisionMiddle: " chroni ",
        explainDecisionEnd: " miejscowości niżej w sieci i daje najlepszy efekt/koszt wśród ",
        explainDecisionCandidates: " kandydatów.",
        explainBusiness: "<b>Wartość dla kupującego:</b> to skraca listę drogich analiz terenowych do miejsc z najlepszym efektem/kosztem i daje audytowalny materiał pod plan inwestycyjny.",
        demoSteps: [
          {
            target: ".decision-hero",
            anchor: "top",
            title: "Decyzja na pierwszym ekranie",
            body: "Produkt zaczyna od rekomendacji inwestycyjnej: Kamieniec Ząbkowicki jest pierwszym korytarzem do sprawdzenia przed projektowaniem."
          },
          {
            target: "#mapWrap",
            anchor: "top",
            title: "Mapa wyjaśnia ranking",
            body: "Kolor pokazuje ryzyko bazowe, numery pokazują pozycję kandydatów, a podpisy pozostają nad punktami i liniami rzeki."
          },
          {
            target: ".metric.big",
            anchor: "top",
            title: "Ryzyko i stabilność",
            body: "Wynik łączy redukcję ryzyka w korytarzu poniżej z odpornością decyzji na zmianę założeń wejściowych."
          }
        ],
        nodeNames: {
          upper_nysa: "Górna Nysa Kłodzka",
          biala_ladecka: "Dopływ Biała Lądecka",
          klodzko_reach: "Węzeł Kłodzko",
          bardo_kamieniec_reach: "Kamieniec Ząbkowicki",
          topola_kozielno_reach: "Kaskada Topola-Kozielno",
          otmuchow_reach: "Zbiornik Otmuchów",
          nysa_reach: "Zbiornik Nysa",
          downstream_lewin_brzeg: "Korytarz Lewin-Brzeg"
        },
        nodeShort: {
          upper_nysa: "Górna Nysa",
          biala_ladecka: "Biała Lądecka",
          klodzko_reach: "Kłodzko",
          bardo_kamieniec_reach: "Kamieniec Ząbk.",
          topola_kozielno_reach: "Topola-Kozielno",
          otmuchow_reach: "Otmuchów",
          nysa_reach: "Nysa",
          downstream_lewin_brzeg: "Lewin-Brzeg"
        }
      },
      en: {
        locale: "en-US",
        documentTitle: "Retention Investment Prioritizer",
        appTitle: "Retention Investment Prioritizer",
        tagline: "Ranks the first retention feasibility study for water authorities, backed by Copernicus, IMGW, CEMS GloFAS and EMSR756.",
        demoButton: "Demo",
        demoStop: "Stop",
        dataModeButton: "Site data",
        dataModeStop: "Decision view",
        demoKicker: "Presentation mode",
        demoStep: "Step",
        heroEyebrow: "Algorithm recommendation",
        rawHeroEyebrow: "Before the recommendation",
        rawHeroTitle: "Candidate points and inputs",
        rawHeroClaim: "This view shows the available data at each model point before the algorithm chooses a best site, rank, or risk layer.",
        rawMetricNodes: "Model points",
        rawMetricNodesUnit: "river nodes and observation points",
        rawMetricCandidates: "Candidate corridors",
        rawMetricCandidatesUnit: "places where extra retention can be investigated",
        rawMetricRain: "Mean 120h rainfall",
        rawMetricRainUnit: "Copernicus ERA5-Land, 11-16 Sep 2024",
        rawMetricEvidence: "EMSR756-linked points",
        rawMetricEvidenceUnit: "matched to official flood evidence",
        rawMapTitle: "Raw point data",
        rawMapNote: "No winner and no risk layer: location, rainfall, wetness, GloFAS and EMS evidence only.",
        rawNoData: "no data",
        rawRain: "rain",
        rawSoil: "wetness",
        rawGlofas: "GloFAS",
        rawCems: "EMS",
        rawRetained: "retention",
        rawCoords: "coords",
        rawSiteTypes: {
          candidate: "candidate",
          existing_retention: "existing retention",
          gauge_exposure: "gauge",
          model_node: "node"
        },
        metricRiskReduction: "Risk reduction in the downstream corridor",
        metricStability: "Decision stability",
        metricStabilityUnit: "uncertainty samples with the same winner",
        metricSettlements: "Protected settlements",
        metricCost: "Screening cost",
        metricCostUnit: "comparable cost proxy, not a construction estimate",
        metricBenefitCost: "Effect / cost",
        metricBenefitCostUnit: "weighted reduction points per million EUR",
        millionEur: "m EUR",
        mapTitle: "Decision map: where to intervene",
        mapNote: "colour = baseline risk, number = location ranking",
        rawMapPanelTitle: "Evidence map: what we know at each point",
        rawMapPanelNote: "colour = point type, no ranking or risk layer",
        mapAria: "Risk map and recommended retention location",
        legendLow: "lower",
        legendHigh: "higher risk",
        rankingTitle: "Location ranking",
        rankingNote: "",
        whyTitle: "Why this location wins",
        whyNote: "",
        evidenceTitle: "Decision Evidence Base",
        evidenceNote: "",
        winnerClaim: "The algorithm selects this point as the best balance of risk reduction, downstream settlements protected, and screening cost.",
        mapCalloutPrefix: "Best point: ",
        mapCalloutBody: "The ranking is computed before the map: from ERA5-Land rainfall, GloFAS wetness, IMGW calibration, and EMSR756 flood evidence.",
        mapWinnerBadge: "Choice #1",
        riskReductionText: "pts out of",
        baselineRiskText: "baseline risk pts",
        protectedTownSuffix: "first protected settlements on the list",
        rankingWinner: "choice #1",
        rankingReduction: "reduction",
        rankingSettlements: "settlements",
        rankingMcm: "million m³",
        rankingScore: "score",
        tooltipRisk: "Baseline risk",
        tooltipPeak: "Outflow peak",
        tooltipVolume: "Outflow volume",
        tooltipRanking: "Location ranking",
        tooltipRiskReduction: "Risk reduction",
        tooltipSettlements: "Protected settlements",
        evidenceEraCaption: "highest 120h total: ",
        evidenceEraMean: "; node average ",
        evidenceImgwCaption: "observed peak at BARDO station during 11-20 Sep 2024",
        evidenceEmsCaption: "maximum AOI03 Nysa flood extent in EMS products",
        evidenceGlofasCaption: "highest extracted dis24: ",
        evidenceFinanceTitle: "Financing context",
        evidenceFinanceCaption: "2024 spending on wastewater management and water protection",
        explainRealInput: "<b>Real input:</b> 120h rainfall and soil wetness are calculated per node from Copernicus ERA5-Land and CEMS GloFAS, not from a hand-written demo storm.",
        explainValidationStart: "<b>Event validation:</b> IMGW shows BARDO ",
        explainValidationNysa: " m³/s, NYSA ",
        explainValidationSkorogoszcz: " m³/s, and SKOROGOSZCZ ",
        explainValidationEnd: " m³/s.",
        explainDecisionStart: "<b>Spatial decision:</b> ",
        explainDecisionMiddle: " protects ",
        explainDecisionEnd: " downstream settlements and gives the best effect/cost among ",
        explainDecisionCandidates: " candidates.",
        explainBusiness: "<b>Value for the buyer:</b> it narrows expensive field analyses to the locations with the strongest effect/cost and creates auditable material for the investment plan.",
        demoSteps: [
          {
            target: ".decision-hero",
            anchor: "top",
            title: "Decision first",
            body: "The product opens with an investment recommendation: Kamieniec Ząbkowicki is the first corridor to inspect before design money is spent."
          },
          {
            target: "#mapWrap",
            anchor: "top",
            title: "The map explains the ranking",
            body: "Colour shows baseline risk, numbers show candidate rank, and zone labels stay above river lines and point markers."
          },
          {
            target: ".metric.big",
            anchor: "top",
            title: "Risk and stability",
            body: "The score combines downstream risk reduction with the stability of the decision under changing input assumptions."
          }
        ],
        nodeNames: {
          upper_nysa: "Upper Nysa Kłodzka",
          biala_ladecka: "Biała Lądecka tributary",
          klodzko_reach: "Kłodzko junction",
          bardo_kamieniec_reach: "Kamieniec Ząbkowicki",
          topola_kozielno_reach: "Topola-Kozielno cascade",
          otmuchow_reach: "Otmuchów reservoir",
          nysa_reach: "Nysa reservoir",
          downstream_lewin_brzeg: "Lewin-Brzeg corridor"
        },
        nodeShort: {
          upper_nysa: "Upper Nysa",
          biala_ladecka: "Biała Lądecka",
          klodzko_reach: "Kłodzko",
          bardo_kamieniec_reach: "Kamieniec",
          topola_kozielno_reach: "Topola-Kozielno",
          otmuchow_reach: "Otmuchów",
          nysa_reach: "Nysa",
          downstream_lewin_brzeg: "Lewin-Brzeg"
        }
      }
    };
    let currentLang = "en";
    try {
      const savedLang = window.localStorage.getItem("risk-dashboard-language");
      if (savedLang === "en" || savedLang === "pl") currentLang = savedLang;
    } catch (_err) {}
    let dataMode = window.location.hash === "#raw";
    document.body.classList.toggle("raw-mode-active", dataMode);
    let fmt = new Intl.NumberFormat(I18N[currentLang].locale);
    let fmt1 = new Intl.NumberFormat(I18N[currentLang].locale, { maximumFractionDigits: 1 });
    const mapEl = document.getElementById("riskMap");
    const tileLayer = document.getElementById("tileLayer");
    const tooltip = document.getElementById("tooltip");
    const mapWrap = document.getElementById("mapWrap");
    const rawMapPanel = document.getElementById("rawMapPanel");
    const demoButton = document.getElementById("demoButton");
    const dataModeButton = document.getElementById("dataModeButton");
    const demoBackdrop = document.getElementById("demoBackdrop");
    const demoPanel = document.getElementById("demoPanel");
    const demoKicker = document.getElementById("demoKicker");
    const demoTitle = document.getElementById("demoTitle");
    const demoBody = document.getElementById("demoBody");
    const demoStepText = document.getElementById("demoStepText");
    const demoBar = document.getElementById("demoBar");
    const tileSize = 256;
    const demoStepMs = 7200;
    let demoTimer = null;
    let demoTransitionTimer = null;
    let demoIndex = 0;
    let demoRunning = false;

    const bestCandidate = DATA.ranking[0];

    function t() {
      return I18N[currentLang];
    }

    function setFormatters() {
      fmt = new Intl.NumberFormat(t().locale);
      fmt1 = new Intl.NumberFormat(t().locale, { maximumFractionDigits: 1 });
    }

    function nodeName(id) {
      return t().nodeNames[id] || (nodesById[id] && nodesById[id].name) || id;
    }

    function nodeShort(id) {
      return t().nodeShort[id] || nodeName(id);
    }

    function siteTypeLabel(type) {
      return (t().rawSiteTypes && t().rawSiteTypes[type]) || type || "";
    }

    function rawColor(type) {
      return {
        candidate: "#205f9f",
        existing_retention: "#238b5f",
        gauge_exposure: "#cf8a1c",
        model_node: "#657983"
      }[type] || "#657983";
    }

    function rawNumber(value, suffix, digits = 1) {
      if (value === null || value === undefined || Number.isNaN(Number(value))) {
        return t().rawNoData;
      }
      const formatter = new Intl.NumberFormat(t().locale, {
        minimumFractionDigits: digits > 1 ? digits : 0,
        maximumFractionDigits: digits
      });
      return formatter.format(Number(value)) + (suffix ? " " + suffix : "");
    }

    function evidenceCards() {
      return [
        {
          label: "Copernicus ERA5-Land",
          value: fmt1.format(DATA.kpis.maxEraRainMm) + " mm",
          caption: t().evidenceEraCaption + nodeShort(DATA.kpis.maxEraRainNodeId) + t().evidenceEraMean + fmt1.format(DATA.kpis.meanEraRainMm) + " mm"
        },
        {
          label: "IMGW hydro",
          value: fmt.format(DATA.kpis.imgwBardoPeak) + " m³/s",
          caption: t().evidenceImgwCaption
        },
        {
          label: "Copernicus EMSR756",
          value: fmt.format(Math.round(DATA.kpis.cemsNysaMaxExtentHa)) + " ha",
          caption: t().evidenceEmsCaption
        },
        {
          label: "CEMS GloFAS",
          value: fmt1.format(DATA.kpis.glofasPeakM3s) + " m³/s",
          caption: t().evidenceGlofasCaption + nodeShort(DATA.kpis.glofasPeakNodeId)
        },
        {
          label: t().evidenceFinanceTitle,
          value: fmt1.format(DATA.kpis.annualWaterFinancingMPln) + " mln PLN",
          caption: t().evidenceFinanceCaption
        }
      ];
    }

    function explainRows() {
      return [
        t().explainRealInput,
        t().explainValidationStart + fmt.format(DATA.kpis.imgwBardoPeak) + t().explainValidationNysa +
          fmt.format(DATA.kpis.imgwNysaPeak) + t().explainValidationSkorogoszcz +
          fmt.format(DATA.kpis.imgwSkorogoszczPeak) + t().explainValidationEnd,
        t().explainDecisionStart + nodeName(bestCandidate.nodeId) + t().explainDecisionMiddle +
          fmt.format(DATA.kpis.protectedSettlementCount) + t().explainDecisionEnd +
          fmt.format(DATA.kpis.candidateCount) + t().explainDecisionCandidates,
        t().explainBusiness
      ];
    }

    function updateDemoButton() {
      demoButton.textContent = demoRunning ? t().demoStop : t().demoButton;
      demoButton.classList.toggle("active", demoRunning);
      demoButton.setAttribute("aria-pressed", String(demoRunning));
    }

    function updateDataModeButton() {
      dataModeButton.textContent = dataMode ? t().dataModeStop : t().dataModeButton;
      dataModeButton.classList.toggle("active", dataMode);
      dataModeButton.setAttribute("aria-pressed", String(dataMode));
    }

    function setDataMode(enabled, updateHash = true) {
      dataMode = Boolean(enabled);
      document.body.classList.toggle("raw-mode-active", dataMode);
      if (updateHash) {
        if (dataMode) {
          history.replaceState(null, "", "#raw");
        } else {
          history.replaceState(null, "", window.location.pathname + window.location.search);
        }
      }
      updateDataModeButton();
      renderDashboard();
      drawMap();
      window.requestAnimationFrame(() => {
        window.scrollTo({ top: 0, behavior: "smooth" });
      });
    }

    function renderRawSiteLists() {
      const rawNodes = DATA.nodes;
      const evidenceCount = rawNodes.filter(node => node.cemsAoi).length;
      document.getElementById("rawNodeCount").textContent = fmt.format(rawNodes.length);
      document.getElementById("rawCandidateCount").textContent =
        fmt.format(rawNodes.filter(node => node.isCandidate).length);
      document.getElementById("rawMeanRain").textContent = fmt1.format(DATA.kpis.meanEraRainMm);
      document.getElementById("rawEvidenceCount").textContent = fmt.format(evidenceCount);

      const rawNodeList = document.getElementById("rawNodeList");
      rawNodeList.innerHTML = "";
      rawNodes.forEach(node => {
        const el = document.createElement("div");
        el.className = "raw-node-row";
        const rain = rawNumber(node.eraRainMm, "mm");
        const wetness = rawNumber(node.glofasSoilWetness, "", 3);
        const metaParts = [
          t().rawRain + " " + rain,
          t().rawSoil + " " + wetness
        ];
        if (Number(node.retained) > 0) {
          metaParts.push(t().rawRetained + " " + rawNumber(node.retained, t().rankingMcm));
        }
        el.innerHTML =
          "<div>" +
            "<div class=\"raw-node-name\">" + nodeName(node.id) + "</div>" +
            "<div class=\"raw-node-meta\">" + metaParts.join(" · ") + "</div>" +
          "</div>" +
          "<div class=\"raw-node-type\" style=\"background:" + rawColor(node.siteType) + "\">" +
            siteTypeLabel(node.siteType) +
          "</div>";
        rawNodeList.appendChild(el);
      });

      rawMapPanel.innerHTML =
        "<div class=\"raw-map-head\">" +
          "<div class=\"raw-map-title\">" + t().rawMapTitle + "</div>" +
          "<div class=\"raw-map-note\">" + t().rawMapNote + "</div>" +
        "</div>" +
        "<div class=\"raw-map-list\">" +
          rawNodes.map(node => {
            const cems = node.cemsAoi
              ? t().rawCems + " " + node.cemsAoi + " · " + rawNumber(node.cemsFloodedAreaHa, "ha")
              : t().rawCems + " " + t().rawNoData;
            return "<div class=\"raw-map-row\">" +
              "<div class=\"raw-dot\" style=\"background:" + rawColor(node.siteType) + "\"></div>" +
              "<div>" +
                "<div class=\"raw-map-name\">" + nodeShort(node.id) + "</div>" +
                "<div class=\"raw-map-meta\">" + siteTypeLabel(node.siteType) + " · " + cems + "</div>" +
              "</div>" +
              "<div class=\"raw-map-value\">" +
                rawNumber(node.eraRainMm, "mm") + "<br>" +
                rawNumber(node.glofasPeakM3s, "m³/s") +
              "</div>" +
            "</div>";
          }).join("") +
        "</div>";
    }

    function clearDemoHighlight() {
      document.querySelectorAll(".demo-highlight").forEach(el => {
        el.classList.add("demo-highlight-exit");
        el.classList.remove("demo-highlight");
        window.setTimeout(() => el.classList.remove("demo-highlight-exit"), 360);
      });
    }

    function moveTargetAwayFromDemoPanel(target, anchor) {
      if (!target) return;
      const gap = window.innerWidth <= 760 ? 18 : 28;
      const panelBottom = demoPanel.getBoundingClientRect().bottom || 220;
      document.documentElement.style.scrollPaddingTop = Math.ceil(panelBottom + gap) + "px";
      target.scrollIntoView({ behavior: "smooth", block: "start" });
    }

    function showDemoStep(index) {
      const steps = t().demoSteps || [];
      if (!steps.length) return;
      clearTimeout(demoTimer);
      clearTimeout(demoTransitionTimer);
      demoPanel.classList.add("switching");

      demoTransitionTimer = setTimeout(() => {
        clearDemoHighlight();
        demoIndex = index % steps.length;
        const step = steps[demoIndex];
        const target = document.querySelector(step.target);
        const anchor = "top";
        demoPanel.dataset.anchor = anchor;

        demoKicker.textContent = t().demoKicker;
        demoTitle.textContent = step.title;
        demoBody.textContent = step.body;
        demoStepText.textContent = t().demoStep + " " + (demoIndex + 1) + "/" + steps.length;
        demoBar.style.width = ((demoIndex + 1) / steps.length * 100) + "%";

        if (target) {
          target.classList.add("demo-highlight");
          moveTargetAwayFromDemoPanel(target, anchor);
        }
        demoPanel.classList.remove("switching");
        demoTimer = setTimeout(() => showDemoStep(demoIndex + 1), demoStepMs);
      }, demoPanel.classList.contains("visible") ? 170 : 0);
    }

    function startDemo() {
      demoRunning = true;
      document.body.classList.add("demo-active");
      document.documentElement.classList.add("demo-active-root");
      demoBackdrop.classList.add("visible");
      demoPanel.classList.add("visible");
      updateDemoButton();
      showDemoStep(0);
    }

    function stopDemo() {
      demoRunning = false;
      clearTimeout(demoTimer);
      clearTimeout(demoTransitionTimer);
      clearDemoHighlight();
      document.body.classList.remove("demo-active");
      document.documentElement.classList.remove("demo-active-root");
      document.documentElement.style.scrollPaddingTop = "";
      demoBackdrop.classList.remove("visible");
      demoPanel.classList.remove("switching");
      demoPanel.classList.remove("visible");
      updateDemoButton();
    }

    function renderDashboard() {
      setFormatters();
      document.documentElement.lang = currentLang;
      document.title = t().documentTitle;
      mapEl.setAttribute("aria-label", t().mapAria);
      document.querySelectorAll("[data-i18n]").forEach(el => {
        const key = el.getAttribute("data-i18n");
        el.textContent = t()[key] || "";
      });
      const mapTitle = document.querySelector("[data-i18n='mapTitle']");
      const mapNote = document.querySelector("[data-i18n='mapNote']");
      if (mapTitle) mapTitle.textContent = dataMode ? t().rawMapPanelTitle : t().mapTitle;
      if (mapNote) mapNote.textContent = dataMode ? t().rawMapPanelNote : t().mapNote;
      document.querySelectorAll(".lang-btn").forEach(button => {
        const active = button.getAttribute("data-lang") === currentLang;
        button.classList.toggle("active", active);
        button.setAttribute("aria-pressed", String(active));
      });
      updateDemoButton();
      updateDataModeButton();
      if (demoRunning) {
        showDemoStep(demoIndex);
      }
      renderRawSiteLists();

      document.getElementById("winnerName").textContent = nodeName(bestCandidate.nodeId);
      document.getElementById("winnerClaim").textContent = t().winnerClaim;
      document.getElementById("riskReductionPct").textContent = fmt1.format(DATA.kpis.riskReductionPct);
      document.getElementById("riskReductionText").textContent =
        fmt1.format(DATA.kpis.riskReduction) + " " + t().riskReductionText + " " +
        fmt1.format(DATA.kpis.baselineRisk) + " " + t().baselineRiskText;
      document.getElementById("stabilityPct").textContent = fmt1.format(DATA.kpis.topCandidateStabilityPct);
      document.getElementById("settlementCount").textContent = fmt.format(DATA.kpis.protectedSettlementCount);
      document.getElementById("settlementNames").textContent =
        DATA.kpis.protectedSettlements.slice(0, 4).join(", ") + " - " + t().protectedTownSuffix;
      document.getElementById("costMEur").textContent = fmt1.format(DATA.kpis.estimatedCostMEur);
      document.getElementById("benefitCost").textContent = DATA.kpis.benefitCostRatio.toFixed(2);
      document.getElementById("mapCallout").innerHTML =
        "<b>" + t().mapCalloutPrefix + nodeName(bestCandidate.nodeId) + ".</b><br>" + t().mapCalloutBody;

      const rankingList = document.getElementById("rankingList");
      rankingList.innerHTML = "";
      DATA.ranking.forEach((item, index) => {
        const el = document.createElement("div");
        el.className = "rank-item";
        const winner = index === 0 ? "<span class=\"winner-word\">" + t().rankingWinner + "</span>" : "";
        const towns = item.settlements.slice(0, 4).join(", ");
        el.innerHTML =
          "<div class=\"rank-no\">" + (index + 1) + "</div>" +
          "<div>" +
            "<div class=\"rank-title\">" + nodeName(item.nodeId) + " " + winner + "</div>" +
            "<div class=\"rank-meta\">" +
              "<span>" + fmt1.format(item.riskReductionPct) + "% " + t().rankingReduction + "</span>" +
              "<span>" + fmt.format(item.settlementCount) + " " + t().rankingSettlements + "</span>" +
              "<span>" + fmt1.format(item.estimatedCostMEur) + " " + t().millionEur + "</span>" +
              "<span>" + towns + "</span>" +
            "</div>" +
          "</div>" +
          "<div class=\"rank-score\">" + item.priorityScore.toFixed(2) + "<span>" + t().rankingScore + "</span></div>";
        rankingList.appendChild(el);
      });

      const bars = document.getElementById("riskBars");
      bars.innerHTML = "";
      const maxScore = Math.max(...DATA.ranking.map(item => item.priorityScore), 0.01);
      DATA.ranking.forEach(item => {
        const pct = Math.max(5, Math.min(100, (item.priorityScore / maxScore) * 100));
        const el = document.createElement("div");
        el.className = "bar-row";
        el.innerHTML =
          "<div class=\"bar-label\">" + nodeShort(item.nodeId) + "</div>" +
          "<div class=\"track\"><div class=\"fill\" style=\"width:" + pct + "%\"></div></div>" +
          "<div class=\"bar-value\">" + item.priorityScore.toFixed(1) + "</div>";
        bars.appendChild(el);
      });

      const decisionExplain = document.getElementById("decisionExplain");
      decisionExplain.innerHTML = "";
      explainRows().forEach((row, idx) => {
        const el = document.createElement("div");
        el.className = "logic-row";
        el.innerHTML = "<div class=\"logic-no\">" + (idx + 1) + "</div><div>" + row + "</div>";
        decisionExplain.appendChild(el);
      });

      const evidenceGrid = document.getElementById("evidenceGrid");
      evidenceGrid.innerHTML = "";
      evidenceCards().forEach(card => {
        const el = document.createElement("div");
        el.className = "evidence";
        el.innerHTML =
          "<div class=\"evidence-title\">" + card.label + "</div>" +
          "<div class=\"evidence-number\">" + card.value + "</div>" +
          "<div class=\"evidence-caption\">" + card.caption + "</div>";
        evidenceGrid.appendChild(el);
      });
    }

    document.querySelectorAll(".lang-btn").forEach(button => {
      button.addEventListener("click", () => {
        const nextLang = button.getAttribute("data-lang");
        if (nextLang !== "pl" && nextLang !== "en") return;
        currentLang = nextLang;
        try {
          window.localStorage.setItem("risk-dashboard-language", currentLang);
        } catch (_err) {}
        renderDashboard();
        drawMap();
      });
    });

    demoButton.addEventListener("click", () => {
      if (demoRunning) {
        stopDemo();
      } else {
        startDemo();
      }
    });

    dataModeButton.addEventListener("click", () => {
      if (demoRunning) stopDemo();
      setDataMode(!dataMode);
    });

    window.addEventListener("hashchange", () => {
      setDataMode(window.location.hash === "#raw", false);
    });

    const riskColor = risk => {
      if (risk >= 75) return "#cf4b3c";
      if (risk >= 45) return "#cf8a1c";
      return "#238b5f";
    };

    const nodesById = Object.fromEntries(DATA.nodes.map(node => [node.id, node]));
    const riverFeatures = DATA.riverGeometry || [];
    const riverPoints = riverFeatures.flatMap(feature =>
      (feature.segments || []).flatMap(segment => segment)
    );
    const lats = DATA.nodes.map(node => node.lat).concat(riverPoints.map(point => point[0]));
    const lons = DATA.nodes.map(node => node.lon).concat(riverPoints.map(point => point[1]));
    const bounds = {
      minLat: Math.min(...lats) - 0.10,
      maxLat: Math.max(...lats) + 0.10,
      minLon: Math.min(...lons) - 0.13,
      maxLon: Math.max(...lons) + 0.13
    };

    function worldPoint(lat, lon, zoom) {
      const scale = tileSize * Math.pow(2, zoom);
      const sinLat = Math.sin(lat * Math.PI / 180);
      return {
        x: (lon + 180) / 360 * scale,
        y: (0.5 - Math.log((1 + sinLat) / (1 - sinLat)) / (4 * Math.PI)) * scale
      };
    }

    function chooseZoom(width, height) {
      for (let zoom = 12; zoom >= 8; zoom -= 1) {
        const nw = worldPoint(bounds.maxLat, bounds.minLon, zoom);
        const se = worldPoint(bounds.minLat, bounds.maxLon, zoom);
        if ((se.x - nw.x) <= width - 70 && (se.y - nw.y) <= height - 70) {
          return zoom;
        }
      }
      return 8;
    }

    function svg(tag, attrs, text) {
      const el = document.createElementNS("http://www.w3.org/2000/svg", tag);
      Object.entries(attrs || {}).forEach(([key, value]) => el.setAttribute(key, value));
      if (text !== undefined) el.textContent = text;
      return el;
    }

    function linePath(points) {
      if (!points.length) return "";
      if (points.length === 1) return "M " + points[0][0] + " " + points[0][1];
      let d = "M " + points[0][0] + " " + points[0][1];
      for (let i = 1; i < points.length; i += 1) {
        d += " L " + points[i][0] + " " + points[i][1];
      }
      return d;
    }

    function box(x, y, width, height, pad = 0) {
      return {
        x1: x - pad,
        y1: y - pad,
        x2: x + width + pad,
        y2: y + height + pad
      };
    }

    function centeredBox(cx, cy, width, height, pad = 0) {
      return box(cx - width / 2, cy - height / 2, width, height, pad);
    }

    function boxesOverlap(a, b) {
      return a.x1 < b.x2 && a.x2 > b.x1 && a.y1 < b.y2 && a.y2 > b.y1;
    }

    function insideMap(candidate, width, height, margin = 8) {
      return candidate.x1 >= margin && candidate.y1 >= margin &&
        candidate.x2 <= width - margin && candidate.y2 <= height - margin;
    }

    function collisionScore(candidate, boxes) {
      return boxes.reduce((score, item) => {
        if (!boxesOverlap(candidate, item)) return score;
        const overlapX = Math.min(candidate.x2, item.x2) - Math.max(candidate.x1, item.x1);
        const overlapY = Math.min(candidate.y2, item.y2) - Math.max(candidate.y1, item.y1);
        return score + Math.max(0, overlapX) * Math.max(0, overlapY);
      }, 0);
    }

    function chooseMovable(candidates, boxes, width, height) {
      const inside = candidates.filter(item => insideMap(item.box, width, height));
      const pool = inside.length ? inside : candidates;
      const clear = pool.find(item => collisionScore(item.box, boxes) === 0);
      if (clear) return clear;
      return pool
        .map((item, index) => ({ item, score: collisionScore(item.box, boxes), index }))
        .sort((a, b) => a.score - b.score || a.index - b.index)[0].item;
    }

    function nodeLabelLayout(node, x, width, r) {
      const label = {
        bardo_kamieniec_reach: { x: r + 16, y: -18, anchor: "start" },
        topola_kozielno_reach: { x: r + 14, y: 18, anchor: "start" },
        otmuchow_reach: { x: r + 14, y: 31, anchor: "start" },
        nysa_reach: { x: r + 14, y: -2, anchor: "start" },
        klodzko_reach: { x: r + 14, y: 22, anchor: "start" },
        biala_ladecka: { x: r + 12, y: 8, anchor: "start" },
        upper_nysa: { x: r + 12, y: 4, anchor: "start" },
        downstream_lewin_brzeg: { x: r + 12, y: 4, anchor: "start" }
      }[node.id] || { x: r + 10, y: 4, anchor: "start" };
      if (x > width * .76) {
        label.x = -r - 10;
        label.anchor = "end";
      }
      return label;
    }

    function nodeLabelBox(node, x, y, width, r) {
      const label = nodeLabelLayout(node, x, width, r);
      const text = nodeShort(node.id);
      const textWidth = Math.max(48, text.length * 7.8);
      const left = label.anchor === "end" ? x + label.x - textWidth : x + label.x;
      return box(left, y + label.y - 12, textWidth, 17, 4);
    }

    function drawTiles(zoom, topLeft, width, height) {
      tileLayer.innerHTML = "";
      const minTileX = Math.floor(topLeft.x / tileSize);
      const maxTileX = Math.floor((topLeft.x + width) / tileSize);
      const minTileY = Math.floor(topLeft.y / tileSize);
      const maxTileY = Math.floor((topLeft.y + height) / tileSize);
      const tileCount = Math.pow(2, zoom);

      for (let x = minTileX; x <= maxTileX; x += 1) {
        for (let y = minTileY; y <= maxTileY; y += 1) {
          if (y < 0 || y >= tileCount) continue;
          const wrappedX = ((x % tileCount) + tileCount) % tileCount;
          const img = document.createElement("img");
          img.alt = "";
          img.loading = "lazy";
          img.decoding = "async";
          const subdomain = ["a", "b", "c", "d"][(Math.abs(wrappedX + y) % 4)];
          img.src = "https://" + subdomain + ".basemaps.cartocdn.com/rastertiles/voyager/" + zoom + "/" + wrappedX + "/" + y + ".png";
          img.style.left = Math.round(x * tileSize - topLeft.x) + "px";
          img.style.top = Math.round(y * tileSize - topLeft.y) + "px";
          tileLayer.appendChild(img);
        }
      }
    }

    function drawMap() {
      const rect = mapWrap.getBoundingClientRect();
      const width = Math.max(320, Math.round(rect.width));
      const height = Math.max(500, Math.round(rect.height));
      const zoom = chooseZoom(width, height);
      const nw = worldPoint(bounds.maxLat, bounds.minLon, zoom);
      const se = worldPoint(bounds.minLat, bounds.maxLon, zoom);
      const center = { x: (nw.x + se.x) / 2, y: (nw.y + se.y) / 2 };
      const topLeft = { x: center.x - width / 2, y: center.y - height / 2 };

      mapEl.setAttribute("viewBox", "0 0 " + width + " " + height);
      while (mapEl.firstChild) mapEl.removeChild(mapEl.firstChild);
      drawTiles(zoom, topLeft, width, height);

      const project = node => {
        const point = worldPoint(node.lat, node.lon, zoom);
        return [point.x - topLeft.x, point.y - topLeft.y];
      };
      const projectedNodes = DATA.nodes.map(node => {
        const [x, y] = project(node);
        return { node, x, y, r: 7 + Math.min(11, node.risk / 8.5) };
      });
      const fixedBoxes = [
        dataMode
          ? box(Math.max(16, width - Math.min(420, width - 32) - 16), 16, Math.min(420, width - 32), Math.min(height - 88, 520), 8)
          : box(16, 16, Math.min(360, width - 32), currentLang === "pl" ? 132 : 146, 8),
        box(16, height - 62, 280, 46, 8),
        box(width - 232, height - 38, 222, 28, 6)
      ];
      projectedNodes.forEach(({ node, x, y, r }) => {
        const circlePad = !dataMode && node.isTopChoice ? r + 16 : r + 7;
        fixedBoxes.push(centeredBox(x, y, circlePad * 2, circlePad * 2, 2));
        fixedBoxes.push(nodeLabelBox(node, x, y, width, r));
      });
      const placedBoxes = [];

      DATA.edges.forEach(([from, to]) => {
        const [x1, y1] = project(nodesById[from]);
        const [x2, y2] = project(nodesById[to]);
        mapEl.appendChild(svg("path", {
          d: "M " + x1 + " " + y1 + " L " + x2 + " " + y2,
          class: "catchment-link"
        }));
      });

      const projectLatLon = ([lat, lon]) => {
        const point = worldPoint(lat, lon, zoom);
        return [point.x - topLeft.x, point.y - topLeft.y];
      };
      const riverFeaturePath = kind => riverFeatures
        .filter(feature => feature.kind === kind)
        .flatMap(feature => feature.segments || [])
        .map(segment => linePath(segment.map(projectLatLon)))
        .filter(Boolean)
        .join(" ");
      const riverPath = riverFeaturePath("main");
      const tributaryPath = riverFeaturePath("tributary");
      if (riverPath) mapEl.appendChild(svg("path", { d: riverPath, class: "river-corridor" }));
      if (tributaryPath) mapEl.appendChild(svg("path", { d: tributaryPath, class: "tributary-line shadow" }));
      if (tributaryPath) mapEl.appendChild(svg("path", { d: tributaryPath, class: "tributary-line" }));
      if (riverPath) mapEl.appendChild(svg("path", { d: riverPath, class: "river-line shadow real" }));
      if (riverPath) mapEl.appendChild(svg("path", { d: riverPath, class: "river-line real" }));

      projectedNodes.forEach(({ node, x, y, r }) => {
        const g = svg("g", { class: "node", transform: "translate(" + x + "," + y + ")" });

        if (!dataMode && node.isTopChoice) {
          g.appendChild(svg("circle", { class: "winner-ring", r: r + 11 }));
          const badgeText = t().mapWinnerBadge;
          const badgeWidth = currentLang === "pl" ? 126 : 116;
          const badgeHeight = 42;
          const cardOptions = [
            { pillX: r + 32, pillY: -r - 54 },
            { pillX: r + 32, pillY: r + 22 },
            { pillX: -r - 32 - badgeWidth, pillY: -r - 54 },
            { pillX: -r - 32 - badgeWidth, pillY: r + 22 },
            { pillX: -badgeWidth / 2, pillY: -r - 70 },
            { pillX: -badgeWidth / 2, pillY: r + 32 }
          ].map(item => ({
            ...item,
            box: box(x + item.pillX, y + item.pillY, badgeWidth, badgeHeight, 7)
          }));
          const card = chooseMovable(cardOptions, fixedBoxes.concat(placedBoxes), width, height);
          const pillX = card.pillX;
          const pillY = card.pillY;
          placedBoxes.push(card.box);
          const connectorLeft = pillX + badgeWidth < -r;
          const connectorRight = pillX > r;
          const cardAnchorX = connectorLeft ? pillX + badgeWidth : connectorRight ? pillX : pillX + badgeWidth / 2;
          const nodeAnchorX = connectorLeft ? -r - 6 : connectorRight ? r + 6 : 0;
          g.appendChild(svg("line", {
            class: "winner-connector",
            x1: nodeAnchorX,
            y1: -r - 6,
            x2: cardAnchorX,
            y2: pillY + badgeHeight / 2
          }));
          g.appendChild(svg("rect", { class: "winner-card", x: pillX, y: pillY, width: badgeWidth, height: badgeHeight, rx: 8 }));
          g.appendChild(svg("rect", { class: "winner-card-accent", x: pillX, y: pillY, width: 7, height: badgeHeight, rx: 5 }));
          g.appendChild(svg("text", { class: "winner-card-title", x: pillX + 16, y: pillY + 16 }, badgeText));
          g.appendChild(svg("text", { class: "winner-card-subtitle", x: pillX + 16, y: pillY + 31 }, nodeShort(node.id)));
        }

        if (!dataMode && node.isCandidate) {
          const pinOptions = [
            { pinX: -r - 36, pinY: -r - 24 },
            { pinX: r + 36, pinY: -r - 24 },
            { pinX: -r - 36, pinY: r + 24 },
            { pinX: r + 36, pinY: r + 24 },
            { pinX: 0, pinY: -r - 44 },
            { pinX: 0, pinY: r + 44 }
          ].map(item => ({
            ...item,
            box: centeredBox(x + item.pinX, y + item.pinY, 22, 22, 5)
          }));
          const pin = chooseMovable(pinOptions, fixedBoxes.concat(placedBoxes), width, height);
          placedBoxes.push(pin.box);
          g.appendChild(svg("path", {
            class: "candidate-pin",
            d: "M " + pin.pinX + " " + (pin.pinY - 8) +
              " L " + (pin.pinX + 8) + " " + pin.pinY +
              " L " + pin.pinX + " " + (pin.pinY + 8) +
              " L " + (pin.pinX - 8) + " " + pin.pinY + " Z"
          }));
          g.appendChild(svg("text", { class: "candidate-rank", x: pin.pinX, y: pin.pinY }, String(node.candidateRank || "")));
        }

        g.appendChild(svg("circle", { class: "main", r, fill: dataMode ? rawColor(node.siteType) : riskColor(node.risk) }));
        g.addEventListener("mousemove", event => showTooltip(event, node));
        g.addEventListener("mouseleave", hideTooltip);
        mapEl.appendChild(g);
      });

      const labelLayer = svg("g", { class: "map-label-layer" });
      projectedNodes.forEach(({ node, x, y, r }) => {
        const label = nodeLabelLayout(node, x, width, r);
        labelLayer.appendChild(svg("text", {
          class: "map-label",
          x: x + label.x,
          y: y + label.y,
          "text-anchor": label.anchor
        }, nodeShort(node.id)));
      });
      mapEl.appendChild(labelLayer);
    }

    function showTooltip(event, node) {
      tooltip.style.display = "block";
      let html = "";
      html += "<strong>" + nodeName(node.id) + "</strong>";
      if (dataMode) {
        html += "<div class=\"tooltip-row\"><span>" + t().rawCoords + "</span><b>" +
          node.lat.toFixed(3) + ", " + node.lon.toFixed(3) + "</b></div>";
        html += "<div class=\"tooltip-row\"><span>" + t().rawRain + "</span><b>" +
          rawNumber(node.eraRainMm, "mm") + "</b></div>";
        html += "<div class=\"tooltip-row\"><span>" + t().rawSoil + "</span><b>" +
          rawNumber(node.glofasSoilWetness, "", 3) + "</b></div>";
        html += "<div class=\"tooltip-row\"><span>" + t().rawGlofas + "</span><b>" +
          rawNumber(node.glofasPeakM3s, "m³/s") + "</b></div>";
        html += "<div class=\"tooltip-row\"><span>" + t().rawRetained + "</span><b>" +
          rawNumber(node.retained, t().rankingMcm) + "</b></div>";
        if (node.cemsAoi) {
          html += "<div class=\"tooltip-row\"><span>" + t().rawCems + "</span><b>" +
            node.cemsAoi + " · " + rawNumber(node.cemsFloodedAreaHa, "ha") + "</b></div>";
        }
        tooltip.innerHTML = html;
        const rawRect = mapWrap.getBoundingClientRect();
        const rawLeft = Math.min(rawRect.width - 336, Math.max(12, event.clientX - rawRect.left + 14));
        const rawTop = Math.min(rawRect.height - 188, Math.max(12, event.clientY - rawRect.top + 14));
        tooltip.style.left = rawLeft + "px";
        tooltip.style.top = rawTop + "px";
        return;
      }
      html += "<div class=\"tooltip-row\"><span>" + t().tooltipRisk + "</span><b>" + node.risk + "</b></div>";
      html += "<div class=\"tooltip-row\"><span>" + t().tooltipPeak + "</span><b>" + fmt.format(Math.round(node.outflowPeak)) + " m³/s</b></div>";
      html += "<div class=\"tooltip-row\"><span>" + t().tooltipVolume + "</span><b>" + fmt1.format(node.outflowVolume) + " " + t().rankingMcm + "</b></div>";
      if (node.station) {
        html += "<div class=\"tooltip-row\"><span>IMGW " + node.station + "</span><b>" + fmt.format(Math.round(node.observedPeak)) + " m³/s</b></div>";
      }
      if (node.isCandidate) {
        html += "<div class=\"tooltip-row\"><span>" + t().tooltipRanking + "</span><b>#" + node.candidateRank + "</b></div>";
        html += "<div class=\"tooltip-row\"><span>" + t().tooltipRiskReduction + "</span><b>" + node.riskReductionPct + "%</b></div>";
        html += "<div class=\"tooltip-row\"><span>" + t().tooltipSettlements + "</span><b>" + fmt.format(node.protectedSettlementCount) + "</b></div>";
      }
      tooltip.innerHTML = html;
      const rect = mapWrap.getBoundingClientRect();
      const left = Math.min(rect.width - 336, Math.max(12, event.clientX - rect.left + 14));
      const top = Math.min(rect.height - 188, Math.max(12, event.clientY - rect.top + 14));
      tooltip.style.left = left + "px";
      tooltip.style.top = top + "px";
    }

    function hideTooltip() {
      tooltip.style.display = "none";
    }

    renderDashboard();
    drawMap();
    window.addEventListener("resize", drawMap);
  </script>
</body>
</html>
"""
    )
    return html.substitute(payload=payload)


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    data = build_dashboard_data()
    OUTPUT_JSON.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    OUTPUT_HTML.write_text(build_html(data), encoding="utf-8")
    print(OUTPUT_HTML)


if __name__ == "__main__":
    main()
