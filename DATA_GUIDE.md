# Data Guide

This guide explains what has already been downloaded, what still needs manual access, and where every file should be placed so the current pipeline can use it.

## Already Downloaded

### 1. IMGW public observations

Folder:

```text
data/cache/imgw/
```

Files:

```text
codz_2024.zip
lista_stacji_hydro.csv
2024_09_o.zip
CODZ_publiczne_format.txt
```

Use:

- observed daily water level and discharge for Nysa Klodzka stations
- observed daily precipitation reference for September 2024
- station names/river mapping

Generated outputs:

```text
outputs/imgw_reference/imgw_hydro_summary.csv
outputs/imgw_reference/model_vs_imgw.csv
outputs/imgw_reference/imgw_precip_top100.csv
```

Key observed peaks for 2024-09-11 to 2024-09-20:

```text
BARDO: 846 m3/s
NYSA: 741 m3/s
SKOROGOSZCZ: 864 m3/s
```

### 2. Open-Meteo ERA-style forcing

Folder:

```text
data/cache/open_meteo/nysa_boris_2024/
```

Files:

```text
open_meteo_precipitation.csv
open_meteo_soil_moisture.csv
raw_json/*.json
```

Scenario built from it:

```text
data/fixtures/open_meteo_boris_scenario.json
```

Use:

- no-auth hourly precipitation
- no-auth hourly soil moisture proxy
- quick replacement for H SAF-like forcing during the hackathon

Run:

```bash
PYTHONPATH=src /Users/dtecx/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 -m flood_decision.cli download-openmeteo-scenario
```

Then:

```bash
PYTHONPATH=src /Users/dtecx/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 -m flood_decision.cli run-nysa-validation \
  --scenario data/fixtures/open_meteo_boris_scenario.json \
  --output-dir outputs/open_meteo_validation
```

### 3. Copernicus EMS Storm Boris flood mapping

Folder:

```text
data/cache/cems/
```

Files:

```text
EMSR756_activation.json
EMSR756_products/*.zip
```

Summary:

```text
outputs/cems/EMSR756_products_summary.csv
```

Downloaded AOIs:

```text
AOI03 Nysa
AOI13 Klodzko
AOI14 Bystrzyca Klodzca
AOI15 Paczkow
AOI16 Nysa city
AOI17 Kamieniec Zabkowicki
AOI19 Stronie Slaskie
AOI20 Glucholazy
```

Use:

- European satellite-derived flood extent / grading validation
- strong evidence layer for CASSINI requirements
- exposure stats: affected population, flooded area, buildings, roads

Important examples from the downloaded Copernicus EMS metadata:

```text
AOI03 Nysa max flood extent: 5465.1 ha
AOI17 Kamieniec Zabkowicki flooded area: 17.9 ha
AOI17 Kamieniec Zabkowicki affected population: 150
AOI20 Glucholazy affected population: 3000
```

### 4. Manual Copernicus ERA5-Land + CEMS GloFAS/CEMS Floods

Folders:

```text
data/raw/era5/
data/raw/cems_floods/
```

Use:

- official Copernicus CDS ERA5-Land hourly precipitation for each Nysa model node
- CEMS/GloFAS GRIB values extracted at the same node coordinates
- GloFAS root-zone soil wetness as fallback where ERA5 ZIPs do not include `swvl*` soil-water fields

Generated normalized files:

```text
data/cache/copernicus_boris/era5land/era5land_precipitation.csv
data/cache/copernicus_boris/era5land/era5land_soil_moisture.csv
data/cache/copernicus_boris/era5land/era5land_inventory.csv
data/cache/copernicus_boris/glofas/glofas_node_timeseries.csv
data/cache/copernicus_boris/glofas/glofas_soil_wetness.csv
data/cache/copernicus_boris/glofas/glofas_discharge_summary.csv
data/fixtures/copernicus_boris_scenario.json
outputs/copernicus_validation/
outputs/copernicus_validation_calibrated/
```

Run:

```bash
PYTHONPATH=src /Users/dtecx/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 -m flood_decision.cli build-copernicus-scenario
```

Then run the calibrated default ranking used by the jury dashboard:

```bash
PYTHONPATH=src /Users/dtecx/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 -m flood_decision.cli run-nysa-validation
```

