# Agent Instructions

This file is the detailed operating brief for future Codex/AI sessions. The public project overview lives in `README.md`; read that first, then use this file for implementation, product, and hackathon context.

Also skim `DATA_GUIDE.md` when the task touches datasets, Copernicus/IMGW/Open-Meteo inputs, validation outputs, generated CSVs, or source provenance.

For hackathon/product decisions, check:

- https://taikai.network/en/cassinihackathons/hackathons/space-for-water/categories
- https://taikai.network/en/cassinihackathons/hackathons/space-for-water/faqs
- https://www.cassini.eu/hackathons/
- `cases/Case2.pdf`
- `cases/Case3.pdf`

Treat the current model as a screening MVP, not engineering-grade hydrology. Preserve the distinction between what is implemented now and what is a roadmap item.

## Project Snapshot

The repository contains a Python hackathon MVP for ranking where additional flood-retention capacity should be investigated first.

Core implementation:

- local data readers for the provided `.rpt`, `.xlsx`, Waterly `.csv`, and case-support files;
- H SAF, EFAS, Sentinel, IMGW, Open-Meteo, Copernicus ERA5-Land, CEMS/GloFAS, CEMS flood-evidence, and Urząd Statystyczny adapters;
- simplified SCS-CN runoff model;
- river-network risk model;
- settlement-aware candidate ranking engine for virtual retention storage;
- CSV basin import for moving the model to another river without rewriting Python fixtures;
- gauge/GloFAS/flood-evidence calibration and multi-event validation commands;
- Case 3 land-cover/permeability fields that adjust runoff curve numbers;
- Case 2 water-quality risk scoring for normalized Sentinel/Copernicus indicators;
- uncertainty/stability analysis for ranking confidence under satellite, calibration, and cost spread;
- bilingual jury dashboard in `outputs/jury_dashboard/risk_dashboard.html`.

Default demo path:

- scenario: `data/fixtures/copernicus_boris_scenario.json`
- network: `data/fixtures/nysa_klodzka_network_calibrated.json`
- output directory: `outputs/copernicus_validation_calibrated/`
- top candidate: Kamieniec Ząbkowicki planned reservoir corridor

## Current Product Story

Primary buyer: public or regional water-management authorities deciding which flood-retention corridors deserve feasibility studies, environmental analysis, land discussions, and investment preparation first.

Product claim: this is a retention investment prioritisation service, not a reservoir-design tool. It answers the pre-engineering budget question: where should the next feasibility and planning money go to get the strongest risk-reduction evidence per złoty/euro?

What the buyer is paying for:

- repeatable ranking of retention candidate zones per basin/event, using the same scoring logic each time;
- auditable evidence bundle from Copernicus ERA5-Land rainfall, CEMS/GloFAS wetness/discharge context, IMGW observed peaks, Copernicus EMS flood evidence, cost priors, and generated CSV/HTML outputs;
- buyer-facing comparison of alternatives, not only a flood map;
- uncertainty/stability information showing whether the top location remains top when forcing, calibration, and cost assumptions move;
- handoff package for hydrologists and planners: which corridor to inspect first, what evidence supports it, and what remains outside the MVP.

Why this can save money:

- filters a long list of possible retention sites before expensive field and design studies;
- reduces analyst time spent stitching Copernicus, IMGW, EMS, land-cover, and cost context into a decision memo;
- makes investment discussions easier to defend because ranking points link to explicit assumptions and source data;
- discourages "biggest reservoir wins" thinking by including protected settlements, downstream exposure, rough cost, and oversize penalties;
- can be rerun after future flood events instead of rebuilding a one-off analysis.

Concrete demo message for a public water-management buyer:

