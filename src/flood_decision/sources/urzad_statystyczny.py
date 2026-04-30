from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pandas as pd


DEFAULT_RAW_DIR = Path(__file__).resolve().parents[3] / "data" / "raw" / "urzad_statystyczny"


def _num(value: Any, default: float = 0.0) -> float:
    if pd.isna(value):
        return default
    if isinstance(value, str):
        normalized = value.replace(",", ".")
        match = re.search(r"-?\d+(?:\.\d+)?", normalized)
        if not match:
            return default
        return float(match.group(0))
    return float(value)


def _row_by_label(df: pd.DataFrame, label: str) -> pd.Series:
    labels = df.iloc[:, 0].astype(str).str.replace(r"\s+", " ", regex=True).str.strip()
    mask = labels.str.casefold() == label.casefold()
    if not mask.any():
        raise ValueError(f"Could not find row labelled {label!r}")
    return df.loc[mask].iloc[0]


def _read_water_context(raw_dir: Path) -> dict[str, Any]:
    path = raw_dir / "II. ZASOBY WYKORZYSTANIE ZANIECZYSZCZENIE I OCHRONA WÓD.xlsx"
    regional = pd.read_excel(path, sheet_name="TABL. 2", header=None)
    hydro = pd.read_excel(path, sheet_name="TABL. 3", header=None)

    wroclaw = _row_by_label(regional, "Wrocław")
    nysa = _row_by_label(hydro, "Nysy Kłodzkiej")
    return {
        "rzgw_wroclaw": {
            "area_km2": _num(wroclaw.iloc[1]),
            "precipitation_mm": _num(wroclaw.iloc[2]),
            "external_inflow_mcm": _num(wroclaw.iloc[3]),
            "outflow_mcm": _num(wroclaw.iloc[4]),
            "outflow_mm": _num(wroclaw.iloc[5]),
            "flowing_water_resources_mcm": _num(wroclaw.iloc[6]),
        },
        "nysa_klodzka_basin": {
            "area_total_km2": _num(nysa.iloc[1]),
            "area_in_country_km2": _num(nysa.iloc[2]),
            "area_outside_country_km2": _num(nysa.iloc[3]),
            "precipitation_mm": _num(nysa.iloc[4]),
            "precipitation_in_country_mm": _num(nysa.iloc[5]),
            "outflow_total_mcm": _num(nysa.iloc[6]),
            "outflow_from_country_mcm": _num(nysa.iloc[7]),
        },
    }


def _read_small_retention(raw_dir: Path) -> dict[str, Any]:
    path = raw_dir / "II. ZASOBY WYKORZYSTANIE ZANIECZYSZCZENIE I OCHRONA WÓD.xlsx"
    df = pd.read_excel(path, sheet_name="TABL. 6", header=None)
    rows = {}
    for label in ("Dolnośląskie", "Opolskie", "P O L S K A"):
        row = _row_by_label(df, label)
        object_count = _num(row.iloc[1])
        capacity_mcm = _num(row.iloc[2]) / 1000.0
        artificial_objects = _num(row.iloc[5])
        artificial_capacity_mcm = _num(row.iloc[6]) / 1000.0
        rows[label] = {
            "object_count": object_count,
            "capacity_mcm": capacity_mcm,
            "capacity_mcm_per_object": capacity_mcm / object_count if object_count else 0.0,
            "artificial_reservoir_count": artificial_objects,
            "artificial_reservoir_capacity_mcm": artificial_capacity_mcm,
            "artificial_capacity_mcm_per_object": (
                artificial_capacity_mcm / artificial_objects if artificial_objects else 0.0
            ),
        }
    return rows


def _read_environment_financing(raw_dir: Path) -> dict[str, Any]:
    path = raw_dir / "V. EKONOMICZNE ASPEKTY OCHRONY ŚRODOWISKA.xlsx"
    df = pd.read_excel(path, sheet_name="TABL. 10", header=None)
    rows = {}
    for label in ("Dolnośląskie", "Opolskie", "P O L S K A"):
        row = _row_by_label(df, label)
        rows[label] = {
            "total_financing_m_pln": _num(row.iloc[1]) / 1000.0,
            "water_and_wastewater_financing_m_pln": _num(row.iloc[2]) / 1000.0,
            "air_climate_financing_m_pln": _num(row.iloc[3]) / 1000.0,
            "waste_financing_m_pln": _num(row.iloc[4]) / 1000.0,
            "other_financing_m_pln": _num(row.iloc[5]) / 1000.0,
        }
    return rows


def build_retention_cost_priors(raw_dir: str | Path = DEFAULT_RAW_DIR) -> dict[str, Any]:
    """Extract compact model priors from local Urząd Statystyczny tables.

    The raw spreadsheets are voivodship / basin scale rather than engineering
    designs. The model uses them as calibration context: regional water volume,
    existing small-retention density, and annual environmental-water financing.
    """

    raw = Path(raw_dir)
    water_context = _read_water_context(raw)
    small_retention = _read_small_retention(raw)
    financing = _read_environment_financing(raw)

    focus_regions = ("Dolnośląskie", "Opolskie")
    regional_capacity_mcm = sum(small_retention[item]["capacity_mcm"] for item in focus_regions)
    regional_objects = sum(small_retention[item]["object_count"] for item in focus_regions)
    regional_water_financing_m_pln = sum(
        financing[item]["water_and_wastewater_financing_m_pln"] for item in focus_regions
    )

    return {
        "source_files": [
            "II. ZASOBY WYKORZYSTANIE ZANIECZYSZCZENIE I OCHRONA WÓD.xlsx",
            "V. EKONOMICZNE ASPEKTY OCHRONY ŚRODOWISKA.xlsx",
        ],
        "water_context": water_context,
        "small_retention": small_retention,
        "environment_financing": financing,
        "model_priors": {
            "focus_regions": list(focus_regions),
            "regional_small_retention_capacity_mcm": regional_capacity_mcm,
            "regional_small_retention_objects": regional_objects,
            "regional_small_retention_mcm_per_object": (
                regional_capacity_mcm / regional_objects if regional_objects else 0.0
            ),
            "annual_water_financing_m_pln": regional_water_financing_m_pln,
            "nysa_basin_2024_precipitation_mm": water_context["nysa_klodzka_basin"][
                "precipitation_mm"
            ],
            "nysa_basin_2024_outflow_mcm": water_context["nysa_klodzka_basin"][
                "outflow_total_mcm"
            ],
        },
    }