Current processed highlights:

```text
Mean 120h ERA5-Land rainfall across model nodes: 203.0 mm
Highest node rainfall in ERA5-Land ZIPs: Topola-Kozielno, 252.3 mm
Highest extracted GloFAS dis24 value: Lewin-Brzeg, 247.7 m3/s
Top ranked retention candidate: Kamieniec Zabkowicki
Default validation output: outputs/copernicus_validation_calibrated/
```

### 5. OpenStreetMap river display geometry

File:

```text
data/fixtures/nysa_osm_river_geometry.geojson
```

Use:

- display-only river centerline geometry for the jury dashboard map;
- replaces the old schematic line between model nodes with OSM ways for Nysa Kłodzka and Biała Lądecka;
- kept separate from the screening hydrology graph, which still uses model nodes and reaches.

Source/provenance:

```text
OpenStreetMap via Overpass API, ODbL
Query: ways named Nysa Kłodzka or Biała Lądecka with waterway=river/stream in bbox 50.05,16.45,50.90,17.85
OSM base timestamp: 2026-04-26T08:01:41Z
```

## Manual Download Reference And Optional Sources

These sources are free, but they require an account, API key, or manual export. Items A and B are now present in `data/raw` and processed by `build-copernicus-scenario`; the notes are kept here as provenance and repeatability guidance.

### A. Official Copernicus ERA5-Land from CDS

Why:

- official Copernicus/C3S source
- better to cite than Open-Meteo for final submission
- precipitation and soil moisture for exact event window

Download:

1. Create/login to Copernicus CDS:

```text
https://cds.climate.copernicus.eu/
```

2. Open dataset:

```text
https://cds.climate.copernicus.eu/datasets/reanalysis-era5-land-timeseries
```

3. Select:

```text
Dataset: ERA5-Land hourly time-series
Variables:
  - total_precipitation
  - volumetric_soil_water_layer_1
  - volumetric_soil_water_layer_2
  - volumetric_soil_water_layer_3
  - volumetric_soil_water_layer_4
Dates:
  2024-09-11 to 2024-09-16
Coordinates:
  use data/fixtures/nysa_node_coordinates.csv
Format:
  CSV if available, otherwise NetCDF
```

4. Convert or save into this normalized shape:

```text
data/cache/copernicus/era5land_precipitation.csv
data/cache/copernicus/era5land_soil_moisture.csv
```

Required precipitation CSV:

```csv
time,catchment_id,precip_mm
2024-09-14T00:00:00Z,bardo_kamieniec_reach,5.2
```

Required soil CSV:

```csv
time,catchment_id,soil_saturation
2024-09-14T00:00:00Z,bardo_kamieniec_reach,0.74
```

Then build the scenario:

```bash
PYTHONPATH=src /Users/dtecx/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 -m flood_decision.cli build-satellite-scenario \
  --precipitation-csv data/cache/copernicus/era5land_precipitation.csv \
  --soil-moisture-csv data/cache/copernicus/era5land_soil_moisture.csv \
  --event-end 2024-09-16T23:00:00Z \
  --output-json data/fixtures/copernicus_era5land_boris_scenario.json
```

Repository helper:

```bash
.venv-data/bin/python scripts/download_era5_land_soil.py
```

Notes:

- the helper reads project `.cdsapirc` by default; use `--cdsapirc ~/.cdsapirc` if the file is in your home directory instead;
- install the dependency first if needed: `.venv-data/bin/python -m pip install cdsapi`;
- the downloaded ZIPs are expected under `data/raw/era5/<node_id>/` and can then be processed by `build-copernicus-scenario`.

### B. GloFAS Historical / CEMS Floods

Why:

- official CEMS hydrological model output
- gives river discharge, runoff, root-zone soil wetness
- good bridge between rainfall forcing and downstream discharge risk

Download:

1. Open:

```text
https://ewds.climate.copernicus.eu/datasets/cems-glofas-historical
```

2. Select:

```text
Variables:
  - river_discharge_in_the_last_24_hours
  - runoff_water_equivalent
  - soil_wetness_index_root_zone
Dates:
  2024-09-11 to 2024-09-20
Area:
  North 51.2
  West 15.8
  South 49.9
  East 17.8
Format:
  NetCDF or GRIB
```

