#!/usr/bin/env python3
from __future__ import annotations

import argparse
import getpass
import os
from pathlib import Path
import re


DEFAULT_AOI_WKT = (
    "POLYGON((16.7 50.2, 17.5 50.2, 17.5 50.8, 16.7 50.8, 16.7 50.2))"
)


def _load_asf_search():
    try:
        import asf_search as asf
    except ModuleNotFoundError as exc:
        raise SystemExit(
            "Missing dependency: asf_search. Install it in your active venv with "
            "`python -m pip install asf-search`."
        ) from exc
    return asf


def _credential_value(value: str | None, env_name: str, prompt: str, *, secret: bool = False) -> str:
    if value:
        return value
    env_value = os.environ.get(env_name)
    if env_value:
        return env_value
    if secret:
        return getpass.getpass(prompt)
    return input(prompt)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Search and optionally download Sentinel-1 GRD scenes from ASF/Earthdata."
    )
    parser.add_argument("--aoi-wkt", default=DEFAULT_AOI_WKT)
    parser.add_argument("--start", default="2024-09-01T00:00:00Z")
    parser.add_argument("--end", default="2024-09-30T23:59:59Z")
    parser.add_argument("--max-results", type=int, default=20)
    parser.add_argument("--output-dir", type=Path, default=Path("data/cache/sentinel1"))
    parser.add_argument("--username", help="Earthdata username. Or set EARTHDATA_USERNAME.")
    parser.add_argument("--password", help="Earthdata password. Or set EARTHDATA_PASSWORD.")
    parser.add_argument(
        "--download",
        action="store_true",
        help="Download products. Without this flag the script only lists matches.",
    )
    return parser


def main() -> int:
    args = build_parser().parse_args()
    asf = _load_asf_search()

    results = asf.search(
        platform=asf.PLATFORM.SENTINEL1,
        processingLevel=asf.PRODUCT_TYPE.GRD_HD,
        intersectsWith=args.aoi_wkt,
        start=args.start,
        end=args.end,
        maxResults=args.max_results,
    )

    print(f"Found {len(results)} Sentinel-1 GRD products")
    for idx, result in enumerate(results, start=1):
        props = result.properties
        print(
            f"{idx:>2}. {props.get('fileName', result.properties.get('sceneName', 'unknown'))} | "
            f"{props.get('startTime', '')} | {props.get('flightDirection', '')} | "
            f"{props.get('url', '')}"
        )

    if not args.download:
        print("List-only mode. Add --download after verifying the scenes.")
        return 0

    username = _credential_value(args.username, "EARTHDATA_USERNAME", "Earthdata username: ")
    password = _credential_value(
        args.password,
        "EARTHDATA_PASSWORD",
        "Earthdata password: ",
        secret=True,
    )
    try:
        session = asf.ASFSession().auth_with_creds(username, password)
    except Exception as exc:
        message = str(exc)
        match = re.search(r"resolution_url=([^\s]+)", message)
        if match:
            print(
                "Earthdata login succeeded, but ASF still needs application approval.\n"
                f"Open this URL once in your browser, approve ASF, then rerun: {match.group(1)}"
            )
            return 2
        raise
    args.output_dir.mkdir(parents=True, exist_ok=True)
    results.download(path=str(args.output_dir), session=session)
    print(f"Downloaded Sentinel-1 products to: {args.output_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
