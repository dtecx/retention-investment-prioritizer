from __future__ import annotations

import csv
import io
import json
import unicodedata
import zipfile
from pathlib import Path
from urllib.request import Request, urlopen

import pandas as pd


IMGW_BASE = "https://danepubliczne.imgw.pl"
IMGW_HYDRO_DAILY_URL = (
    IMGW_BASE
    + "/data/dane_pomiarowo_obserwacyjne/dane_hydrologiczne/dobowe/{year}/codz_{year}.zip"
)
IMGW_HYDRO_STATIONS_URL = (
    IMGW_BASE + "/data/dane_pomiarowo_obserwacyjne/dane_hydrologiczne/lista_stacji_hydro.csv"
)
IMGW_DAILY_PRECIP_URL = (
    IMGW_BASE
    + "/data/dane_pomiarowo_obserwacyjne/dane_meteorologiczne/dobowe/opad/{year}/{year}_{month:02d}_o.zip"
)
IMGW_CURRENT_HYDRO_API = IMGW_BASE + "/api/data/hydro/"


def download_public_file(url: str, target: str | Path) -> Path:
    target_path = Path(target)
    target_path.parent.mkdir(parents=True, exist_ok=True)
    req = Request(url, headers={"User-Agent": "flood-decision-hackathon/0.1"})
    with urlopen(req, timeout=90) as response:
        target_path.write_bytes(response.read())
    return target_path


def _read_wrapped_csv_from_zip(zip_path: str | Path, member: str | None = None) -> list[list[str]]:
    with zipfile.ZipFile(zip_path) as zf:
        name = member or zf.namelist()[0]
        text = zf.read(name).decode("cp1250")
    rows: list[list[str]] = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith('"') and line.endswith('"'):
            line = line[1:-1]
        line = line.replace('""', '"')
        rows.extend(csv.reader([line]))
    return rows


def _read_zip_member_text(zip_path: str | Path, encoding: str = "cp1250") -> str:
    """Read ZIP member, tolerating IMGW archives with CRC metadata quirks."""

    with zipfile.ZipFile(zip_path) as zf:
        name = zf.namelist()[0]
        chunks: list[bytes] = []
        handle = zf.open(name)
        try:
            while True:
                try:
                    chunk = handle.read(1024 * 256)
                except zipfile.BadZipFile:
                    break
                if not chunk:
                    break
                chunks.append(chunk)
        finally:
            try:
                handle.close()
            except zipfile.BadZipFile:
                pass
    return b"".join(chunks).decode(encoding)


def read_daily_hydro_zip(zip_path: str | Path) -> pd.DataFrame:
    """Read official IMGW daily hydrology archive `codz_YEAR.zip`."""

    rows = _read_wrapped_csv_from_zip(zip_path)
    df = pd.DataFrame(
        rows,
        columns=[
            "station_id",
            "station",
            "river",
            "hydro_year",
            "hydro_month",
            "day",
            "water_level_cm",
            "flow_m3s",
            "water_temp_c",
            "calendar_month",
        ],
    )
    for col in ["hydro_year", "hydro_month", "day", "calendar_month"]:
        df[col] = pd.to_numeric(df[col], errors="coerce").astype("Int64")
    for col in ["water_level_cm", "flow_m3s", "water_temp_c"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df["station_id"] = df["station_id"].astype(str).str.strip()
    df["station"] = df["station"].astype(str).str.strip()
    df["river"] = df["river"].astype(str).str.strip()
    calendar_month = df["calendar_month"].fillna(df["hydro_month"])
    calendar_year = df["hydro_year"].where(~calendar_month.isin([11, 12]), df["hydro_year"] - 1)
    df["date"] = pd.to_datetime(
        {
            "year": calendar_year,
            "month": calendar_month,
            "day": df["day"],
        },
        errors="coerce",
    )
    return df.replace({9999: pd.NA, 99999.999: pd.NA, 99.9: pd.NA})


def read_hydro_station_list(path: str | Path) -> pd.DataFrame:
    df = pd.read_csv(
        path,
        header=None,
        encoding="cp1250",
        names=["station_id", "station", "river", "sort_code"],
        dtype=str,
    )
    df["station_id"] = df["station_id"].str.strip()
    df["station"] = df["station"].str.strip()
    df["river"] = df["river"].str.strip()
    return df


def read_daily_precip_zip(zip_path: str | Path) -> pd.DataFrame:
    """Read official IMGW daily precipitation archive.

    The first value after date is daily precipitation sum in mm. Remaining
    fields are quality/status/snow metadata and are kept with generic names for
    auditability.
    """

    text = _read_zip_member_text(zip_path, encoding="cp1250")
    rows = list(csv.reader(io.StringIO(text)))
    max_len = max(len(row) for row in rows)
    columns = [
        "station_id",
        "station",
        "year",
        "month",
        "day",
        "precip_mm",
    ] + [f"meta_{idx}" for idx in range(1, max_len - 5)]
    df = pd.DataFrame(rows, columns=columns[:max_len])
    for col in ["year", "month", "day"]:
        df[col] = pd.to_numeric(df[col], errors="coerce").astype("Int64")
    df["precip_mm"] = pd.to_numeric(df["precip_mm"], errors="coerce")
    df["station_id"] = df["station_id"].astype(str).str.strip()
    df["station"] = df["station"].astype(str).str.strip()
    df["date"] = pd.to_datetime(
        {"year": df["year"], "month": df["month"], "day": df["day"]},
        errors="coerce",
    )
    return df


def fetch_current_hydro() -> pd.DataFrame:
    req = Request(IMGW_CURRENT_HYDRO_API, headers={"User-Agent": "flood-decision-hackathon/0.1"})
    with urlopen(req, timeout=30) as response:
        payload = json.loads(response.read().decode("utf-8"))
    return pd.DataFrame(payload)


def _fold_text(value: object) -> str:
    text = str(value).casefold().replace("ł", "l").replace("Ł", "l")
    return "".join(
        char for char in unicodedata.normalize("NFKD", text) if not unicodedata.combining(char)
    )


def filter_by_river(df: pd.DataFrame, river_contains: str) -> pd.DataFrame:
    river = _fold_text(river_contains)
    mask = df["river"].map(_fold_text).str.contains(river, regex=False, na=False)
    return df[mask].copy()


def source_notes() -> dict[str, str]:
    return {
        "IMGW public API info": "https://dane.imgw.pl/apiinfo",
        "daily hydrology archive": IMGW_HYDRO_DAILY_URL,
        "daily precipitation archive": IMGW_DAILY_PRECIP_URL,
        "use_in_model": "ground-observed hydrology/meteo reference for calibration and validation",
        "required_credit": "Źródłem pochodzenia danych jest Instytut Meteorologii i Gospodarki Wodnej – Państwowy Instytut Badawczy",
    }
