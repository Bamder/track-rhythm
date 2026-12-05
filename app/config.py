import os

from pathlib import Path

# ---------- paths ----------
ROOT = Path(__file__).resolve().parents[1]
STATIC_DIR = Path(__file__).resolve().parent / "static"
TRACKS_DIR = ROOT / "tracks"
CHART_DIR = TRACKS_DIR / "charts"

# ---------- api ----------
API_PREFIX = "/api"
ROUTE_HEALTH = "/health"
STATIC_MOUNT_NAME = "static"

# ---------- gesture ----------
# Detector input size in pixels. 0 selects a device default (640 on CUDA,
# 448 on CPU); set GESTURE_IMGSZ to force a value (lower = faster).
GESTURE_IMGSZ = int(os.environ.get("GESTURE_IMGSZ", "0") or "0")
GESTURE_CONFIDENCE = float(os.environ.get("GESTURE_CONFIDENCE", "0.05") or "0.05")
# Downward velocity (screen heights/second) that starts a tap/hold gesture.
GESTURE_DOWN_ENTER = float(os.environ.get("GESTURE_DOWN_ENTER", "0.30") or "0.30")
# How close the hand must return to its start height before a hold releases.
GESTURE_RELEASE_TRAVEL = float(os.environ.get("GESTURE_RELEASE_TRAVEL", "0.02") or "0.02")
# Upward velocity that releases a hold immediately, without needing to return
# to the start height (used to chain taps).
GESTURE_UP_RELEASE = float(os.environ.get("GESTURE_UP_RELEASE", "0.30") or "0.30")
# Minimum time between two gesture starts on the same hand.
GESTURE_TAP_REFRACTORY_MS = float(
    os.environ.get("GESTURE_TAP_REFRACTORY_MS", "200") or "200"
)
