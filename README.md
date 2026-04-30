# Retention Investment Prioritizer

Hackathon code for ranking where additional retention capacity should be investigated first.

## Quick run for reviewers

Fastest option, using the already generated dashboard:

```bash
python3 main.py
```

The launcher serves the already generated dashboard at:

```text
http://127.0.0.1:8000/
```

Recommended clean setup, using an isolated local virtual environment:

```bash
bash scripts/setup_venv.sh
source .venv/bin/activate
python main.py
```

Useful launcher options:

```bash
python3 main.py --no-browser        # do not open a browser automatically
python3 main.py --port 8080         # prefer another local port
python3 main.py --rebuild           # rerun the ranking and rebuild the dashboard
```

If you do not want to use the setup script, create the virtual environment manually:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e .
python main.py
```

The short presentation outline is in `PRESENTATION_PLAN.md`.

## Start here in future AI chats

This repository is the canonical project briefing. In a new Codex/AI chat, read this file before changing code or strategy. The repo also contains `AGENTS.md`, which points future Codex sessions back here automatically.

Before proposing or implementing project changes, check the current hackathon context and the two local cases:

- TAIKAI categories: https://taikai.network/en/cassinihackathons/hackathons/space-for-water/categories
- TAIKAI FAQs: https://taikai.network/en/cassinihackathons/hackathons/space-for-water/faqs
- Official CASSINI Space for Water overview: https://www.cassini.eu/hackathons/
- `cases/Case2.pdf`: satellite-based early warning for Wrocław water intakes, covering turbidity/algal or cyanobacterial threats plus flood, drought, water-level, and floodplain risks for the Oława, Nysa Kłodzka, and Czechnica Settling Basin system.
- `cases/Case3.pdf`: satellite-based land-cover/permeability classification and suitability mapping for green-blue infrastructure such as ponds, swales, rain gardens, channels, and retention ditches.

Keep the story aligned with the CASSINI Space for Water challenges: efficient access to water, tracking/preventing pollution, and disaster risk monitoring. This MVP is currently strongest on the disaster-risk and flood-retention side; water-quality and land-cover suitability are still extension tracks.

## Business framing for the jury

Primary buyer: **public or regional water-management authorities** that must decide which flood-retention corridors deserve feasibility studies, environmental analysis, land discussions, and investment preparation first.

Product claim: this is a **retention investment prioritisation service**, not a reservoir-design tool. It answers the budget question water authorities have before engineering begins: *where should we spend the next feasibility and planning money to get the strongest risk-reduction evidence per złoty/euro?*

What the buyer is paying for:

- a repeatable ranking of retention candidate zones per basin/event, with the same scoring logic each time;
- an auditable evidence bundle: Copernicus ERA5-Land rainfall, CEMS/GloFAS wetness/discharge context, IMGW observed peaks, Copernicus EMS flood evidence, cost priors, and CSV/HTML outputs;
- a buyer-facing comparison of alternatives, not only a pretty flood map;
- uncertainty/stability information showing whether the top location remains top when forcing, calibration, and cost assumptions move;
- a handoff package for hydrologists and planners: which corridor to inspect first, what evidence supports it, what remains outside the MVP.

Why this can save money in practice:

- water authorities can reduce wasted feasibility work by filtering a long list of possible retention sites before commissioning expensive field and design studies;
- teams spend less analyst time manually stitching Copernicus, IMGW, EMS, land-cover, and cost context into a decision memo;
- investment discussions become easier to defend because every ranking point links back to source data and explicit assumptions;
- the service discourages "biggest reservoir wins" thinking by including protected settlements, downstream exposure, rough cost, and oversize penalties;
- after future flood events, the same pipeline can be rerun quickly to update priorities instead of rebuilding a one-off analysis.

Concrete demo message for a public water-management buyer:

- "For the Nysa Kłodzka Storm Boris replay, Kamieniec Ząbkowicki is the first corridor to investigate."
- "The recommendation is backed by 47.6% modelled risk reduction in the affected downstream corridor, 12 protected settlements, 153,500 protected population in the screening model, a 2.64 effect/cost proxy, and 96.5% top-candidate stability under coarse MVP uncertainty."
- "This is not a promise that a reservoir is permitted or engineered; it is a defensible way to decide where the next planning złoty should go."

## Hackathon and sales pitfalls

- Do not present this as engineering-grade hydrology or a full digital twin. Say "screening MVP for investment prioritisation" and then show the implemented validation path.
- Do not lead with the raw Sentinel-1 quicklook. It is visually weak and not terrain-corrected; the dashboard should lead with Copernicus ERA5-Land, CEMS/GloFAS, IMGW, and official Copernicus EMSR756 evidence.
- Do not make the customer too broad. The strongest buyer persona is a public water-management authority responsible for river-basin investment prioritisation; MPWiK/cities are stakeholders or future Case 2/Case 3 expansion users.
- Do not let the jury think it is only a map. The product is the ranked decision, the comparison of alternatives, uncertainty, and the audit trail.
- Do not hide the gap between the CASSINI cases and the current model. The MVP is strongest for Challenge #3 disaster risk monitoring; Case 2 water-quality alerts and Case 3 land-cover/suitability are credible roadmap modules because code paths already exist, but they are not the core demo.
- Do show where EU space data changes the decision: satellite/weather forcing, CEMS/GloFAS context, EMS flood evidence, and future Sentinel/land-cover layers.
- Do include a procurement-friendly pilot: one basin, one historical event replay, one ranked investment shortlist, one planner-ready evidence report, then an annual basin monitoring subscription.

## Presentation charts to add next

Use charts only where they strengthen the sales story and are backed by existing outputs:

- **Rainfall forcing by catchment**: bar chart from `data/cache/copernicus_boris/era5land/era5land_inventory.csv` using `precip_total_mm`, showing why upstream/cascade nodes received different event forcing.
- **Event rainfall timeline**: compact hourly line/area chart from `data/cache/copernicus_boris/era5land/era5land_precipitation.csv`, preferably for Kamieniec, Topola-Kozielno, and the basin mean.
- **IMGW validation check**: observed vs modelled peak-flow bar chart from `outputs/copernicus_validation_calibrated/model_vs_imgw.csv`, with safe-peak threshold as a reference line.
- **Investment decision matrix**: bubble/scatter from `outputs/copernicus_validation_calibrated/ranking_best_by_node.csv`, with `estimated_cost_m_eur` on X, `risk_reduction` or `benefit_cost_ratio` on Y, and bubble size as `protected_population`.
- **Before/after risk reduction**: paired bars from `ranking_best_by_node.csv` using `baseline_risk` and `simulated_risk` for each candidate, making the value of the chosen site visible in one slide.
- **Uncertainty/stability proof**: horizontal bar from `outputs/uncertainty_analysis_calibrated/uncertainty_summary.csv` using `top_candidate_share`, plus p10-p90 priority-score range if there is space.
- **Copernicus EMS impact evidence**: ranked AOI bars from `outputs/cems/EMSR756_products_summary.csv`, using max flood extent and affected population for Nysa, Kamieniec, Stronie Śląskie, Głuchołazy, and nearby AOIs.
- **GloFAS context strip**: daily discharge/wetness small multiple from `data/cache/copernicus_boris/glofas/glofas_node_timeseries.csv`, shown as supporting hydrological context rather than ground truth.

## Current algorithm in one paragraph

The model builds a simplified river network for the Nysa Kłodzka, converts event rainfall and wetness into runoff with an SCS-CN-style model, routes the runoff through existing and virtual retention, estimates risk by peak/volume exceedance and downstream exposure, and ranks candidate retention locations by risk reduction, protected settlements, population/assets, and coarse cost penalties.

## What would make it work on other rivers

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

## Satellite data use status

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
- Copernicus EMS flood summary evidence now tunes node vulnerability, but polygon-level inundation depth and false-positive/false-negative metrics are still future work;
- uncertainty from satellite resolution, cloud cover, revisit frequency, calibration overfit, and model spread is now partly exposed through ranking stability analysis, but not yet as full spatial or hydrological ensemble uncertainty.

The current implementation is deliberately lightweight:

- local data readers for the provided `.rpt`, `.xlsx`, and Waterly `.csv` files
- H SAF / EFAS / Sentinel adapters that accept normalized exports or cached downloads
- Copernicus ERA5-Land and CEMS GloFAS processors for the manually downloaded files in `data/raw`
- a simplified SCS-CN runoff model
- a river-network risk model
- a settlement-aware candidate ranking engine that tests virtual retention storage
  options against risk reduction, downstream miejscowości, and cost/oversize
  penalties
- CSV basin import for running the model on another river without rewriting code
- gauge/GloFAS/flood-evidence calibration and multi-event validation commands
- Case 3 land-cover/permeability fields that adjust runoff curve numbers
- Case 2 water-quality risk scoring for normalized Sentinel/Copernicus indicators
- uncertainty/stability analysis for ranking confidence under satellite, calibration,
  and cost spread
- Urząd Statystyczny priors for Nysa Kłodzka basin water context, regional
  small-retention capacity, and environmental-water financing
- a Nysa Klodzka validation fixture where the planned fifth retention pool is not added as an existing reservoir

## Real algorithm workflow

Create CSV templates for a new river:

```bash
PYTHONPATH=src /Users/dtecx/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 -m flood_decision.cli write-basin-template
```

Build a network JSON from filled basin CSV files:

```bash
PYTHONPATH=src /Users/dtecx/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 -m flood_decision.cli build-network-from-csv \
  --nodes-csv outputs/basin_schema_template/nodes_template.csv \
  --reservoirs-csv outputs/basin_schema_template/reservoirs_template.csv \
  --metadata-json outputs/basin_schema_template/metadata_template.json \
  --output-json outputs/basin_schema_template/example_network.json
