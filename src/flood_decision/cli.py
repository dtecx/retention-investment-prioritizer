from __future__ import annotations

import argparse
from dataclasses import asdict
from pathlib import Path

import pandas as pd

from flood_decision.basin_schema import build_network_json_from_csv, write_basin_template
from flood_decision.calibration import calibrate_network_to_json
from flood_decision.data_io import (
    load_rainfall_scenario,
    load_river_network,
    read_measurement_description,
    read_rpt_measurements,
    read_waterly_csv,
    save_json,
    write_rankings_csv,
)
from flood_decision.land_cover import apply_land_cover_to_network
from flood_decision.model.network import run_network, total_risk
from flood_decision.model.ranking import best_result_per_node, rank_retention_candidates
from flood_decision.scenario_builder import build_scenario_from_satellite_timeseries
from flood_decision.sources.cems import build_flood_evidence_from_cems_summary
from flood_decision.sources.efas import cds_request_template
from flood_decision.sources.era5land import build_normalized_era5land_csvs
from flood_decision.sources.glofas import extract_glofas_at_nodes
from flood_decision.sources.hsaf import source_notes as hsaf_source_notes
from flood_decision.sources.imgw import (
    IMGW_DAILY_PRECIP_URL,
    IMGW_HYDRO_DAILY_URL,
    IMGW_HYDRO_STATIONS_URL,
    download_public_file,
    filter_by_river,
    read_daily_hydro_zip,
    read_daily_precip_zip,
    read_hydro_station_list,
    source_notes as imgw_source_notes,
)
from flood_decision.sources.open_meteo import (
    download_nodes_archive,
    source_notes as open_meteo_source_notes,
)
from flood_decision.sources.sentinel import source_notes as sentinel_source_notes
from flood_decision.sources.urzad_statystyczny import build_retention_cost_priors
from flood_decision.uncertainty import analyze_ranking_uncertainty
from flood_decision.validation import validate_event_catalog
from flood_decision.water_quality import score_water_quality_timeseries


ROOT = Path(__file__).resolve().parents[2]
BASE_NETWORK = ROOT / "data" / "fixtures" / "nysa_klodzka_network.json"
REAL_NETWORK = ROOT / "data" / "fixtures" / "nysa_klodzka_network_calibrated.json"
DEMO_SCENARIO = ROOT / "data" / "fixtures" / "boris_like_scenario.json"
REAL_SCENARIO = ROOT / "data" / "fixtures" / "copernicus_boris_scenario.json"
DEFAULT_NETWORK = REAL_NETWORK
DEFAULT_SCENARIO = REAL_SCENARIO
DEFAULT_OUTPUT = ROOT / "outputs" / "copernicus_validation_calibrated"
DEMO_OUTPUT = ROOT / "outputs" / "nysa_validation"
DEFAULT_STATION_MAP = ROOT / "data" / "fixtures" / "nysa_imgw_node_station_map.csv"
DEFAULT_NODE_COORDS = ROOT / "data" / "fixtures" / "nysa_node_coordinates.csv"
DEFAULT_STATYSTYCZNY_DIR = ROOT / "data" / "raw" / "urzad_statystyczny"
DEFAULT_CEMS_NODE_MAP = ROOT / "data" / "fixtures" / "nysa_cems_node_map.csv"


def _parse_storage_options(raw: str) -> list[float]:
    return [float(item.strip()) for item in raw.split(",") if item.strip()]


def _ranking_row(result) -> dict[str, object]:
    row = asdict(result)
    row["baseline_risk"] = round(result.baseline_risk, 3)
    row["simulated_risk"] = round(result.simulated_risk, 3)
    row["risk_reduction"] = round(result.risk_reduction, 3)
    row["priority_score"] = round(result.priority_score, 5)
    row["contributing_area_km2"] = round(result.contributing_area_km2, 1)
    row["protected_population"] = round(result.protected_population, 0)
    row["protected_assets_m_eur"] = round(result.protected_assets_m_eur, 1)
    row["protected_settlement_count"] = result.protected_settlement_count
    row["protected_settlements"] = "; ".join(result.protected_settlements)
    row["estimated_cost_m_eur"] = round(result.estimated_cost_m_eur, 1)
    row["benefit_cost_ratio"] = round(result.benefit_cost_ratio, 5)
    row["settlement_efficiency"] = round(result.settlement_efficiency, 3)
    row["storage_cost_efficiency"] = round(result.storage_cost_efficiency, 3)
    row["oversize_penalty"] = round(result.oversize_penalty, 3)
    return row


