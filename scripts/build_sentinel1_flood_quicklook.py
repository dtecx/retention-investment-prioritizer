#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
from pathlib import Path
import zipfile

import numpy as np
from PIL import Image


Image.MAX_IMAGE_PIXELS = None


BEFORE_HINT = "20240903"
AFTER_HINT = "20240915"


def _find_zip(input_dir: Path, hint: str) -> Path:
    matches = sorted(input_dir.glob(f"*{hint}*.zip"))
    if not matches:
        raise SystemExit(f"No Sentinel-1 ZIP matching {hint} in {input_dir}")
    return matches[0]


def _measurement_name(zip_path: Path, polarization: str) -> str:
    pol = polarization.lower()
    with zipfile.ZipFile(zip_path) as zf:
        names = [
            name
            for name in zf.namelist()
            if "/measurement/" in name
            and name.lower().endswith(".tiff")
            and f"-{pol}-" in name.lower()
        ]
    if not names:
        raise SystemExit(f"No {polarization} measurement TIFF in {zip_path}")
    return names[0]


def _read_downsampled(zip_path: Path, polarization: str, width: int) -> np.ndarray:
    member = _measurement_name(zip_path, polarization)
    with zipfile.ZipFile(zip_path) as zf:
        with zf.open(member) as fh:
            image = Image.open(fh)
            ratio = width / image.size[0]
            height = max(1, int(round(image.size[1] * ratio)))
            image = image.resize((width, height), Image.Resampling.BOX)
            array = np.asarray(image, dtype=np.float32)
    return array


def _crop_common(*arrays: np.ndarray) -> list[np.ndarray]:
    height = min(item.shape[0] for item in arrays)
    width = min(item.shape[1] for item in arrays)
    return [item[:height, :width] for item in arrays]


def _normalize_log(array: np.ndarray) -> np.ndarray:
    logged = np.log1p(np.maximum(array, 0.0))
    low, high = np.nanpercentile(logged, [2, 98])
    return np.clip((logged - low) / max(high - low, 1e-6), 0.0, 1.0)


def _save_gray(array: np.ndarray, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray((array * 255).astype(np.uint8), mode="L").save(path)


def _save_rgb(rgb: np.ndarray, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray((np.clip(rgb, 0.0, 1.0) * 255).astype(np.uint8), mode="RGB").save(path)


def build_quicklook(input_dir: Path, output_dir: Path, width: int) -> dict[str, object]:
    before_zip = _find_zip(input_dir, BEFORE_HINT)
    after_zip = _find_zip(input_dir, AFTER_HINT)

    before_vh = _read_downsampled(before_zip, "VH", width)
    after_vh = _read_downsampled(after_zip, "VH", width)
    before_vv = _read_downsampled(before_zip, "VV", width)
    after_vv = _read_downsampled(after_zip, "VV", width)
    before_vh, after_vh, before_vv, after_vv = _crop_common(
        before_vh,
        after_vh,
        before_vv,
        after_vv,
    )

    before_vh_n = _normalize_log(before_vh)
    after_vh_n = _normalize_log(after_vh)
    before_vv_n = _normalize_log(before_vv)
    after_vv_n = _normalize_log(after_vv)

    ratio = after_vh / np.maximum(before_vh, 1.0)
    after_dark_threshold = np.nanpercentile(after_vh, 22)
    ratio_threshold = np.nanpercentile(ratio, 30)
    flood_like = (after_vh <= after_dark_threshold) & (ratio <= ratio_threshold)

    # Remove isolated single-pixel noise with a tiny majority filter.
    padded = np.pad(flood_like.astype(np.uint8), 1, mode="edge")
    neighbors = sum(
        padded[dy : dy + flood_like.shape[0], dx : dx + flood_like.shape[1]]
        for dy in range(3)
        for dx in range(3)
    )
    flood_like = neighbors >= 4

    output_dir.mkdir(parents=True, exist_ok=True)
    _save_gray(before_vh_n, output_dir / "sentinel1_before_vh.png")
    _save_gray(after_vh_n, output_dir / "sentinel1_after_vh.png")
    _save_gray(np.maximum(before_vv_n, before_vh_n), output_dir / "sentinel1_before_composite.png")
    _save_gray(np.maximum(after_vv_n, after_vh_n), output_dir / "sentinel1_after_composite.png")

    change_rgb = np.dstack(
        [
            np.maximum(after_vh_n - before_vh_n, 0.0),
            after_vh_n,
            before_vh_n,
        ]
    )
    overlay = np.dstack([after_vh_n, after_vh_n, after_vh_n])
    overlay[flood_like] = [0.12, 0.46, 1.0]
    _save_rgb(change_rgb, output_dir / "sentinel1_vh_change_rgb.png")
    _save_rgb(overlay, output_dir / "sentinel1_flood_like_overlay.png")
    Image.fromarray((flood_like.astype(np.uint8) * 255), mode="L").save(
        output_dir / "sentinel1_flood_like_mask.png"
    )

    metrics = {
        "before_zip": before_zip.name,
        "after_zip": after_zip.name,
        "quicklook_width_px": flood_like.shape[1],
        "quicklook_height_px": flood_like.shape[0],
        "quicklook_pixels": int(flood_like.size),
        "flood_like_pixels": int(flood_like.sum()),
        "flood_like_share": round(float(flood_like.mean()), 6),
        "after_vh_dark_threshold_dn": round(float(after_dark_threshold), 3),
        "vh_ratio_threshold": round(float(ratio_threshold), 6),
        "method_note": (
            "Downsampled raw Sentinel-1 GRD VH/VV quicklook. Flood-like mask uses "
            "dark after-event VH plus VH after/before decrease. Not terrain-corrected "
            "or radiometrically calibrated; use as visual source evidence, not an "
            "authoritative flood extent."
        ),
    }
    with (output_dir / "sentinel1_quicklook_metrics.csv").open(
        "w",
        encoding="utf-8",
        newline="",
    ) as fh:
        writer = csv.DictWriter(fh, fieldnames=list(metrics))
        writer.writeheader()
        writer.writerow(metrics)
    return metrics


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Build lightweight Sentinel-1 before/after flood quicklooks."
    )
    parser.add_argument("--input-dir", type=Path, default=Path("data/cache/sentinel1"))
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("outputs/sentinel1_quicklook"),
    )
    parser.add_argument("--width", type=int, default=1600)
    args = parser.parse_args()
    metrics = build_quicklook(args.input_dir, args.output_dir, args.width)
    print(f"Wrote Sentinel-1 quicklooks to: {args.output_dir}")
    print(
        "Flood-like quicklook share: "
        f"{metrics['flood_like_share']:.2%} "
        f"({metrics['flood_like_pixels']} / {metrics['quicklook_pixels']} pixels)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