```

Build flood evidence from Copernicus EMSR756 summary and the node/AOI map:

```bash
PYTHONPATH=src /Users/dtecx/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 -m flood_decision.cli build-flood-evidence
```

Apply land-cover/permeability summaries to an existing network:

```bash
PYTHONPATH=src /Users/dtecx/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 -m flood_decision.cli apply-land-cover \
  --land-cover-csv data/fixtures/nysa_land_cover_sample.csv \
  --output-json data/fixtures/nysa_klodzka_network_landcover_sample.json
```

Score normalized Case 2 water-quality indicators:

```bash
PYTHONPATH=src /Users/dtecx/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 -m flood_decision.cli score-water-quality \
  --input-csv data/fixtures/sample_water_quality_indicators.csv
```

Calibrate the Nysa network against IMGW observed peaks, GloFAS peaks, and Copernicus EMS flood evidence:

```bash
PYTHONPATH=src /Users/dtecx/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 -m flood_decision.cli calibrate-network \
  --observed-peaks-csv outputs/copernicus_validation/model_vs_imgw.csv \
  --glofas-summary-csv data/cache/copernicus_boris/glofas/glofas_discharge_summary.csv \
  --flood-evidence-csv outputs/cems/nysa_node_flood_evidence.csv
```

Replay the event catalog with the calibrated network:

```bash
PYTHONPATH=src /Users/dtecx/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 -m flood_decision.cli validate-events \
  --network data/fixtures/nysa_klodzka_network_calibrated.json \
  --output-dir outputs/event_validation_calibrated