def _print_ranking(rows: list[dict[str, object]], limit: int) -> None:
    print(
        "rank | target | node | storage_mcm | priority | risk_reduction | cost_m_eur | towns | protected_pop"
    )
    print("-" * 122)
    for idx, row in enumerate(rows[:limit], start=1):
        target = "yes" if row["is_validation_target"] else ""
        print(
            f"{idx:>4} | {target:^6} | {row['node_name']:<38} | "
            f"{row['storage_mcm']:>11} | {row['priority_score']:>8} | "
            f"{row['risk_reduction']:>14} | {row['estimated_cost_m_eur']:>10} | "
            f"{row['protected_settlement_count']:>5} | "
            f"{row['protected_population']:>13}"
        )


def run_nysa_validation(args: argparse.Namespace) -> int:
    network = load_river_network(args.network)
    scenario = load_rainfall_scenario(args.scenario)
    storage_options = _parse_storage_options(args.storage_options)

    baseline_states = run_network(network, scenario)
    baseline_total = total_risk(baseline_states)
    all_results = rank_retention_candidates(
        network,
        scenario,
        storage_options_mcm=storage_options,
    )
    best_results = best_result_per_node(all_results)
    rows = [_ranking_row(item) for item in best_results]

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    write_rankings_csv(output_dir / "ranking_best_by_node.csv", rows)
    write_rankings_csv(output_dir / "ranking_all_storage_options.csv", [_ranking_row(r) for r in all_results])
    save_json(
        output_dir / "baseline_states.json",
        {node_id: asdict(state) for node_id, state in baseline_states.items()},
    )
    save_json(
        output_dir / "run_metadata.json",
        {
            "network": str(args.network),
            "scenario": str(args.scenario),
            "scenario_name": scenario.name,
            "scenario_source_note": scenario.source_note,
            "scenario_satellite_sources": list(scenario.satellite_sources),
            "real_forcing_coverage": {
                "node_rainfall_120h_entries": len(scenario.node_rain_mm_120h),
                "node_rainfall_72h_entries": len(scenario.node_rain_mm_72h),
                "node_soil_saturation_entries": len(scenario.node_soil_saturation),
            },
            "storage_options_mcm": storage_options,
            "baseline_total_risk": baseline_total,
            "validation_target_node_ids": network.metadata.get("validation_target_node_ids", []),
            "ranking_algorithm": "real_data_site_selection_v3",
            "decision_scope": (
                "Screening service for where new retention should be investigated; "
                "not a construction design for how to build a reservoir."
            ),
            "retention_policy": network.metadata.get("retention_policy", {}),
            "network_calibration_runs": network.metadata.get("calibration_runs", []),
        },
    )

    print(f"Scenario: {scenario.name}")
    print(f"Baseline total risk score: {baseline_total:.2f}")
    _print_ranking(rows, args.limit)
    print(f"\nWrote outputs to: {output_dir}")
    return 0


def summarize_urzad_statystyczny(args: argparse.Namespace) -> int:
    priors = build_retention_cost_priors(args.raw_dir)
    output_path = Path(args.output_json)
    save_json(output_path, priors)
    model = priors["model_priors"]
    print(f"Wrote statistical priors to: {output_path}")
    print(
        "Nysa Klodzka basin: "
        f"{model['nysa_basin_2024_precipitation_mm']:.1f} mm precipitation, "
        f"{model['nysa_basin_2024_outflow_mcm']:.1f} mln m3 outflow"
    )
    print(
        "Dolnoslaskie + Opolskie small retention: "
        f"{model['regional_small_retention_capacity_mcm']:.1f} mln m3 across "
        f"{model['regional_small_retention_objects']:.0f} objects"
    )
    print(
        "Annual water/wastewater environmental financing: "
        f"{model['annual_water_financing_m_pln']:.1f} mln PLN"
    )
    return 0


def inspect_local_data(args: argparse.Namespace) -> int:
    data_dir = Path(args.data_dir)
    rpt_files = sorted(data_dir.glob("raw/Measurement points_data/*.rpt"))
    print(f"RPT measurement files: {len(rpt_files)}")
    if rpt_files:
        sample = read_rpt_measurements(rpt_files[0])
        print(
            f"Sample RPT: {rpt_files[0].name}, rows={len(sample)}, "
            f"from={sample['Timestamp'].min()}, to={sample['Timestamp'].max()}"
        )

    description_path = data_dir / "raw" / "Measurement points_data" / "Data description.xlsx"
    if description_path.exists():
        desc = read_measurement_description(description_path)
        print(f"Measurement description rows: {len(desc)}")
        print(desc.to_string(index=False))

    waterly_files = sorted((data_dir / "raw" / "waterly").glob("*.csv"))
    print(f"Waterly CSV files: {len(waterly_files)}")
    if waterly_files:
        waterly = read_waterly_csv(waterly_files[0])
        print(
            f"Sample Waterly: {waterly_files[0].name}, rows={len(waterly)}, "
            f"columns={list(waterly.columns)}"
        )
    return 0


