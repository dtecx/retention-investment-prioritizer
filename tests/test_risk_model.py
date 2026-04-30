from __future__ import annotations

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd

from flood_decision.basin_schema import build_network_from_csv
from flood_decision.calibration import calibrate_network
from flood_decision.data_io import load_rainfall_scenario, load_river_network
from flood_decision.land_cover import apply_land_cover_to_network
from flood_decision.model.ranking import best_result_per_node, rank_retention_candidates
from flood_decision.model.runoff import (
    adjusted_curve_number,
    effective_base_curve_number,
    scs_runoff_mm,
)
from flood_decision.uncertainty import analyze_ranking_uncertainty
from flood_decision.water_quality import score_water_quality_timeseries


ROOT = Path(__file__).resolve().parents[1]


class RiskModelTest(unittest.TestCase):
    def test_scs_runoff_increases_with_wet_soil(self) -> None:
        dry_cn = adjusted_curve_number(74, 0.2)
        wet_cn = adjusted_curve_number(74, 0.9)
        self.assertGreater(wet_cn, dry_cn)
        self.assertGreater(scs_runoff_mm(120, wet_cn), scs_runoff_mm(120, dry_cn))

    def test_land_cover_changes_effective_curve_number(self) -> None:
        permeable = effective_base_curve_number(
            base_curve_number=74,
            impervious_fraction=0.02,
            permeability_score=0.85,
        )
        sealed = effective_base_curve_number(
            base_curve_number=74,
            impervious_fraction=0.55,
            permeability_score=0.20,
        )
        self.assertGreater(sealed, permeable)
        self.assertGreater(scs_runoff_mm(100, sealed), scs_runoff_mm(100, permeable))

    def test_nysa_validation_ranks_kamieniec_zabkowicki_first(self) -> None:
        network = load_river_network(ROOT / "data" / "fixtures" / "nysa_klodzka_network.json")
        scenario = load_rainfall_scenario(ROOT / "data" / "fixtures" / "boris_like_scenario.json")
        results = best_result_per_node(
            rank_retention_candidates(network, scenario, storage_options_mcm=[10, 25, 50, 100])
        )
        self.assertTrue(results)
        self.assertEqual(results[0].node_id, "bardo_kamieniec_reach")
        self.assertTrue(results[0].is_validation_target)
        self.assertGreater(results[0].risk_reduction, 0)

    def test_ranking_tracks_settlements_and_penalizes_large_headwater_storage(self) -> None:
        network = load_river_network(ROOT / "data" / "fixtures" / "nysa_klodzka_network.json")
        scenario = load_rainfall_scenario(ROOT / "data" / "fixtures" / "copernicus_boris_scenario.json")
        results = rank_retention_candidates(
            network,
            scenario,
            storage_options_mcm=[10, 100],
        )
        by_node_storage = {(item.node_id, item.storage_mcm): item for item in results}

        kamieniec = by_node_storage[("bardo_kamieniec_reach", 10)]
        upper_small = by_node_storage[("upper_nysa", 10)]
        upper_large = by_node_storage[("upper_nysa", 100)]

        self.assertGreater(kamieniec.protected_settlement_count, 0)
        self.assertIn("Kamieniec Ząbkowicki", kamieniec.protected_settlements)
        self.assertGreater(upper_large.oversize_penalty, upper_small.oversize_penalty)
        self.assertGreater(kamieniec.priority_score, upper_large.priority_score)

    def test_build_network_from_csv_imports_land_cover_fields(self) -> None:
        with TemporaryDirectory() as tmp:
            nodes_csv = Path(tmp) / "nodes.csv"
            pd.DataFrame(
                [
                    {
                        "id": "a",
                        "name": "A",
                        "upstream_ids": "",
                        "area_km2": 10,
                        "river_length_km": 5,
                        "slope_m_per_km": 1.5,
                        "base_curve_number": 70,
                        "safe_peak_m3s": 20,
                        "impervious_fraction": 0.33,
                        "permeability_score": 0.25,
                        "settlements": "Town A;Town B",
                    }
                ]
            ).to_csv(nodes_csv, index=False)
            network = build_network_from_csv(nodes_csv=nodes_csv)
            self.assertEqual(network.nodes["a"].settlements, ("Town A", "Town B"))
            self.assertAlmostEqual(network.nodes["a"].impervious_fraction, 0.33)

    def test_apply_land_cover_updates_existing_network(self) -> None:
        network = load_river_network(ROOT / "data" / "fixtures" / "nysa_klodzka_network.json")
        with TemporaryDirectory() as tmp:
            land_cover_csv = Path(tmp) / "land_cover.csv"
            pd.DataFrame(
                [
                    {
                        "node_id": "nysa_reach",
                        "impervious_fraction": 0.42,
                        "permeability_score": 0.22,
                    }
                ]
            ).to_csv(land_cover_csv, index=False)
            updated = apply_land_cover_to_network(
                network=network,
                land_cover_csv=land_cover_csv,
            )
            self.assertAlmostEqual(updated.nodes["nysa_reach"].impervious_fraction, 0.42)

    def test_water_quality_scoring_flags_high_turbidity(self) -> None:
        with TemporaryDirectory() as tmp:
            input_csv = Path(tmp) / "wq.csv"
            output_csv = Path(tmp) / "scores.csv"
            summary_csv = Path(tmp) / "summary.csv"
            pd.DataFrame(
                [
                    {"site_id": "intake_a", "turbidity_ntu": 95, "ndci": 0.01},
                    {"site_id": "intake_b", "turbidity_ntu": 5, "ndci": 0.01},
                ]
            ).to_csv(input_csv, index=False)
            scored, summary = score_water_quality_timeseries(
                input_csv=input_csv,
                output_csv=output_csv,
                summary_csv=summary_csv,
            )
            self.assertTrue(output_csv.exists())
            self.assertTrue(summary_csv.exists())
            self.assertGreater(
                scored.loc[0, "water_quality_risk_score"],
                scored.loc[1, "water_quality_risk_score"],
            )
            self.assertEqual(summary.iloc[0]["site_id"], "intake_a")

    def test_calibration_updates_safe_peak_and_peak_factor(self) -> None:
        network = load_river_network(ROOT / "data" / "fixtures" / "nysa_klodzka_network.json")
        scenario = load_rainfall_scenario(ROOT / "data" / "fixtures" / "copernicus_boris_scenario.json")
        with TemporaryDirectory() as tmp:
            observed_csv = Path(tmp) / "observed.csv"
            pd.DataFrame(
                [
                    {
                        "node_id": "bardo_kamieniec_reach",
                        "observed_peak_m3s": 846.0,
                    }
                ]
            ).to_csv(observed_csv, index=False)
            calibrated, report = calibrate_network(
                network=network,
                scenario=scenario,
                observed_peaks_csv=observed_csv,
            )
            node = calibrated.nodes["bardo_kamieniec_reach"]
            self.assertAlmostEqual(node.safe_peak_m3s, 846.0 * 0.72)
            self.assertLess(node.peak_calibration_factor, 1.0)
            self.assertTrue(any(row["node_id"] == node.id for row in report))

    def test_uncertainty_analysis_reports_stable_top_candidate(self) -> None:
        with TemporaryDirectory() as tmp:
            summary, samples = analyze_ranking_uncertainty(
                network_path=ROOT / "data" / "fixtures" / "nysa_klodzka_network.json",
                scenario_path=ROOT / "data" / "fixtures" / "copernicus_boris_scenario.json",
                output_dir=tmp,
                storage_options=[10, 25, 50],
                samples=30,
                seed=7,
            )
            self.assertTrue((Path(tmp) / "uncertainty_summary.csv").exists())
            self.assertTrue((Path(tmp) / "uncertainty_samples.csv").exists())
            self.assertFalse(samples.empty)
            top = summary.iloc[0]
            self.assertEqual(top["node_id"], "bardo_kamieniec_reach")
            self.assertGreaterEqual(top["top_candidate_share"], 0.90)


if __name__ == "__main__":
    unittest.main()
