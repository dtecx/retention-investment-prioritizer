#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
from pathlib import Path
import zipfile


DEFAULT_VARIABLES = (
    "total_precipitation",
    "volumetric_soil_water_layer_1",
    "volumetric_soil_water_layer_2",
    "volumetric_soil_water_layer_3",
    "volumetric_soil_water_layer_4",
)


def _load_cdsapi():
    try:
        import cdsapi
    except ModuleNotFoundError as exc:
        raise SystemExit(
            "Missing dependency: cdsapi. Install it in your active venv with "
            "`python -m pip install cdsapi`."
        ) from exc
    return cdsapi


def _read_cdsapirc(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    values: dict[str, str] = {}
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or ":" not in line:
            continue
        key, value = line.split(":", 1)
        values[key.strip()] = value.strip()
    return values


def _client(cdsapi, cdsapirc: Path):
    config = _read_cdsapirc(cdsapirc)
    if not config:
        return cdsapi.Client()
    kwargs = {}
    if "url" in config:
        kwargs["url"] = config["url"]
    if "key" in config:
        kwargs["key"] = config["key"]
    if "verify" in config:
        kwargs["verify"] = config["verify"] not in {"0", "false", "False"}
    return cdsapi.Client(**kwargs)


def _zip_has_csv(path: Path) -> bool:
    try:
        with zipfile.ZipFile(path) as zf:
            return any(name.endswith(".csv") for name in zf.namelist())
    except zipfile.BadZipFile:
        return False


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Download CDS ERA5-Land time-series ZIPs for every model node."
    )
    parser.add_argument(
        "--coordinates-csv",
        type=Path,
        default=Path("data/fixtures/nysa_node_coordinates.csv"),
    )
    parser.add_argument("--start-date", default="2024-09-11")
    parser.add_argument("--end-date", default="2024-09-16")
    parser.add_argument("--dataset", default="reanalysis-era5-land-timeseries")
    parser.add_argument("--data-format", default="csv")
    parser.add_argument("--output-dir", type=Path, default=Path("data/raw/era5"))
    parser.add_argument(
        "--cdsapirc",
        type=Path,
        default=Path(".cdsapirc"),
        help="CDS config. Defaults to project .cdsapirc; use ~/.cdsapirc if you keep it there.",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Redownload even when the target node already has a CDS ZIP.",
    )
    return parser


def main() -> int:
    args = build_parser().parse_args()
    with args.coordinates_csv.open("r", encoding="utf-8-sig", newline="") as fh:
        coordinates = list(csv.DictReader(fh))
    columns = set(coordinates[0]) if coordinates else set()
    required = {"node_id", "latitude", "longitude"}
    missing = required.difference(columns)
    if missing:
        raise SystemExit(f"Missing columns in {args.coordinates_csv}: {sorted(missing)}")

    pending_rows = []
    for row in coordinates:
        node_id = str(row["node_id"])
        node_dir = args.output_dir / node_id
        existing = sorted(node_dir.glob("*.zip"))
        if existing and not args.overwrite:
            print(f"Skip {node_id}: existing ZIP found at {existing[0]}")
            continue
        pending_rows.append(row)

    if not pending_rows:
        print("All node ZIPs already exist. Use --overwrite to redownload.")
        return 0

    cdsapi = _load_cdsapi()
    client = _client(cdsapi, args.cdsapirc.expanduser())

    for row in pending_rows:
        node_id = str(row["node_id"])
        node_dir = args.output_dir / node_id
        node_dir.mkdir(parents=True, exist_ok=True)
        target = node_dir / f"{args.dataset}_{args.start_date}_{args.end_date}.zip"

        request = {
            "variable": list(DEFAULT_VARIABLES),
            "date": [args.start_date, args.end_date],
            "location": {
                "latitude": float(row["latitude"]),
                "longitude": float(row["longitude"]),
            },
            "data_format": args.data_format,
        }
        print(f"Submitting CDS request for {node_id} -> {target}")
        client.retrieve(args.dataset, request).download(str(target))
        if not _zip_has_csv(target):
            print(
                f"Warning: {target} was downloaded, but it does not look like the CSV ZIP "
                "expected by build-copernicus-scenario."
            )

    print(f"ERA5-Land raw downloads are in: {args.output_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