def write_source_templates(args: argparse.Namespace) -> int:
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    efas_template = cds_request_template(
        area_north=51.2,
        area_west=15.8,
        area_south=49.9,
        area_east=17.8,
        start_date=args.start_date,
    )
    save_json(output_dir / "efas_request_template.json", efas_template)
    save_json(
        output_dir / "source_notes.json",
        {
            "hsaf": hsaf_source_notes(),
            "efas": {
                "dataset": "https://ewds.climate.copernicus.eu/datasets/efas-forecast",
                "use_in_model": "forecast discharge and runoff context",
            },
            "imgw": imgw_source_notes(),
            "open_meteo": open_meteo_source_notes(),
            "sentinel": sentinel_source_notes(),
        },
    )
    print(f"Wrote source templates to: {output_dir}")
    return 0


def build_satellite_scenario(args: argparse.Namespace) -> int:
    scenario = build_scenario_from_satellite_timeseries(
        precipitation_csv=args.precipitation_csv,
        soil_moisture_csv=args.soil_moisture_csv,
        event_end=args.event_end,
        output_json=args.output_json,
        name=args.name,
        duration_hours=args.duration_hours,
    )
    print(f"Wrote scenario to: {args.output_json}")
    print(
        f"Global fallback values: rain_120h={scenario.rain_mm_120h:.1f} mm, "
        f"rain_72h={scenario.rain_mm_72h:.1f} mm, soil={scenario.soil_saturation:.2f}"
    )
    print(f"Per-node rainfall entries: {len(scenario.node_rain_mm_120h)}")
    return 0


def download_imgw_reference(args: argparse.Namespace) -> int:
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    hydro_zip = download_public_file(
        IMGW_HYDRO_DAILY_URL.format(year=args.year),
        output_dir / f"codz_{args.year}.zip",
    )
    station_csv = download_public_file(
        IMGW_HYDRO_STATIONS_URL,
        output_dir / "lista_stacji_hydro.csv",
    )
    precip_zip = None
    if args.month:
        precip_zip = download_public_file(
            IMGW_DAILY_PRECIP_URL.format(year=args.year, month=args.month),
            output_dir / f"{args.year}_{args.month:02d}_o.zip",
        )
    print(f"Downloaded hydro archive: {hydro_zip}")
    print(f"Downloaded station list: {station_csv}")
    if precip_zip:
        print(f"Downloaded precipitation archive: {precip_zip}")
    return 0


def summarize_imgw_reference(args: argparse.Namespace) -> int:
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    hydro = read_daily_hydro_zip(args.hydro_zip)
    river_hydro = filter_by_river(hydro, args.river)
    start_date = pd_timestamp(args.start_date)
    end_date = pd_timestamp(args.end_date)
    if start_date is not None:
        river_hydro = river_hydro[river_hydro["date"] >= start_date]
    if end_date is not None:
        river_hydro = river_hydro[river_hydro["date"] <= end_date]

    hydro_summary = (
        river_hydro.groupby(["station_id", "station", "river"], dropna=False)
        .agg(
            rows=("date", "count"),
            start=("date", "min"),
            end=("date", "max"),
            max_water_level_cm=("water_level_cm", "max"),
            max_flow_m3s=("flow_m3s", "max"),
            mean_flow_m3s=("flow_m3s", "mean"),
        )
        .reset_index()
        .sort_values(["max_flow_m3s", "max_water_level_cm"], ascending=False)
    )
    hydro_out = output_dir / "imgw_hydro_summary.csv"
    river_hydro.to_csv(output_dir / "imgw_hydro_filtered.csv", index=False)
    hydro_summary.to_csv(hydro_out, index=False)

    if args.station_csv and Path(args.station_csv).exists():
        stations = filter_by_river(read_hydro_station_list(args.station_csv), args.river)
        stations.to_csv(output_dir / "imgw_hydro_stations_filtered.csv", index=False)

    if args.precip_zip and Path(args.precip_zip).exists():
        try:
            precip = read_daily_precip_zip(args.precip_zip)
            if start_date is not None:
                precip = precip[precip["date"] >= start_date]
            if end_date is not None:
                precip = precip[precip["date"] <= end_date]
            precip.sort_values("precip_mm", ascending=False).head(100).to_csv(
                output_dir / "imgw_precip_top100.csv", index=False
            )
        except Exception as exc:
            print(f"Could not parse precipitation ZIP: {exc}")

    print(f"Wrote IMGW summary to: {hydro_out}")
    print(hydro_summary.head(12).to_string(index=False))
    return 0