- "For the Nysa Kłodzka Storm Boris replay, Kamieniec Ząbkowicki is the first corridor to investigate."
- "The recommendation is backed by about 47.6% modelled risk reduction in the affected downstream corridor, 12 protected settlements, 153,500 protected population in the screening model, a 2.64 effect/cost proxy, and 96.5% top-candidate stability under coarse MVP uncertainty."
- "This is not a promise that a reservoir is permitted or engineered; it is a defensible way to decide where the next planning złoty should go."

## CASSINI Alignment

Keep the story aligned with the CASSINI Space for Water challenges:

- efficient access to water;
- tracking and preventing pollution;
- disaster risk monitoring.

The MVP is currently strongest on disaster-risk monitoring and flood-retention prioritisation. Water-quality alerting from Case 2 and land-cover/suitability mapping from Case 3 are credible roadmap modules because code paths now exist, but they are not the core demo.

Case context:

- `cases/Case2.pdf`: satellite-based early warning for Wrocław water intakes, covering turbidity/algal or cyanobacterial threats plus flood, drought, water-level, and floodplain risks for the Oława, Nysa Kłodzka, and Czechnica Settling Basin system.
- `cases/Case3.pdf`: satellite-based land-cover/permeability classification and suitability mapping for green-blue infrastructure such as ponds, swales, rain gardens, channels, and retention ditches.

## Hackathon And Sales Guardrails

- Do not present this as engineering-grade hydrology or a full digital twin. Say "screening MVP for investment prioritisation" and show the implemented validation path.
- Do not lead with the raw Sentinel-1 quicklook. It is visually weak and not terrain-corrected; the dashboard should lead with Copernicus ERA5-Land, CEMS/GloFAS, IMGW, and official Copernicus EMSR756 evidence.
- Do not make the customer too broad. The strongest buyer persona is a public water-management authority responsible for river-basin investment prioritisation; MPWiK/cities are stakeholders or future Case 2/Case 3 expansion users.
- Do not let the jury think it is only a map. The product is the ranked decision, comparison of alternatives, uncertainty, and audit trail.
- Do not hide the gap between the CASSINI cases and the current model. Be clear that Case 2 and Case 3 are roadmap/extension paths.
- Do show where EU space data changes the decision: satellite/weather forcing, CEMS/GloFAS context, EMS flood evidence, and future Sentinel/land-cover layers.
- Do include a procurement-friendly pilot: one basin, one historical event replay, one ranked investment shortlist, one planner-ready evidence report, then an annual basin monitoring subscription.

## Algorithm Summary

The model builds a simplified river network for the Nysa Kłodzka, converts event rainfall and wetness into runoff with an SCS-CN-style model, routes runoff through existing and virtual retention, estimates risk by peak/volume exceedance and downstream exposure, and ranks candidate retention locations by risk reduction, protected settlements, population/assets, and coarse cost penalties.

## What Would Make It Work On Other Rivers

To become reusable beyond the current Nysa Kłodzka fixture, use this implemented path:

- build or convert a basin schema with `build-network-from-csv`: river reaches, upstream/downstream links, catchment areas, slopes, reservoirs, gauges, towns, assets, candidate constraints, and land-cover fields are loaded from CSV rather than edited in Python;
- calibrate each basin with `calibrate-network`: observed gauge peaks update `safe_peak_m3s` and node peak factors, GloFAS can fill ungauged nodes, and Copernicus EMS flood evidence adjusts vulnerability sensitivity;
- validate with `validate-events`: a CSV event catalog can replay multiple scenarios and report top-candidate stability plus peak-flow error metrics;
- attach Case 3 land-cover/permeability fields with `apply-land-cover` or `build-network-from-csv` (`impervious_fraction`, `permeability_score`, `curve_number_delta`) so runoff responds to urban sealing and infiltration suitability instead of only fixed `base_curve_number` values;
- use Copernicus EMS/Sentinel flood evidence via `build-flood-evidence` so observed flood extent affects calibration, not only the dashboard;
- score normalized Case 2 water-quality indicators with `score-water-quality` when Sentinel-2/Sentinel-3 derived turbidity, chlorophyll/algae, NDTI/NDCI, or thermal-anomaly values are available;
- expose ranking stability with `analyze-uncertainty`, which replays the ranking under coarse satellite-forcing, calibration, and cost perturbations and reports how often each candidate remains top-ranked;
- encode river-specific candidate constraints in node tags/fields: protected areas, urban constraints, land ownership, existing infrastructure, reservoir feasibility, cost bands, and minimum environmental flows;
- keep a no-auth fallback path for demos, but make official Copernicus/IMGW/local-gauge data the default validation path.