3. Put files here:

```text
data/cache/glofas/
```

Suggested names:

```text
data/cache/glofas/glofas_discharge_nysa_2024_09.nc
data/cache/glofas/glofas_runoff_soilwetness_nysa_2024_09.nc
```

If you export CSV, normalize to:

```csv
time,node_id,discharge_m3s
2024-09-15T00:00:00Z,nysa_reach,720
```

### C. C3S satellite soil moisture

Why:

- closer replacement for H SAF soil moisture
- satellite-derived, based on ESA CCI Soil Moisture

Download:

1. Open:

```text
https://cds.climate.copernicus.eu/datasets/satellite-soil-moisture
```

2. Select:

```text
Dates:
  2024-09-09 to 2024-09-16
Area:
  Nysa Klodzka catchment bounding box
Variable:
  soil moisture
Format:
  NetCDF
```

3. Put here:

```text
data/cache/copernicus_satellite_soil_moisture/
```

4. Convert to:

```text
data/cache/copernicus/satellite_soil_moisture_nysa.csv
```

Schema:

```csv
time,catchment_id,soil_saturation
2024-09-14T00:00:00Z,bardo_kamieniec_reach,0.82
```

### D. H SAF historical data

Use only if there is enough time, because historical archive orders can take up to three working days.

Download/order:

```text
https://hsaf.meteoam.it/User/UserSupport
```

Recommended products:

```text
Precipitation:
  H05B / P-AC-SEVIRI or equivalent accumulated precipitation

Soil moisture:
  H141/H142 or available H SAF root-zone/surface soil moisture products
```

Put normalized exports here:

```text
data/cache/hsaf/hsaf_precip_nysa_2024_09.csv
data/cache/hsaf/hsaf_soil_nysa_2024_09.csv
```

Then:

```bash
PYTHONPATH=src /Users/dtecx/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 -m flood_decision.cli build-satellite-scenario \
  --precipitation-csv data/cache/hsaf/hsaf_precip_nysa_2024_09.csv \
  --soil-moisture-csv data/cache/hsaf/hsaf_soil_nysa_2024_09.csv \
  --event-end 2024-09-16T23:00:00Z \
  --output-json data/fixtures/hsaf_boris_scenario.json
```

### E. Raw Sentinel-1 scenes from Copernicus Data Space

This is optional because Copernicus EMS products are already downloaded and easier to use.

Why:

- direct Sentinel-1 evidence
- useful if someone wants to show before/after radar imagery

Download:

1. Open:

```text
https://dataspace.copernicus.eu/
```

2. Search:

```text
Mission: Sentinel-1
Mode: IW
Product type: GRD
Dates:
  before: around 2024-09-03
  after: around 2024-09-15 to 2024-09-18
Area:
  Polish-Czech border / Nysa Klodzka / Kamieniec Zabkowicki
```

3. Put downloaded SAFE ZIPs here:

```text
data/cache/sentinel1/
```

Suggested names:

```text
data/cache/sentinel1/S1_before_2024_09_03.zip
data/cache/sentinel1/S1_after_2024_09_15.zip
```

For the hackathon UI, prefer the already downloaded EMSR756 vector products unless there is time to process SAR.

Repository helper:

```bash
.venv-data/bin/python scripts/download_sentinel1_asf.py
```

This lists matching Sentinel-1 GRD products without downloading. After checking the scenes, download with:

```bash
EARTHDATA_USERNAME=your_user EARTHDATA_PASSWORD=your_password \
  .venv-data/bin/python scripts/download_sentinel1_asf.py --download
```

ASF uses NASA Earthdata credentials, not the Copernicus CDS `.cdsapirc` token. A `401 Unauthorized` means the Earthdata username/password or application authorization needs to be fixed in Earthdata/ASF.

## Recommended Data Stack For The Hackathon

Use this stack now:

```text
Forcing:
  data/fixtures/copernicus_boris_scenario.json
  data/cache/copernicus_boris/era5land/era5land_precipitation.csv
  data/cache/copernicus_boris/era5land/era5land_soil_moisture.csv
  data/cache/copernicus_boris/glofas/glofas_node_timeseries.csv

Ground truth:
  outputs/copernicus_validation/model_vs_imgw.csv
  outputs/imgw_reference/imgw_hydro_summary.csv

European satellite validation:
  data/cache/cems/EMSR756_activation.json
  data/cache/cems/EMSR756_products/*.zip
  outputs/cems/EMSR756_products_summary.csv

Decision output:
  outputs/copernicus_validation/ranking_best_by_node.csv
  outputs/jury_dashboard/risk_dashboard.html
```