def pd_timestamp(value: str | None):
    if not value:
        return None
    import pandas as pd

    return pd.Timestamp(value)


def compare_model_imgw(args: argparse.Namespace) -> int:
    network = load_river_network(args.network)
    scenario = load_rainfall_scenario(args.scenario)
    baseline_states = run_network(network, scenario)

    hydro = read_daily_hydro_zip(args.hydro_zip)
    river_hydro = filter_by_river(hydro, args.river)
    start_date = pd_timestamp(args.start_date)
    end_date = pd_timestamp(args.end_date)
    if start_date is not None:
        river_hydro = river_hydro[river_hydro["date"] >= start_date]
    if end_date is not None:
        river_hydro = river_hydro[river_hydro["date"] <= end_date]

    station_map = pd.read_csv(args.station_map)
    rows: list[dict[str, object]] = []
    for _, item in station_map.iterrows():
        node_id = item["node_id"]
        station_name = str(item["station"]).casefold()
        node = network.nodes[node_id]
        state = baseline_states[node_id]
        station_rows = river_hydro[
            river_hydro["station"].astype(str).str.casefold() == station_name
        ]
        peak_flow = station_rows["flow_m3s"].max()
        peak_level = station_rows["water_level_cm"].max()
        observed_exceedance = (
            max(0.0, float(peak_flow) - node.safe_peak_m3s) / node.safe_peak_m3s
            if pd.notna(peak_flow)
            else None
        )
        rows.append(
            {
                "node_id": node_id,
                "node_name": node.name,
                "station": item["station"],
                "safe_peak_m3s": node.safe_peak_m3s,
                "observed_peak_flow_m3s": peak_flow,
                "observed_peak_water_level_cm": peak_level,
                "observed_exceedance_ratio": observed_exceedance,
                "model_risk_score": state.risk_score,
                "model_hazard_score": state.hazard_score,
                "model_outflow_peak_m3s": state.outflow_peak_m3s,
            }
        )

    output_path = Path(args.output_csv)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(output_path, index=False)
    print(f"Wrote model-vs-IMGW comparison to: {output_path}")
    print(pd.DataFrame(rows).to_string(index=False))
    return 0


def download_open_meteo_scenario(args: argparse.Namespace) -> int:
    output_dir = Path(args.output_dir)
    precip_path, soil_path = download_nodes_archive(
        coordinates_csv=args.coordinates_csv,
        start_date=args.start_date,
        end_date=args.end_date,
        output_dir=output_dir,
        model=args.model,
    )
    scenario = build_scenario_from_satellite_timeseries(
        precipitation_csv=precip_path,
        soil_moisture_csv=soil_path,
        event_end=args.event_end,
        output_json=args.output_json,
        name=args.name,
        duration_hours=args.duration_hours,
        source_note=(
            "Built from Open-Meteo archive time series used as an ERA-style "
            "hackathon fallback for precipitation and soil moisture."
        ),
        satellite_sources=("Open-Meteo ERA precipitation", "Open-Meteo soil moisture"),
    )
    print(f"Wrote Open-Meteo/ERA scenario to: {args.output_json}")
    print(f"Raw/normalized files: {output_dir}")
    print(
        f"Fallback values: rain_120h={scenario.rain_mm_120h:.1f} mm, "
        f"rain_72h={scenario.rain_mm_72h:.1f} mm, soil={scenario.soil_saturation:.2f}"
    )
    return 0


def build_copernicus_scenario(args: argparse.Namespace) -> int:
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    glofas_dir = output_dir / "glofas"
    era5_dir = output_dir / "era5land"

    glofas_raw, glofas_soil, glofas_summary = extract_glofas_at_nodes(
        grib_path=args.glofas_grib,
        coordinates_csv=args.coordinates_csv,
        output_dir=glofas_dir,
    )
    precip_csv, soil_csv, inventory_csv = build_normalized_era5land_csvs(
        raw_dir=args.era5_raw_dir,
        output_dir=era5_dir,
        start=args.start,
        end=args.end,
        fallback_soil_csv=glofas_soil,
    )
    scenario = build_scenario_from_satellite_timeseries(
        precipitation_csv=precip_csv,
        soil_moisture_csv=soil_csv,
        event_end=args.event_end,
        output_json=args.output_json,
        name=args.name,
        duration_hours=args.duration_hours,
        source_note=(
            "Built from manually downloaded Copernicus CDS ERA5-Land hourly "
            "precipitation ZIPs. Soil saturation uses ERA5-Land soil water where "
            "available and CEMS GloFAS root-zone soil wetness as fallback."
        ),
        satellite_sources=("Copernicus CDS ERA5-Land precipitation", "CEMS GloFAS soil wetness"),
    )
    print(f"Wrote Copernicus-backed scenario to: {args.output_json}")
    print(f"ERA5 normalized precipitation: {precip_csv}")
    print(f"ERA5/GloFAS soil moisture: {soil_csv}")
    print(f"GloFAS extracted time series: {glofas_raw}")
    print(f"GloFAS summary: {glofas_summary}")
    print(f"ERA5 inventory: {inventory_csv}")
    print(
        f"Fallback values: rain_120h={scenario.rain_mm_120h:.1f} mm, "
        f"rain_72h={scenario.rain_mm_72h:.1f} mm, soil={scenario.soil_saturation:.2f}"
    )
    return 0