## Satellite Data Use Status

Satellite and EU-space data are used, but not yet to their full potential.

Currently used:

- Copernicus CDS ERA5-Land precipitation per model node;
- CEMS/GloFAS GRIB extraction for discharge context and root-zone soil-wetness fallback;
- Copernicus EMSR756 flood-mapping products as dashboard/evidence and validation context;
- Open-Meteo ERA-style data as a no-auth fallback;
- source templates for H SAF, EFAS, and Sentinel workflows.

Main gaps:

- raw Sentinel-1 SAR scenes are not yet processed into before/after flood extents;
- raw Sentinel-2/Sentinel-3 imagery is not yet processed directly, but normalized satellite-derived turbidity/algae/thermal indicators can now be scored for Case 2 early warning;
- full raster land-cover classification is not implemented yet, but imported land-cover/permeability summaries now affect curve numbers and runoff;
- GloFAS discharge can now be used for calibration on ungauged nodes, but it should be treated as coarse hydrological evidence, not ground truth;
- Copernicus EMS flood summary evidence now tunes node vulnerability, but polygon-level inundation depth and false-positive/false-negative metrics are future work;
- uncertainty from satellite resolution, cloud cover, revisit frequency, calibration overfit, and model spread is partly exposed through ranking stability analysis, but not as a full spatial or hydrological ensemble.

## Real Algorithm Workflow

Use the project venv when available. These commands assume either an activated `.venv` or another environment with the project installed. Prefix with `PYTHONPATH=src` when running directly from the repo.

Create CSV templates for a new river:

```bash
PYTHONPATH=src python -m flood_decision.cli write-basin-template
```

Build a network JSON from filled basin CSV files:

```bash
PYTHONPATH=src python -m flood_decision.cli build-network-from-csv \
  --nodes-csv outputs/basin_schema_template/nodes_template.csv \
  --reservoirs-csv outputs/basin_schema_template/reservoirs_template.csv \
  --metadata-json outputs/basin_schema_template/metadata_template.json \
  --output-json outputs/basin_schema_template/example_network.json
```

Build flood evidence from Copernicus EMSR756 summary and the node/AOI map:

```bash
PYTHONPATH=src python -m flood_decision.cli build-flood-evidence
```

Apply land-cover/permeability summaries to an existing network:

```bash
PYTHONPATH=src python -m flood_decision.cli apply-land-cover \
  --land-cover-csv data/fixtures/nysa_land_cover_sample.csv \
  --output-json data/fixtures/nysa_klodzka_network_landcover_sample.json
```

Score normalized Case 2 water-quality indicators:

```bash
PYTHONPATH=src python -m flood_decision.cli score-water-quality \
  --input-csv data/fixtures/sample_water_quality_indicators.csv
```

Calibrate the Nysa network against IMGW observed peaks, GloFAS peaks, and Copernicus EMS flood evidence:

```bash
PYTHONPATH=src python -m flood_decision.cli calibrate-network \
  --observed-peaks-csv outputs/copernicus_validation/model_vs_imgw.csv \
  --glofas-summary-csv data/cache/copernicus_boris/glofas/glofas_discharge_summary.csv \
  --flood-evidence-csv outputs/cems/nysa_node_flood_evidence.csv
```

Replay the event catalog with the calibrated network:

```bash
PYTHONPATH=src python -m flood_decision.cli validate-events \
  --network data/fixtures/nysa_klodzka_network_calibrated.json \
  --output-dir outputs/event_validation_calibrated
```

