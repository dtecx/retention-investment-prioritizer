#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
from pathlib import Path
import zipfile


def _role_for_name(name: str) -> str:
    if "20240903" in name:
        return "before"
    if "20240915" in name:
        return "after"
    return "context"


def _polarization(path: str) -> str:
    lower = path.lower()
    if "-vv-" in lower:
        return "VV"
    if "-vh-" in lower:
        return "VH"
    return ""


def build_inventory(input_dir: Path, output_csv: Path) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for zip_path in sorted(input_dir.glob("S1*.zip")):
        with zipfile.ZipFile(zip_path) as zf:
            members = zf.infolist()
        measurements = [
            member
            for member in members
            if "/measurement/" in member.filename and member.filename.lower().endswith(".tiff")
        ]
        annotations = [
            member
            for member in members
            if "/annotation/" in member.filename and member.filename.lower().endswith(".xml")
        ]
        rows.append(
            {
                "role": _role_for_name(zip_path.name),
                "zip_name": zip_path.name,
                "zip_size_mb": round(zip_path.stat().st_size / 1024 / 1024, 1),
                "safe_root": members[0].filename.rstrip("/") if members else "",
                "measurement_count": len(measurements),
                "polarizations": ";".join(
                    sorted({pol for pol in (_polarization(item.filename) for item in measurements) if pol})
                ),
                "measurement_tiff_mb": round(
                    sum(item.file_size for item in measurements) / 1024 / 1024,
                    1,
                ),
                "annotation_xml_count": len(annotations),
                "status": "downloaded_raw_safe_zip",
            }
        )

    output_csv.parent.mkdir(parents=True, exist_ok=True)
    with output_csv.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0]) if rows else [])
        if rows:
            writer.writeheader()
            writer.writerows(rows)
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description="Summarize downloaded Sentinel-1 SAFE ZIPs.")
    parser.add_argument("--input-dir", type=Path, default=Path("data/cache/sentinel1"))
    parser.add_argument(
        "--output-csv",
        type=Path,
        default=Path("outputs/sentinel1_inventory.csv"),
    )
    args = parser.parse_args()
    rows = build_inventory(args.input_dir, args.output_csv)
    print(f"Wrote Sentinel-1 inventory to: {args.output_csv}")
    for row in rows:
        print(
            f"{row['role']}: {row['zip_name']} | {row['zip_size_mb']} MB | "
            f"{row['polarizations']} | {row['measurement_count']} measurement TIFFs"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
