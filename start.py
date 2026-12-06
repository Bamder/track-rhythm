#!/usr/bin/env python3
"""Cross-platform launcher for TrackRhythm and ChartMaker.

This file is the single source of truth for launch configuration, dependency
checks, and startup behavior. `start.bat` (Windows) and
`ChartMaker/start.bat` are thin wrappers that forward to this script.

Usage:
    python start.py                     # game on 127.0.0.1:18473
    python start.py chartmaker          # ChartMaker on 127.0.0.1:18474
    python start.py --no-reload         # disable auto-reload
    python start.py --no-browser        # do not open a browser
    python start.py --host 0.0.0.0      # LAN access (see README)
"""

from __future__ import annotations

import argparse
import importlib.util
import subprocess
import sys
import threading
import webbrowser
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

# ================= CONFIG =================
# Edit these constants to change the defaults. Command-line flags override them.
GAME_HOST = "127.0.0.1"
GAME_PORT = 18473
GAME_RELOAD = True
GAME_OPEN_BROWSER = True

CHARTMAKER_HOST = "127.0.0.1"
CHARTMAKER_PORT = 18474
CHARTMAKER_RELOAD = True
CHARTMAKER_OPEN_BROWSER = True
# ==========================================

ROOT = Path(__file__).resolve().parent


@dataclass(frozen=True)
class AppConfig:
    name: str
    target: str
    host: str
    port: int
    reload: bool
    open_browser: bool
    modules: tuple[str, ...]
    requirements: str


GAME = AppConfig(
    name="game",
    target="app.main:app",
    host=GAME_HOST,
    port=GAME_PORT,
    reload=GAME_RELOAD,
    open_browser=GAME_OPEN_BROWSER,
    modules=(
        "fastapi",
        "uvicorn",
        "websockets",
        "torch",
        "torchvision",
        "PIL",
        "numpy",
        "ultralytics",
    ),
    requirements="requirements.txt",
)

CHARTMAKER = AppConfig(
    name="chartmaker",
    target="ChartMaker.server:app",
    host=CHARTMAKER_HOST,
    port=CHARTMAKER_PORT,
    reload=CHARTMAKER_RELOAD,
    open_browser=CHARTMAKER_OPEN_BROWSER,
    modules=("fastapi", "uvicorn"),
    requirements="ChartMaker/requirements.txt",
)

APPS = {"game": GAME, "chartmaker": CHARTMAKER}


def find_missing_modules(modules: Sequence[str]) -> list[str]:
    """Return modules that are not installed (without importing them)."""
    missing: list[str] = []
    for name in modules:
        try:
            found = importlib.util.find_spec(name) is not None
        except (ImportError, ModuleNotFoundError, ValueError):
            found = False
        if not found:
            missing.append(name)
    return missing


def verify_imports(app: AppConfig) -> bool:
    """Mirror the old start.bat import check so broken installs fail early."""
    if not app.modules:
        return True

    missing = find_missing_modules(app.modules)
    if missing:
        print(f"[ERROR] Missing dependencies: {', '.join(missing)}")
        print("Install them with:")
        print(f'    "{sys.executable}" -m pip install -r "{ROOT / app.requirements}"')
        return False

    check = [sys.executable, "-c", "import " + ", ".join(app.modules)]
    result = subprocess.run(
        check,
        cwd=ROOT,
        capture_output=True,
        text=True,
        errors="replace",
    )
    if result.returncode != 0:
        print("[ERROR] Dependencies are installed but failed to import.")
        print("Reinstall them with:")
        print(f'    "{sys.executable}" -m pip install -r "{ROOT / app.requirements}"')
        detail = (result.stderr or result.stdout).strip()
        if detail:
            print()
            print(detail)
        return False

    return True


def display_host(host: str) -> str:
    """Use a browser-friendly host when binding to all interfaces."""
    return "127.0.0.1" if host in ("", "0.0.0.0", "::") else host


def print_banner(app: AppConfig, host: str, port: int, reload: bool) -> None:
    url = f"http://{display_host(host)}:{port}"
    print("=" * 48)
    if app.name == "game":
        print(" TrackRhythm")
        print(f" Game:   {url}/?mode=gesture")
        print(f" ChartMaker: python start.py chartmaker (port {CHARTMAKER.port})")
        print(" Keys: F = upper lane, J = lower lane")
    else:
        print(" TrackRhythm ChartMaker")
        print(f" URL: {url}")
        print(" Charts: tracks/charts")
        print(" Audio:  app/static/audio")
    if not reload:
        print(" Auto-reload: off")
    print(" Press Ctrl+C to stop the server")
    print("=" * 48)
    print()


def parse_args(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Launch TrackRhythm or ChartMaker.",
    )
    parser.add_argument(
        "app",
        nargs="?",
        choices=sorted(APPS),
        default="game",
        help="application to launch (default: game)",
    )
    parser.add_argument("--host", help="bind host (overrides the config constant)")
    parser.add_argument("--port", type=int, help="bind port (overrides the config constant)")
    parser.add_argument(
        "--reload",
        dest="reload",
        action="store_true",
        default=None,
        help="enable auto-reload (default depends on the app)",
    )
    parser.add_argument(
        "--no-reload",
        dest="reload",
        action="store_false",
        help="disable auto-reload",
    )
    parser.add_argument(
        "--browser",
        dest="browser",
        action="store_true",
        default=None,
        help="open a browser after startup (default depends on the app)",
    )
    parser.add_argument(
        "--no-browser",
        dest="browser",
        action="store_false",
        help="do not open a browser",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    app = APPS[args.app]

    host = args.host if args.host is not None else app.host
    port = args.port if args.port is not None else app.port
    reload = app.reload if args.reload is None else args.reload
    open_browser = app.open_browser if args.browser is None else args.browser

    if not verify_imports(app):
        return 1

    print_banner(app, host, port, reload)

    if open_browser:
        url = f"http://{display_host(host)}:{port}"
        timer = threading.Timer(3.0, webbrowser.open, args=(url,))
        timer.daemon = True
        timer.start()

    command = [
        sys.executable,
        "-m",
        "uvicorn",
        app.target,
        "--host",
        host,
        "--port",
        str(port),
    ]
    if reload:
        command.append("--reload")

    try:
        return subprocess.call(command, cwd=ROOT)
    except KeyboardInterrupt:
        return 130
    finally:
        print()
        print("Server stopped.")


if __name__ == "__main__":
    raise SystemExit(main())