```

Run the calibrated ranking:

```bash
PYTHONPATH=src /Users/dtecx/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 -m flood_decision.cli run-nysa-validation \
  --network data/fixtures/nysa_klodzka_network_calibrated.json \
  --scenario data/fixtures/copernicus_boris_scenario.json \
  --output-dir outputs/copernicus_validation_calibrated
```

Analyze whether the top retention candidates are stable under coarse MVP uncertainty:

```bash
PYTHONPATH=src /Users/dtecx/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 -m flood_decision.cli analyze-uncertainty \
  --network data/fixtures/nysa_klodzka_network_calibrated.json \
  --scenario data/fixtures/copernicus_boris_scenario.json \
  --output-dir outputs/uncertainty_analysis_calibrated
```

Important: calibrating and validating on the same event proves the pipeline is wired correctly, but it is not independent validation. For a real deployment, calibrate on historical events and validate on held-out events.

## Run the Nysa validation

The default run now uses the real-data path prepared for the jury demo:
`data/fixtures/copernicus_boris_scenario.json` plus the calibrated Nysa network.
The old hand-authored Boris-like fixture is kept only as an explicit fallback.

```bash
PYTHONPATH=src /Users/dtecx/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 -m flood_decision.cli run-nysa-validation
```

Expected behavior: the Kamieniec Zabkowicki planned reservoir corridor should rank first among candidate zones using Copernicus ERA5-Land precipitation, CEMS GloFAS wetness/discharge context, IMGW calibration, and Copernicus EMS flood evidence. The score balances risk reduction, settlements downstream, estimated screening cost, and a penalty for oversized headwater reservoirs, so a very large upstream option is not automatically treated as optimal.

Outputs are written to:

```text
outputs/copernicus_validation_calibrated/
```

To run the old demo fixture explicitly:

```bash
PYTHONPATH=src /Users/dtecx/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 -m flood_decision.cli run-nysa-validation \
  --network data/fixtures/nysa_klodzka_network.json \
  --scenario data/fixtures/boris_like_scenario.json \
  --output-dir outputs/nysa_validation
```

## Build the jury dashboard

```bash
PYTHONPATH=src /Users/dtecx/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 tools/build_jury_dashboard.py
```

Open:

```text
outputs/jury_dashboard/risk_dashboard.html
```

The dashboard has a PL/EN switch for whichever language the team chooses for the pitch. It is framed around a public water-management authority as the buyer and the core product claim: the service calculates the most defensible place to investigate new retention first. It combines the calibrated model ranking, Copernicus ERA5-Land + CEMS GloFAS inputs, IMGW observed peaks, Copernicus EMSR756 flood evidence, uncertainty context, cost priors, CARTO/OpenStreetMap tiles, and an embedded OpenStreetMap river-centerline GeoJSON (`data/fixtures/nysa_osm_river_geometry.geojson`) so the river layer follows real mapped geometry when the HTML is opened from `file://`. The old Sentinel-1 quicklook strip is intentionally removed from the dashboard because it looked weaker than the official EMS evidence.

