from __future__ import annotations

import argparse
import contextlib
import http.server
import os
from pathlib import Path
import socket
import socketserver
import subprocess
import sys
import webbrowser


ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
DASHBOARD_DIR = ROOT / "outputs" / "jury_dashboard"
DASHBOARD_HTML = DASHBOARD_DIR / "risk_dashboard.html"


class DashboardRequestHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(DASHBOARD_DIR), **kwargs)

    def _route_dashboard(self) -> None:
        if self.path in {"", "/"}:
            self.path = "/risk_dashboard.html"

    def do_GET(self) -> None:
        self._route_dashboard()
        super().do_GET()

    def do_HEAD(self) -> None:
        self._route_dashboard()
        super().do_HEAD()

    def log_message(self, format: str, *args) -> None:
        print(f"[web] {self.address_string()} - {format % args}")


class ReusableTCPServer(socketserver.TCPServer):
    allow_reuse_address = True


def _project_env() -> dict[str, str]:
    env = os.environ.copy()
    pythonpath = str(SRC)
    if env.get("PYTHONPATH"):
        pythonpath = f"{pythonpath}{os.pathsep}{env['PYTHONPATH']}"
    env["PYTHONPATH"] = pythonpath
    return env


def _run_step(label: str, command: list[str]) -> None:
    print(f"\n==> {label}")
    try:
        subprocess.run(command, cwd=ROOT, env=_project_env(), check=True)
    except FileNotFoundError as exc:
        raise SystemExit(f"Could not run {command[0]!r}: {exc}") from exc
    except subprocess.CalledProcessError as exc:
        message = [
            f"\n{label} failed with exit code {exc.returncode}.",
            "If this is a fresh machine, install the project dependencies first:",
            f"  {sys.executable} -m pip install -e .",
            "Then run:",
            f"  {sys.executable} main.py --rebuild",
        ]
        raise SystemExit("\n".join(message)) from exc


def rebuild_outputs() -> None:
    _run_step(
        "Running calibrated Nysa retention ranking",
        [sys.executable, "-m", "flood_decision.cli", "run-nysa-validation"],
    )
    _run_step(
        "Building jury dashboard HTML",
        [sys.executable, str(ROOT / "tools" / "build_jury_dashboard.py")],
    )


def _port_is_free(host: str, port: int) -> bool:
    with contextlib.closing(socket.socket(socket.AF_INET, socket.SOCK_STREAM)) as sock:
        sock.settimeout(0.2)
        return sock.connect_ex((host, port)) != 0


def choose_port(host: str, preferred_port: int, attempts: int = 20) -> int:
    for port in range(preferred_port, preferred_port + attempts):
        if _port_is_free(host, port):
            return port
    raise SystemExit(
        f"No free port found from {preferred_port} to {preferred_port + attempts - 1}."
    )


def ensure_dashboard_exists() -> None:
    if DASHBOARD_HTML.exists():
        return
    raise SystemExit(
        "\n".join(
            [
                f"Dashboard not found: {DASHBOARD_HTML}",
                "Run this once to generate it:",
                f"  {sys.executable} main.py --rebuild",
            ]
        )
    )


def serve(host: str, port: int, open_browser: bool) -> None:
    ensure_dashboard_exists()
    selected_port = choose_port(host, port)
    url = f"http://{host}:{selected_port}/"

    print("\nRetention Investment Prioritizer")
    print(f"Dashboard: {url}")
    print("Press Ctrl+C to stop the server.\n")

    if open_browser:
        webbrowser.open(url)

    with ReusableTCPServer((host, selected_port), DashboardRequestHandler) as httpd:
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nServer stopped.")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "One-command launcher for the CASSINI flood-retention MVP dashboard."
        )
    )
    parser.add_argument("--host", default="127.0.0.1", help="Host to bind.")
    parser.add_argument("--port", type=int, default=8000, help="Preferred port.")
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="Start the server without opening a browser tab.",
    )
    parser.add_argument(
        "--rebuild",
        action="store_true",
        help="Re-run the ranking pipeline and rebuild the dashboard before serving.",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Verify that the dashboard exists, print the URL, and exit.",
    )
    return parser


def main() -> int:
    args = build_parser().parse_args()

    if args.rebuild:
        rebuild_outputs()

    ensure_dashboard_exists()
    selected_port = choose_port(args.host, args.port)
    if args.check:
        print(f"Dashboard is ready: http://{args.host}:{selected_port}/")
        return 0

    serve(args.host, selected_port, open_browser=not args.no_browser)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