Open-Meteo remains useful as a no-auth fallback, but the jury dashboard now uses the official Copernicus-backed scenario from the manually downloaded files.

## Calibration And Reuse Outputs

The code now has a reusable path for moving from the Nysa proof-of-concept to other rivers.

### Basin schema import

Templates:

```text
outputs/basin_schema_template/nodes_template.csv
outputs/basin_schema_template/reservoirs_template.csv
outputs/basin_schema_template/metadata_template.json
```

Command:

```bash
PYTHONPATH=src /Users/dtecx/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 -m flood_decision.cli write-basin-template
```

Important node fields for Case 3:

```text
impervious_fraction
permeability_score
curve_number_delta
```

These fields adjust the effective SCS curve number before runoff is computed.

Sample land-cover attachment:

```text
data/fixtures/nysa_land_cover_sample.csv
data/fixtures/nysa_klodzka_network_landcover_sample.json
```

Command:

```bash
PYTHONPATH=src /Users/dtecx/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 -m flood_decision.cli apply-land-cover \
  --land-cover-csv data/fixtures/nysa_land_cover_sample.csv \
  --output-json data/fixtures/nysa_klodzka_network_landcover_sample.json
```

### Copernicus EMS flood evidence

Mapping:

```text
data/fixtures/nysa_cems_node_map.csv
```

Generated evidence:

```text
outputs/cems/nysa_node_flood_evidence.csv
```

Command:

```bash
PYTHONPATH=src /Users/dtecx/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 -m flood_decision.cli build-flood-evidence
```

Use:

- aggregate EMSR756 flooded area, maximum extent, flood trace, and affected population to model nodes
- feed `calibrate-network --flood-evidence-csv ...` so flood evidence adjusts node vulnerability

### Calibrated Nysa network

Generated files:

```text
data/fixtures/nysa_klodzka_network_calibrated.json
outputs/calibration/network_calibration_report.csv
outputs/copernicus_validation_calibrated/
outputs/event_validation_calibrated/
```

Command:

```bash
PYTHONPATH=src /Users/dtecx/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 -m flood_decision.cli calibrate-network \
  --observed-peaks-csv outputs/copernicus_validation/model_vs_imgw.csv \
  --glofas-summary-csv data/cache/copernicus_boris/glofas/glofas_discharge_summary.csv \
  --flood-evidence-csv outputs/cems/nysa_node_flood_evidence.csv
```

What it does:

- observed gauges update peak calibration factors and `safe_peak_m3s`
- GloFAS fills ungauged nodes when available
- Copernicus EMS flood evidence adjusts vulnerability sensitivity
- the default `run-nysa-validation` and `compare-model-imgw` commands now use this calibrated network and write to `outputs/copernicus_validation_calibrated/`

Do not treat same-event calibration as proof of generalization. For real validation, add more rows to:

```text
data/fixtures/nysa_event_catalog.csv
```

Then run:

```bash
PYTHONPATH=src /Users/dtecx/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 -m flood_decision.cli validate-events \
  --network data/fixtures/nysa_klodzka_network_calibrated.json \
  --output-dir outputs/event_validation_calibrated
```

### Case 2 water-quality indicators

Raw Sentinel-2/Sentinel-3 processing is still outside this repository, but the model can now score normalized satellite-derived indicators.

Sample input/output:

```text
data/fixtures/sample_water_quality_indicators.csv
outputs/water_quality/water_quality_scores.csv
outputs/water_quality/water_quality_summary.csv
```

Accepted useful columns:

```text
time
site_id
node_id
turbidity_ntu
ndti
chlorophyll_a_ug_l
ndci
water_temperature_c
thermal_anomaly_c
```

Command:

```bash
PYTHONPATH=src /Users/dtecx/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 -m flood_decision.cli score-water-quality \
  --input-csv data/fixtures/sample_water_quality_indicators.csv
```