def write_basin_schema_template(args: argparse.Namespace) -> int:
    nodes_path, reservoirs_path, metadata_path = write_basin_template(args.output_dir)
    print(f"Wrote node template: {nodes_path}")
    print(f"Wrote reservoir template: {reservoirs_path}")
    print(f"Wrote metadata template: {metadata_path}")
    return 0


def build_network_from_csv_command(args: argparse.Namespace) -> int:
    network = build_network_json_from_csv(
        nodes_csv=args.nodes_csv,
        reservoirs_csv=args.reservoirs_csv,
        metadata_json=args.metadata_json,
        output_json=args.output_json,
    )
    print(f"Wrote network JSON to: {args.output_json}")
    print(f"Nodes: {len(network.nodes)}")
    print(f"Reservoirs: {len(network.reservoirs)}")
    return 0


def build_flood_evidence(args: argparse.Namespace) -> int:
    evidence = build_flood_evidence_from_cems_summary(
        cems_summary_csv=args.cems_summary_csv,
        node_map_csv=args.node_map_csv,
        output_csv=args.output_csv,
    )
    print(f"Wrote flood evidence to: {args.output_csv}")
    print(evidence.to_string(index=False))
    return 0


def apply_land_cover(args: argparse.Namespace) -> int:
    network = load_river_network(args.network)
    updated = apply_land_cover_to_network(
        network=network,
        land_cover_csv=args.land_cover_csv,
        output_json=args.output_json,
    )
    print(f"Wrote land-cover-adjusted network to: {args.output_json}")
    changed = [
        node
        for node in updated.nodes.values()
        if node.impervious_fraction != 0.0
        or node.permeability_score != 0.5
        or node.curve_number_delta != 0.0
    ]
    print(f"Nodes with land-cover fields: {len(changed)} / {len(updated.nodes)}")
    return 0


def calibrate_network_command(args: argparse.Namespace) -> int:
    network = load_river_network(args.network)
    scenario = load_rainfall_scenario(args.scenario)
    calibrated, report = calibrate_network_to_json(
        network=network,
        scenario=scenario,
        output_json=args.output_json,
        report_csv=args.report_csv,
        observed_peaks_csv=args.observed_peaks_csv,
        glofas_summary_csv=args.glofas_summary_csv,
        flood_evidence_csv=args.flood_evidence_csv,
        safe_peak_fraction=args.safe_peak_fraction,
        min_peak_factor=args.min_peak_factor,
        max_peak_factor=args.max_peak_factor,
    )
    print(f"Wrote calibrated network to: {args.output_json}")
    if args.report_csv:
        print(f"Wrote calibration report to: {args.report_csv}")
    adjusted = [
        row
        for row in report
        if row["target_source"] or row["flood_evidence_multiplier"] != 1.0
    ]
    print(f"Adjusted nodes: {len(adjusted)} / {len(calibrated.nodes)}")
    if adjusted:
        print(pd.DataFrame(adjusted).to_string(index=False))
    return 0


def score_water_quality(args: argparse.Namespace) -> int:
    _scored, summary = score_water_quality_timeseries(
        input_csv=args.input_csv,
        output_csv=args.output_csv,
        summary_csv=args.summary_csv,
    )
    print(f"Wrote scored water-quality time series to: {args.output_csv}")
    if args.summary_csv:
        print(f"Wrote water-quality summary to: {args.summary_csv}")
    print(summary.to_string(index=False))
    return 0


def validate_events(args: argparse.Namespace) -> int:
    summary, peaks = validate_event_catalog(
        network_path=args.network,
        events_csv=args.events_csv,
        output_dir=args.output_dir,
        storage_options=args.storage_options,
        limit=args.limit,
    )
    print(f"Wrote event validation to: {args.output_dir}")
    print(pd.DataFrame(summary).to_string(index=False))
    if peaks:
        print("\nPeak validation:")
        print(pd.DataFrame(peaks).to_string(index=False))
    return 0