Run the calibrated ranking:

```bash
PYTHONPATH=src python -m flood_decision.cli run-nysa-validation \
  --network data/fixtures/nysa_klodzka_network_calibrated.json \
  --scenario data/fixtures/copernicus_boris_scenario.json \
  --output-dir outputs/copernicus_validation_calibrated
```

Analyze whether top retention candidates are stable under coarse MVP uncertainty:

```bash
PYTHONPATH=src python -m flood_decision.cli analyze-uncertainty \
  --network data/fixtures/nysa_klodzka_network_calibrated.json \
  --scenario data/fixtures/copernicus_boris_scenario.json \
  --output-dir outputs/uncertainty_analysis_calibrated
```

Important: calibrating and validating on the same event proves the pipeline is wired correctly, but it is not independent validation. For a real deployment, calibrate on historical events and validate on held-out events.

## Nysa Validation

The default `run-nysa-validation` command uses the real-data path prepared for the jury demo: `data/fixtures/copernicus_boris_scenario.json` plus the calibrated Nysa network. The old hand-authored Boris-like fixture is kept only as an explicit fallback.

Expected behavior: Kamieniec Ząbkowicki should rank first among candidate zones using Copernicus ERA5-Land precipitation, CEMS/GloFAS wetness/discharge context, IMGW calibration, and Copernicus EMS flood evidence. The score balances risk reduction, settlements downstream, estimated screening cost, and a penalty for oversized headwater reservoirs, so a very large upstream option is not automatically treated as optimal.

Default outputs:

```text
outputs/copernicus_validation_calibrated/
```

Run old demo fixture explicitly:

```bash
PYTHONPATH=src python -m flood_decision.cli run-nysa-validation \
  --network data/fixtures/nysa_klodzka_network.json \
  --scenario data/fixtures/boris_like_scenario.json \
  --output-dir outputs/nysa_validation
```

## Jury Dashboard

Build:

```bash
PYTHONPATH=src python tools/build_jury_dashboard.py
```

Open:

```text
outputs/jury_dashboard/risk_dashboard.html
```

The dashboard has a PL/EN switch for whichever language the team chooses for the pitch. It is framed around a public water-management authority as the buyer and the core product claim: the service calculates the most defensible place to investigate new retention first.

It combines calibrated model ranking, Copernicus ERA5-Land plus CEMS/GloFAS inputs, IMGW observed peaks, Copernicus EMSR756 flood evidence, uncertainty context, cost priors, CARTO/OpenStreetMap tiles, and an embedded OpenStreetMap river-centerline GeoJSON (`data/fixtures/nysa_osm_river_geometry.geojson`). The old Sentinel-1 quicklook strip is intentionally removed from the dashboard because it looked weaker than official EMS evidence.

## Copernicus-Backed Scenario

The manually downloaded datasets for points A and B in `DATA_GUIDE.md` are expected in:

```text
data/raw/era5/
data/raw/cems_floods/data.grib
```

Process them into normalized cache files and a model scenario:

```bash
PYTHONPATH=src python -m flood_decision.cli build-copernicus-scenario
```

Then rebuild the base model and IMGW comparison used for calibration:

```bash
PYTHONPATH=src python -m flood_decision.cli run-nysa-validation \
  --network data/fixtures/nysa_klodzka_network.json \
  --scenario data/fixtures/copernicus_boris_scenario.json \
  --output-dir outputs/copernicus_validation
```

```bash
PYTHONPATH=src python -m flood_decision.cli compare-model-imgw \
  --network data/fixtures/nysa_klodzka_network.json \
  --scenario data/fixtures/copernicus_boris_scenario.json \
  --output-csv outputs/copernicus_validation/model_vs_imgw.csv
```

After calibration, default `run-nysa-validation` and `compare-model-imgw` commands write jury-ready outputs to `outputs/copernicus_validation_calibrated/`.