## Extract Urząd Statystyczny cost priors

```bash
PYTHONPATH=src /Users/dtecx/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 -m flood_decision.cli summarize-urzad-statystyczny
```

This writes:

```text
outputs/statistical_priors/retention_cost_priors.json
```

The model uses these spreadsheets as screening context, not as engineering cost
estimates: Nysa Kłodzka basin precipitation/outflow, Dolnośląskie + Opolskie
small-retention capacity, and 2024 water-related environmental financing.

## Build the Copernicus-backed scenario

The manually downloaded datasets for points A and B are expected in:

```text
data/raw/era5/
data/raw/cems_floods/data.grib
```

Process them into normalized cache files and a model scenario:

```bash
PYTHONPATH=src /Users/dtecx/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 -m flood_decision.cli build-copernicus-scenario
```

Then rebuild the base model and IMGW comparison used for calibration:

```bash
PYTHONPATH=src /Users/dtecx/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 -m flood_decision.cli run-nysa-validation \
  --network data/fixtures/nysa_klodzka_network.json \
  --scenario data/fixtures/copernicus_boris_scenario.json \
  --output-dir outputs/copernicus_validation
```

```bash
PYTHONPATH=src /Users/dtecx/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 -m flood_decision.cli compare-model-imgw \
  --network data/fixtures/nysa_klodzka_network.json \
  --scenario data/fixtures/copernicus_boris_scenario.json \
  --output-csv outputs/copernicus_validation/model_vs_imgw.csv
```

After calibration, the default `run-nysa-validation` and `compare-model-imgw`
commands write the jury-ready outputs to `outputs/copernicus_validation_calibrated/`.

## Add real observation support from IMGW

Download public IMGW archives:

```bash
PYTHONPATH=src /Users/dtecx/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 -m flood_decision.cli download-imgw-reference
```

Summarize Nysa Klodzka observed hydro peaks during Storm Boris:

```bash
PYTHONPATH=src /Users/dtecx/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 -m flood_decision.cli summarize-imgw-reference
```

Compare model hazard signals with observed IMGW stations:

```bash
PYTHONPATH=src /Users/dtecx/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 -m flood_decision.cli compare-model-imgw
```

The comparison output is written to:

```text
outputs/imgw_reference/model_vs_imgw.csv
```

This gives an auditable ground-observation check for the decision model. For example, during the 2024-09-11 to 2024-09-20 window the public IMGW daily hydrology archive shows high peak flows on the Nysa Klodzka corridor, including BARDO, NYSA, and SKOROGOSZCZ.

## Refresh no-auth ERA fallback data

```bash
PYTHONPATH=src /Users/dtecx/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 -m flood_decision.cli download-openmeteo-scenario
```

This refreshes `data/cache/open_meteo/nysa_boris_2024/` and
`data/fixtures/open_meteo_boris_scenario.json` for the current Nysa node
coordinates. It remains a no-auth ERA-style fallback; authoritative Copernicus
inputs are still processed through `build-copernicus-scenario`.

## Inspect provided local data

```bash
PYTHONPATH=src /Users/dtecx/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 -m flood_decision.cli inspect-local-data
```

## Write source templates

```bash
PYTHONPATH=src /Users/dtecx/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 -m flood_decision.cli write-source-templates
```

This writes auditable templates/notes for H SAF, EFAS, and Sentinel workflows into `outputs/source_templates/`.

## Build scenario from H SAF exports

H SAF historical access usually requires using the H SAF archive/order workflow. Once the team exports precipitation and soil moisture to normalized CSV files, build a scenario like this:

```bash
PYTHONPATH=src /Users/dtecx/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 -m flood_decision.cli build-satellite-scenario \
  --precipitation-csv data/cache/hsaf/hsaf_precip_nysa_2024_09.csv \
  --soil-moisture-csv data/cache/hsaf/hsaf_soil_nysa_2024_09.csv \
  --event-end 2024-09-16T00:00:00Z \
  --output-json data/fixtures/hsaf_boris_scenario.json
```

Then rerun the ranking with the H SAF-backed scenario:

```bash
PYTHONPATH=src /Users/dtecx/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 -m flood_decision.cli run-nysa-validation \
  --scenario data/fixtures/hsaf_boris_scenario.json
```

## Normalized external data shapes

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

- GeoJSON `FeatureCollection`
- preferably with `area_km2`, `area_ha`, or `area_m2` in feature properties

## Current limitation

The model is still a screening tool, not engineering-grade hydrology. The current jury dashboard uses the calibrated Copernicus-backed path to justify where retention should be investigated first, but it does not design the reservoir. The next useful step is independent validation on held-out flood events plus richer Sentinel/land-cover suitability constraints.