def analyze_uncertainty(args: argparse.Namespace) -> int:
    summary, _samples = analyze_ranking_uncertainty(
        network_path=args.network,
        scenario_path=args.scenario,
        output_dir=args.output_dir,
        storage_options=_parse_storage_options(args.storage_options),
        samples=args.samples,
        seed=args.seed,
        rainfall_uncertainty_fraction=args.rainfall_uncertainty_fraction,
        soil_uncertainty_delta=args.soil_uncertainty_delta,
        peak_uncertainty_fraction=args.peak_uncertainty_fraction,
        cost_uncertainty_fraction=args.cost_uncertainty_fraction,
    )
    print(f"Wrote uncertainty analysis to: {args.output_dir}")
    print(
        summary[
            [
                "node_id",
                "node_name",
                "top_candidate_share",
                "mean_rank",
                "priority_score_p10",
                "priority_score_p90",
                "risk_reduction_p10",
                "risk_reduction_p90",
            ]
        ]
        .head(args.limit)
        .to_string(index=False)
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Flood retention risk-ranking MVP for the CASSINI hackathon."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    validate = subparsers.add_parser(
        "run-nysa-validation",
        help="Run the real-data Boris replay and rank candidate retention locations.",
    )
    validate.add_argument("--network", type=Path, default=DEFAULT_NETWORK)
    validate.add_argument("--scenario", type=Path, default=DEFAULT_SCENARIO)
    validate.add_argument("--storage-options", default="10,25,50,100")
    validate.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    validate.add_argument("--limit", type=int, default=10)
    validate.set_defaults(func=run_nysa_validation)

    inspect = subparsers.add_parser("inspect-local-data", help="Summarize provided local files.")
    inspect.add_argument("--data-dir", type=Path, default=ROOT / "data")
    inspect.set_defaults(func=inspect_local_data)

    stat = subparsers.add_parser(
        "summarize-urzad-statystyczny",
        help="Extract compact retention/cost priors from Urzad Statystyczny spreadsheets.",
    )
    stat.add_argument("--raw-dir", type=Path, default=DEFAULT_STATYSTYCZNY_DIR)
    stat.add_argument(
        "--output-json",
        type=Path,
        default=ROOT / "outputs" / "statistical_priors" / "retention_cost_priors.json",
    )
    stat.set_defaults(func=summarize_urzad_statystyczny)

    templates = subparsers.add_parser(
        "write-source-templates",
        help="Write request/source templates for H SAF, EFAS, and Sentinel workflows.",
    )
    templates.add_argument("--start-date", default="2024-09-13")
    templates.add_argument("--output-dir", type=Path, default=ROOT / "outputs" / "source_templates")
    templates.set_defaults(func=write_source_templates)

    satellite = subparsers.add_parser(
        "build-satellite-scenario",
        help="Build a model scenario from normalized H SAF precipitation/soil CSV exports.",
    )
    satellite.add_argument("--precipitation-csv", type=Path, required=True)
    satellite.add_argument("--soil-moisture-csv", type=Path)
    satellite.add_argument("--event-end", required=True, help="ISO timestamp, for example 2024-09-16T00:00:00Z")
    satellite.add_argument("--duration-hours", type=int, default=120)
    satellite.add_argument("--name", default="H SAF satellite event scenario")
    satellite.add_argument(
        "--output-json",
        type=Path,
        default=ROOT / "data" / "fixtures" / "hsaf_event_scenario.json",
    )
    satellite.set_defaults(func=build_satellite_scenario)

    imgw_download = subparsers.add_parser(
        "download-imgw-reference",
        help="Download official public IMGW hydrology/meteo reference archives.",
    )
    imgw_download.add_argument("--year", type=int, default=2024)
    imgw_download.add_argument("--month", type=int, default=9)
    imgw_download.add_argument("--output-dir", type=Path, default=ROOT / "data" / "cache" / "imgw")
    imgw_download.set_defaults(func=download_imgw_reference)

    imgw_summary = subparsers.add_parser(
        "summarize-imgw-reference",
        help="Summarize local IMGW hydrology archive for the selected river and event window.",
    )
    imgw_summary.add_argument("--hydro-zip", type=Path, default=ROOT / "data" / "cache" / "imgw" / "codz_2024.zip")
    imgw_summary.add_argument("--station-csv", type=Path, default=ROOT / "data" / "cache" / "imgw" / "lista_stacji_hydro.csv")
    imgw_summary.add_argument("--precip-zip", type=Path, default=ROOT / "data" / "cache" / "imgw" / "2024_09_o.zip")
    imgw_summary.add_argument("--river", default="Nysa Klodzka")
    imgw_summary.add_argument("--start-date", default="2024-09-11")
    imgw_summary.add_argument("--end-date", default="2024-09-20")
    imgw_summary.add_argument("--output-dir", type=Path, default=ROOT / "outputs" / "imgw_reference")
    imgw_summary.set_defaults(func=summarize_imgw_reference)

    compare = subparsers.add_parser(
        "compare-model-imgw",
        help="Compare model risk signals with observed IMGW peak flow/water-level for validation stations.",
    )
    compare.add_argument("--network", type=Path, default=DEFAULT_NETWORK)
    compare.add_argument("--scenario", type=Path, default=DEFAULT_SCENARIO)
    compare.add_argument("--hydro-zip", type=Path, default=ROOT / "data" / "cache" / "imgw" / "codz_2024.zip")
    compare.add_argument("--station-map", type=Path, default=DEFAULT_STATION_MAP)
    compare.add_argument("--river", default="Nysa Klodzka")
    compare.add_argument("--start-date", default="2024-09-11")
    compare.add_argument("--end-date", default="2024-09-20")
    compare.add_argument("--output-csv", type=Path, default=DEFAULT_OUTPUT / "model_vs_imgw.csv")
    compare.set_defaults(func=compare_model_imgw)

    open_meteo = subparsers.add_parser(
        "download-openmeteo-scenario",
        help="Download no-auth Open-Meteo ERA-style precipitation/soil data and build a scenario.",
    )
    open_meteo.add_argument("--coordinates-csv", type=Path, default=DEFAULT_NODE_COORDS)
    open_meteo.add_argument("--start-date", default="2024-09-11")
    open_meteo.add_argument("--end-date", default="2024-09-16")
    open_meteo.add_argument("--event-end", default="2024-09-16T23:00:00Z")
    open_meteo.add_argument("--duration-hours", type=int, default=120)
    open_meteo.add_argument("--model", default="era5")
    open_meteo.add_argument("--name", default="Open-Meteo ERA5 Storm Boris scenario")
    open_meteo.add_argument("--output-dir", type=Path, default=ROOT / "data" / "cache" / "open_meteo" / "nysa_boris_2024")
    open_meteo.add_argument("--output-json", type=Path, default=ROOT / "data" / "fixtures" / "open_meteo_boris_scenario.json")
    open_meteo.set_defaults(func=download_open_meteo_scenario)

    copernicus = subparsers.add_parser(
        "build-copernicus-scenario",
        help="Process manual CDS ERA5-Land CSV ZIPs and GloFAS GRIB, then build the model scenario.",
    )
    copernicus.add_argument("--era5-raw-dir", type=Path, default=ROOT / "data" / "raw" / "era5")
    copernicus.add_argument("--glofas-grib", type=Path, default=ROOT / "data" / "raw" / "cems_floods" / "data.grib")
    copernicus.add_argument("--coordinates-csv", type=Path, default=DEFAULT_NODE_COORDS)
    copernicus.add_argument("--start", default="2024-09-11T00:00:00Z")
    copernicus.add_argument("--end", default="2024-09-16T23:00:00Z")
    copernicus.add_argument("--event-end", default="2024-09-16T23:00:00Z")
    copernicus.add_argument("--duration-hours", type=int, default=120)
    copernicus.add_argument("--name", default="Copernicus ERA5-Land + GloFAS Storm Boris scenario")
    copernicus.add_argument("--output-dir", type=Path, default=ROOT / "data" / "cache" / "copernicus_boris")
    copernicus.add_argument("--output-json", type=Path, default=ROOT / "data" / "fixtures" / "copernicus_boris_scenario.json")
    copernicus.set_defaults(func=build_copernicus_scenario)

    basin_template = subparsers.add_parser(
        "write-basin-template",
        help="Write CSV/JSON templates for importing a new river basin.",
    )
    basin_template.add_argument(
        "--output-dir",
        type=Path,
        default=ROOT / "outputs" / "basin_schema_template",
    )
    basin_template.set_defaults(func=write_basin_schema_template)

    network_import = subparsers.add_parser(
        "build-network-from-csv",
        help="Build a RiverNetwork JSON from reusable basin CSV files.",
    )
    network_import.add_argument("--nodes-csv", type=Path, required=True)
    network_import.add_argument("--reservoirs-csv", type=Path)
    network_import.add_argument("--metadata-json", type=Path)
    network_import.add_argument(
        "--output-json",
        type=Path,
        default=ROOT / "data" / "fixtures" / "imported_basin_network.json",
    )
    network_import.set_defaults(func=build_network_from_csv_command)

    evidence = subparsers.add_parser(
        "build-flood-evidence",
        help="Aggregate Copernicus EMS flood summary data to model nodes.",
    )
    evidence.add_argument(
        "--cems-summary-csv",
        type=Path,
        default=ROOT / "outputs" / "cems" / "EMSR756_products_summary.csv",
    )
    evidence.add_argument("--node-map-csv", type=Path, default=DEFAULT_CEMS_NODE_MAP)
    evidence.add_argument(
        "--output-csv",
        type=Path,
        default=ROOT / "outputs" / "cems" / "nysa_node_flood_evidence.csv",
    )
    evidence.set_defaults(func=build_flood_evidence)

    land_cover = subparsers.add_parser(
        "apply-land-cover",
        help="Attach Case 3 land-cover/permeability summaries to a network JSON.",
    )
    land_cover.add_argument("--network", type=Path, default=BASE_NETWORK)
    land_cover.add_argument("--land-cover-csv", type=Path, required=True)
    land_cover.add_argument(
        "--output-json",
        type=Path,
        default=ROOT / "data" / "fixtures" / "network_land_cover_adjusted.json",
    )
    land_cover.set_defaults(func=apply_land_cover)

    calibration = subparsers.add_parser(
        "calibrate-network",
        help="Create a calibrated network from gauge peaks, GloFAS peaks, and flood evidence.",
    )
    calibration.add_argument("--network", type=Path, default=BASE_NETWORK)
    calibration.add_argument(
        "--scenario",
        type=Path,
        default=ROOT / "data" / "fixtures" / "copernicus_boris_scenario.json",
    )
    calibration.add_argument("--observed-peaks-csv", type=Path)
    calibration.add_argument("--glofas-summary-csv", type=Path)
    calibration.add_argument("--flood-evidence-csv", type=Path)
    calibration.add_argument("--safe-peak-fraction", type=float, default=0.72)
    calibration.add_argument("--min-peak-factor", type=float, default=0.10)
    calibration.add_argument("--max-peak-factor", type=float, default=8.0)
    calibration.add_argument(
        "--output-json",
        type=Path,
        default=ROOT / "data" / "fixtures" / "nysa_klodzka_network_calibrated.json",
    )
    calibration.add_argument(
        "--report-csv",
        type=Path,
        default=ROOT / "outputs" / "calibration" / "network_calibration_report.csv",
    )
    calibration.set_defaults(func=calibrate_network_command)

    water_quality = subparsers.add_parser(
        "score-water-quality",
        help="Score normalized Sentinel/Copernicus water-quality indicators for Case 2.",
    )
    water_quality.add_argument("--input-csv", type=Path, required=True)
    water_quality.add_argument(
        "--output-csv",
        type=Path,
        default=ROOT / "outputs" / "water_quality" / "water_quality_scores.csv",
    )
    water_quality.add_argument(
        "--summary-csv",
        type=Path,
        default=ROOT / "outputs" / "water_quality" / "water_quality_summary.csv",
    )
    water_quality.set_defaults(func=score_water_quality)

    validate_catalog = subparsers.add_parser(
        "validate-events",
        help="Replay a CSV catalog of events and report ranking/peak validation metrics.",
    )
    validate_catalog.add_argument("--network", type=Path, default=DEFAULT_NETWORK)
    validate_catalog.add_argument(
        "--events-csv",
        type=Path,
        default=ROOT / "data" / "fixtures" / "nysa_event_catalog.csv",
    )
    validate_catalog.add_argument(
        "--storage-options",
        default="10,25,50,100",
    )
    validate_catalog.add_argument(
        "--output-dir",
        type=Path,
        default=ROOT / "outputs" / "event_validation",
    )
    validate_catalog.add_argument("--limit", type=int, default=10)
    validate_catalog.set_defaults(func=validate_events)

    uncertainty = subparsers.add_parser(
        "analyze-uncertainty",
        help="Replay ranking under coarse satellite/calibration/cost uncertainty.",
    )
    uncertainty.add_argument("--network", type=Path, default=DEFAULT_NETWORK)
    uncertainty.add_argument(
        "--scenario",
        type=Path,
        default=ROOT / "data" / "fixtures" / "copernicus_boris_scenario.json",
    )
    uncertainty.add_argument("--storage-options", default="10,25,50,100")
    uncertainty.add_argument("--samples", type=int, default=200)
    uncertainty.add_argument("--seed", type=int, default=42)
    uncertainty.add_argument("--rainfall-uncertainty-fraction", type=float, default=0.15)
    uncertainty.add_argument("--soil-uncertainty-delta", type=float, default=0.08)
    uncertainty.add_argument("--peak-uncertainty-fraction", type=float, default=0.20)
    uncertainty.add_argument("--cost-uncertainty-fraction", type=float, default=0.25)
    uncertainty.add_argument("--limit", type=int, default=10)
    uncertainty.add_argument(
        "--output-dir",
        type=Path,
        default=ROOT / "outputs" / "uncertainty_analysis",
    )
    uncertainty.set_defaults(func=analyze_uncertainty)

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