## IMGW Observation Support

Download public IMGW archives:

```bash
PYTHONPATH=src python -m flood_decision.cli download-imgw-reference
```

Summarize Nysa Kłodzka observed hydro peaks during Storm Boris:

```bash
PYTHONPATH=src python -m flood_decision.cli summarize-imgw-reference
```

Compare model hazard signals with observed IMGW stations:

```bash
PYTHONPATH=src python -m flood_decision.cli compare-model-imgw
```

Comparison output:

```text
outputs/imgw_reference/model_vs_imgw.csv
```

This gives an auditable ground-observation check. During the 2024-09-11 to 2024-09-20 window, public IMGW daily hydrology shows high peak flows on the Nysa Kłodzka corridor, including BARDO, NYSA, and SKOROGOSZCZ.

## Optional Fallback And Source Workflows

Refresh no-auth Open-Meteo ERA-style fallback data:

```bash
PYTHONPATH=src python -m flood_decision.cli download-openmeteo-scenario
```

Inspect provided local data:

```bash
PYTHONPATH=src python -m flood_decision.cli inspect-local-data
```

Write source templates for H SAF, EFAS, and Sentinel workflows:

```bash
PYTHONPATH=src python -m flood_decision.cli write-source-templates
```

Build a scenario from normalized H SAF exports:

```bash
PYTHONPATH=src python -m flood_decision.cli build-satellite-scenario \
  --precipitation-csv data/cache/hsaf/hsaf_precip_nysa_2024_09.csv \
  --soil-moisture-csv data/cache/hsaf/hsaf_soil_nysa_2024_09.csv \
  --event-end 2024-09-16T00:00:00Z \
  --output-json data/fixtures/hsaf_boris_scenario.json
```

Then rerun the ranking with the H SAF-backed scenario:

```bash
PYTHONPATH=src python -m flood_decision.cli run-nysa-validation \
  --scenario data/fixtures/hsaf_boris_scenario.json
```

## Normalized External Data Shapes

H SAF precipitation CSV:

```csv
time,catchment_id,precip_mm
2024-09-13T00:00:00Z,bardo_kamieniec_reach,8.4
```

H SAF soil moisture CSV:

```csv
time,catchment_id,soil_saturation
2024-09-12T00:00:00Z,bardo_kamieniec_reach,0.88
```

EFAS discharge CSV:

```csv
time,node_id,discharge_m3s
2024-09-15T12:00:00Z,nysa_reach,620
```

Sentinel-1 / Copernicus EMS flood extent:

- GeoJSON `FeatureCollection`;
- preferably with `area_km2`, `area_ha`, or `area_m2` in feature properties.

## Presentation Charts To Add Next

Use charts only where they strengthen the sales story and are backed by existing outputs:

- rainfall forcing by catchment from `data/cache/copernicus_boris/era5land/era5land_inventory.csv`;
- event rainfall timeline from `data/cache/copernicus_boris/era5land/era5land_precipitation.csv`;
- IMGW validation check from `outputs/copernicus_validation_calibrated/model_vs_imgw.csv`;
- investment decision matrix from `outputs/copernicus_validation_calibrated/ranking_best_by_node.csv`;
- before/after risk reduction from `ranking_best_by_node.csv`;
- uncertainty/stability proof from `outputs/uncertainty_analysis_calibrated/uncertainty_summary.csv`;
- Copernicus EMS impact evidence from `outputs/cems/EMSR756_products_summary.csv`;
- GloFAS context strip from `data/cache/copernicus_boris/glofas/glofas_node_timeseries.csv`.

## Current Limitation

The model is still a screening tool, not engineering-grade hydrology. The current jury dashboard uses the calibrated Copernicus-backed path to justify where retention should be investigated first, but it does not design the reservoir.

The next useful step is independent validation on held-out flood events plus richer Sentinel/land-cover suitability constraints.
