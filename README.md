# TrackRhythm

English | [简体中文](README.zh-CN.md)

TrackRhythm is a Muse Dash–like two-lane rhythm game built around one **server-authoritative core** and two **parallel input directions**:

- **Keyboard Game** — implemented and playable today.
- **Gesture Sensing Game** — implemented with browser camera capture, tracked hand boxes/trails and downward-motion tap/hold detection.

The two directions are peers, not a main mode and a sub-mode. They share the same chart, judge, scoring, Hold logic, snapshots, and rendering. They differ only in the `InputSource` adapter that turns raw input into `tap` / `hold` events.

|                   | Keyboard Game           | Gesture Sensing Game         |
| ----------------- | ----------------------- | ---------------------------- |
| Status            | Implemented (M0)        | Implemented (camera)         |
| Entry point       | `?mode=keyboard`      | `?mode=gesture`            |
| Server adapter    | `KeyboardSource`      | `GestureSource`            |
| Browser capture   | `keydown` / `keyup` | `getUserMedia` JPEG frames |
| Transport message | `key`                 | `frame`                    |
| Needs a camera    | No                      | Yes                          |
| Game core         | Shared                  | Shared                       |

Today both directions are playable. `?mode=gesture` captures camera frames, renders the bottom-right camera feed with hand boxes and trails, and turns downward hand motion into `tap` / `hold` events.

Chart authoring lives in a separate **ChartMaker** application with its own backend and port. See [ChartMaker](#chartmaker-standalone-app).

## Quick Start

Requirements: Python 3.10+ and a modern browser. Gesture play also needs a camera and a secure context (`localhost` counts as secure).

```bash
python -m pip install -r requirements.txt
python start.py
```

`start.py` is the recommended cross-platform launcher; it checks dependencies and prints the exact `pip install` command if any are missing. On Windows you can also double-click `start.bat`, which forwards to `start.py` and shows the same dependency hint on failure. To use a specific Python environment, run that interpreter directly (for example `C:\path\to\python.exe start.py`).

Open the game:

[http://127.0.0.1:18473/](http://127.0.0.1:18473/)

You do **not** need to choose an input mode before starting. The selection screen and the in-game Settings (Esc pause menu) can switch between keyboard and gesture, and switching in-game is the recommended way.

The `?mode=` URLs are only shortcuts for opening a specific mode directly:

| Direction            | Shortcut URL                                                                  |
| -------------------- | ----------------------------------------------------------------------------- |
| Keyboard Game        | [http://127.0.0.1:18473/?mode=keyboard](http://127.0.0.1:18473/?mode=keyboard) |
| Gesture Sensing Game | [http://127.0.0.1:18473/?mode=gesture](http://127.0.0.1:18473/?mode=gesture)   |

For gesture play, allow camera access and press Start; the bottom-right card shows the tracked hands.

Common launcher options:

```bash
python start.py --port 9000        # change the port
python start.py --no-reload        # disable auto-reload
python start.py --no-browser       # do not open a browser
```

ChartMaker is optional and runs as a separate process:

```bash
python start.py chartmaker
```

Open [http://127.0.0.1:18474](http://127.0.0.1:18474). On Windows, `ChartMaker\start.bat` is the equivalent shortcut. See [ChartMaker](#chartmaker-standalone-app) for authoring details and [Deployment](#deployment) for LAN access.

## Model Pipeline

The model package keeps the repository's original four-stage layout, with the body swapped from digit classification to hand detection:

| Stage        | File                                                                            | Role                                                |
| ------------ | ------------------------------------------------------------------------------- | --------------------------------------------------- |
| data         | `dl_model/datasets/online_datasets.py`                                        | download / prepare / build / preview the dataset    |
| loading      | `dl_model/model/scripts/data_loader.py`                                       | parse `data.yaml`, pair images with labels, batch |
| model        | `dl_model/model/structure/hand_detector.py`                                   | YOLOv8n detector → `RawHand`                     |
| train / eval | `dl_model/model/scripts/train.py`, `DevTools/evaluate_yolo.py` (local-only) | train + val; IoU metrics                            |

`Trainer` keeps the original verbs (`train` / `test` / `save` / `load_checkpoint`); `data_loader` keeps `BatchGenerator`. `HandDetector` is an `nn.Module`, so it is called the same way as the original model: `detector(image)` returns the hand boxes.

Hand-tracking and tap/hold semantics live in the input layer (`app/game/input/gesture/`), not in `dl_model`.

```powershell
python -m dl_model.datasets.online_datasets download --list                 # raw dataset sources
python -m dl_model.datasets.online_datasets prepare hagrid-sample --hagrid <hagrid-root> # materialize
python -m dl_model.datasets.online_datasets build                           # build from manifests
python -m dl_model.model.scripts.train                                      # train + val
python -m dl_model.model.scripts.train --mode testonly                      # val only
```

## Shared Core

Both directions are built on the same rule: **the browser is a thin client, and Python is authoritative**. Python owns the chart clock, judgment, Hold state, scoring, and snapshots. The browser only plays audio, captures raw input, sends timestamps, and draws the latest snapshot.

This is an MVP variant (Model - Presenter - SerializationView - RenderingView). It keeps the core structure and advantages of MVP — an authoritative Model, a Presenter that orchestrates input and state updates, and a passive View — while moving the View to the browser and connecting it to the backend through an explicit JSON message contract. This makes it more aligned with modern frontend–backend separation and API-first development practice, and makes the frontend and backend loosely coupled and independently replaceable.

In code, that maps to:

- **Model** — `app/game/model.py` plus `app/game/domain/`: authoritative chart clock, judgment, scoring and Hold state.
- **Presenter** — `app/game/presenter.py`: applies `InputSource` events to the model and asks the serialization layer for the next payload.
- **SerializationView** — `app/game/view.py` (`GameView`): turns model state into the explicit `init` / `snapshot` / `vision` JSON contract.
- **RenderingView** — `app/static/js/view/` and the browser render loop in `app/static/js/client/session.js`: audio playback, raw input capture, and Canvas/DOM drawing only.

```text
Browser (thin client)
  AudioContext clock      ──────► audioMs (stamped on every input / sync)
  keydown / keyup         ──────► key {code, down, audioMs}
  getUserMedia            ──────► frame {JPEG, audioMs}
  sync timer (50 ms)      ──────► sync {audioMs}
  Canvas renderer         ◄────── snapshot / vision
  requestAnimationFrame   ──────► draw loop

        │  WebSocket transport (app/transport)
        ↓  browser → Python: key / frame / sync
        │
        ↑  Python → browser: snapshot / vision
        │

Python (authoritative)
  GameSession
    └─ GamePresenter
         ├─ InputSource.handle(message) → InputResult
         │    ├─ KeyboardSource: key → tap / hold
         │    └─ GestureSource: frame → tap / hold + vision
         ├─ GameModel (chart / judge / score / hold)
         └─ GameView → snapshot / vision
```

Switching direction is an adapter swap, not a rewrite:

```python
presenter = GamePresenter(chart, KeyboardSource(), chart_name)   # keyboard
presenter = GamePresenter(chart, GestureSource(), chart_name)    # camera
```

The component wiring has one explicit selection point:

```text
Browser (thin client)
  │  /ws/game?mode=keyboard|gesture
  │  key / binary frame / sync
  ▼
app/transport/ws.py
  │  source = create_input_source(mode)
  │            ↑
  │     app/game/input/registry.py
  ▼
GameSession
  │  injects input source
  ▼
GamePresenter
  ├─ InputSource (KeyboardSource | GestureSource)
  │    └─ handle(message) → InputResult(events, visual)
  ├─ GameModel (chart / judge / score / hold)
  └─ GameView ──► snapshot / vision ──► Browser
```

`ws.py` creates the source; `GameSession` injects it into `GamePresenter` through the constructor; the presenter creates the model and view. The presenter, model, view, and browser renderer contain no keyboard/gesture branches. A new direction is one `InputSource` implementation plus one `registry.py` entry.

- `app/game/domain/` is pure domain logic: no FastAPI, no WebSocket, no PyTorch.
- `app/transport/` owns WebSocket and binary-frame transport; `app/game/session.py` translates messages into presenter actions.
- `GamePresenter` orchestrates `InputSource` → `GameModel` → `GameView` without parsing transport message types.
- Every `InputSource` shares one lifecycle: `prepare() → handle(message) → InputResult → reset()`. `InputResult` carries `events` plus optional `visual` diagnostics, so the presenter has one input path and no `frame` special case.
- `keyboard/` and `gesture/` are symmetric packages. `app/game/input/registry.py` lazily resolves `?mode=` to `module:class`, so a keyboard session never imports PIL, torch, or the gesture detector.
- The browser never judges or scores, and does not need to know where the score file lives.
- WebSocket jitter changes feedback latency, not accuracy, because the browser sends the audio timestamp captured at the input moment.

---

## Direction 1 — Keyboard Game

### Status

Implemented (M0). Playable with `F` / `J`. This is the reference implementation of the shared core and the template the gesture direction must match.

### Launch

Install and start the server once with [Quick Start](#quick-start), then open [http://127.0.0.1:18473/?mode=keyboard](http://127.0.0.1:18473/?mode=keyboard).

### Controls

| Action            | Control                                       |
| ----------------- | --------------------------------------------- |
| Upper lane (blue) | `F`                                         |
| Lower lane (red)  | `J`                                         |
| Pause / resume    | `Esc` or `P`                              |
| Debug panel       | `D`                                         |
| Rotate covers     | Bottom buttons, mouse wheel, `←` / `→`  |
| Start game        | Center play button, or click the active cover |
| Restart / quit    | Pause or Results screen                       |

Hold `F` / `J` to complete Hold notes. If a lane is already held when a Hold starts, the Hold starts automatically, so a Hold can follow a rapid tap run without a re-press. Two Holds may overlap on different lanes; while a Hold is active, the other lane can still be tapped, but the held lane cannot be tapped.

The game auto-pauses when the tab is hidden or audio output is interrupted. Restarting shows a 3-second countdown, then starts audio and chart together from 0 ms.

### Client

- `app/static/index.html` — jukebox cover fan, gameplay canvas, pause / restart / results overlays.
- `app/static/js/app/main.js` — composition root: module wiring and play-session flow.
- `app/static/js/client/session.js` — thin-client session hub: state, server messages, note mirror, sync/render loops, camera adapter.
- `app/static/js/view/camera.js` — camera view: layout, status, box / trail overlay.
- `app/static/js/infra/camera/capture.js` — `getUserMedia`, frame sampling and JPEG encoding.
- `app/static/js/view/dom.js` — cached DOM element references.
- `app/static/js/tracks.js` — built-in track list.
- `app/static/js/view/hud.js` — score / combo / accuracy, judge pop, pause / result overlays.
- `app/static/js/view/covers.js` — cover fan rotation and selection.
- `app/static/js/view/countdown.js` — restart countdown.
- `app/static/js/view/debug.js` — debug panel.
- `app/static/js/audio/track.js` — audio context and track loading / caching.
- `app/static/js/input/keyboard.js` — raw `keydown` / `keyup` capture; it does not map keys to lanes.
- `app/static/js/net/client.js` — WebSocket client for `/ws/game`.
- `app/static/js/audio/clock.js` — `AudioContext` master clock.
- `app/static/js/audio/synth.js` — built-in synthesized click/bass track and chart score renderer.
- `app/static/js/view/stage.js` — paper-theme lane / note / Hold renderer.

The browser sends `sync` every 50 ms. Rendering uses `requestAnimationFrame` for interpolation only; it never advances game logic.

### Server

- `app/transport/ws.py` — `/ws/game` transport and socket lifetime.
- `app/transport/binary_frame.py` — binary frame header / JPEG payload decoding.
- `app/transport/message_pump.py` — ordered control messages plus latest-frame coalescing.
- `app/game/session.py` — transport messages → presenter actions; chart reload lifecycle.
- `app/game/chart_catalog.py` — chart path resolution and server-side chart loading.
- `app/game/presenter.py` — input → model → view orchestration (MVP Presenter).
- `app/game/model.py` — authoritative tick, judge, score, pause, restart, finish state (MVP Model).
- `app/game/view.py` — snapshot / vision JSON serialization from plain view data (MVP View).
- `app/game/domain/chart.py` — chart loading, grid / anchored timing, tick ↔ `audioMs`.
- `app/game/domain/judge.py` — Tap / Hold / Miss judgment.
- `app/game/domain/score.py` — combo and accuracy.
- `app/game/input/base.py` — unified `InputEvent` / `InputResult` / `InputCapabilities` / `InputSource` contract.
- `app/game/input/registry.py` — lazy `?mode=` → `InputSource` factory; the only place a direction is wired in.
- `app/game/input/keyboard/source.py` — Direction 1: raw key messages → `tap` / `hold` events.
- `app/game/input/gesture/source.py` — Direction 2: camera frames → tracked hands → `tap` / `hold` + visual diagnostics.

Key mapping lives on the server, not in the browser. The browser sends `{ code: "KeyF", down: true }`; `KeyboardSource` decides that this means the upper lane and emits a tap plus a Hold activation.

### Message Flow

```json
// client -> server
{ "type": "start",   "audioMs": 0 }
{ "type": "sync",    "audioMs": 1250 }
{ "type": "key",     "code": "KeyF", "down": true, "audioMs": 1240 }
{ "type": "pause",   "audioMs": 3000 }
{ "type": "resume",  "audioMs": 3000 }
{ "type": "restart", "audioMs": 0 }
{ "type": "load",    "chart": "charts/canon-in-c.json" }

// server -> client
{ "type": "init",     "mode": "keyboard", "chart": { "...": "..." } }
{ "type": "snapshot", "audioMs": 1250, "tick": 25, "score": 100, "combo": 1, "...": "..." }
{ "type": "error",    "message": "..." }
```

- `init` carries the playable notes plus the server-loaded `music` score; real recordings remain HTTP `audio` URLs.
- `snapshot` carries score, combo, accuracy, note states, judgment events, pause / finish flags, and debug counts.
- `load` rebuilds the presenter and returns a fresh `init`, so the browser never fetches chart internals directly.

### Timing & Judgment

```text
AudioContext.currentTime      — audio master clock, in the browser
Judge tick (20 Hz / 50 ms)    — chart time, judgment, Hold state, in Python
Render (requestAnimationFrame) — interpolation and drawing only
```

Default parameters (`app/game/domain/constants.py`):

```text
TICK_HZ          = 20
CHECK_OFFSET     = 0 ticks
EP / Perfect / Great = 0 / ±1 / ±2 ticks
FINALIZE_DELAY   = 2 ticks
HOLD_GRACE       = 2 ticks
MIN_NOTE_SPACING = 5 ticks (250 ms on one lane)
MAX_CATCHUP      = 10 ticks
```

Resulting windows:

```text
Extremely Perfect  ±25 ms
Perfect            25–75 ms
Great              75–125 ms
Miss               > 125 ms
```

The minimum spacing between notes on one lane is 5 ticks, so 1/8 notes at 120 BPM are the fastest supported pattern. 1/8 notes at 150 BPM would overlap judgment windows.

### Tests

```bash
python -m pytest tests -v
```

Coverage includes EP / Perfect / Great / Miss, one event consuming one note, simultaneous two-lane doubles, delayed Miss finalization, Hold completion and early release, anchored timing maps, minimum spacing and Hold overlap validation, all committed charts, score / combo / accuracy, and the keyboard source → session flow.

### Limitations

- Keyboard mode has no camera; gesture mode uses `?mode=gesture`.
- Judgment is capped at 20 Hz, so no sub-25 ms timing resolution.
- No input latency calibration or offset UI yet.

---

## Direction 2 — Gesture Sensing Game

### Status

**Implemented.** The browser captures camera frames and sends them over `/ws/game`; `GestureSource` runs the YOLOv8n hand detector, tracker and downward-motion detector. The bottom-right card shows the live camera feed with tracked hand boxes and movement trails.

Cold-start evaluation on the frozen splits:

```text
IoU 0.3: 52/54
IoU 0.5: 51/54
empty 321: 0 false frames
holdout 201: 0 false frames
```

The browser uploads 640 px **binary JPEG frames** at up to 60 fps (frame-paced with `requestVideoFrameCallback`); YOLOv8n inference is about 12 ms on the reference RTX 4060 Ti. The detector uses 640 px input on CUDA and 448 px on CPU by default.

### Launch

Start the server with [Quick Start](#quick-start), then open [http://127.0.0.1:18473/?mode=gesture](http://127.0.0.1:18473/?mode=gesture), allow camera access, and press Start. Left/right hands map to the up/down lanes by default. Switch modes from the top-right gear on the selection screen, or from Settings in the ESC pause menu; the selection-screen legend follows the active mode (F/J keys or hand gestures).

### Controls

- Flick a hand downward and back up: **tap**.
- Move a hand down and keep it below the height where the flick started: **hold**.
- A fast upward flick releases the hold immediately, even if the hand has not returned to the exact start height, so repeated taps chain naturally. A slow return to the start height also releases it.
- Every downward start also activates the hold optimistically, like a keydown. A quick flick releases it as soon as the hand rebounds, so only a hand kept low sustains a Hold note.
- Each recognized tap/hold flashes its lane; the status panel above the camera shows `Upper` in blue and `Lower` in coral, with `Tapping` / `Holding`.
- Only boxes that survive the tracker are drawn and added to the trail.

### Client

`app/static/js/infra/camera/capture.js` captures `getUserMedia` and sends binary JPEG frames. It requests a 60 fps camera mode and uses `requestVideoFrameCallback` to send one frame per decoded video frame; append `?fps=30` to the URL to cap the capture rate. `app/static/js/view/camera.js` draws the returned boxes/trails on an overlay canvas over the bottom-right video. `app/static/js/client/session.js` joins capture and view, and `app/static/js/app/main.js` wires the camera lifecycle to game start/pause/finish.

### Server

`GestureSource` decodes the binary frame, runs the YOLO hand detector from `dl_model/model/structure/hand_detector.py`, feeds the downward motion into `MotionDetector`, and returns the same `InputResult` as the keyboard: `events` plus optional `visual` diagnostics. `GamePresenter` keeps the Model-Presenter-View split: it applies input events to `GameModel` and asks `GameView` to serialize a snapshot or vision payload.

Motion tuning lives in `MotionConfig` (`app/game/input/gesture/motion.py`): `down_enter` is the downward velocity that starts a gesture, `hold_release_travel` is how far the hand must rise back toward the start height before release, `up_release` is the upward velocity that ends a hold regardless of height, `release_ms` debounces the slow-return release, and `tap_refractory_ms` limits repeat taps.

### Message Flow

Up: one binary WebSocket frame

```text
uint32 little-endian header length
JSON header: {"audioMs": 1234, "timeMs": 5678}
JPEG bytes
```

The earlier JSON `{"type": "frame", "image": "data:image/jpeg;base64,..."}` is still accepted.

Down:

```json
{"type": "vision", "vision": {"hands": [], "trails": {"left": [], "right": []}}, "snapshot": null}
```

`snapshot` is non-null only when the frame produced game events.

### Timing & Judgment

Tap/hold events use `audioMs` for judgment; `timeMs` is only used for motion velocity. The browser timestamps each frame when the video frame is drawn and back-dates the audio clock by the JPEG-encode/send delay, so judgment uses the frame's moment rather than the WebSocket send moment. A downward start emits the tap (which starts a Hold head) and a hold activation together, like a keydown; keeping the hand below its starting height sustains the hold, and lifting it releases the hold. Smoothing in both the tracker and the motion detector is derived from `dt`, so switching between 30 and 60 fps keeps the same wall-clock response while reducing jitter at 60 fps.

### Tests

53 tests pass, including binary frame decoding, WebSocket frame/vision smoke tests, session dispatch, input-source isomorphism, tracker and repeated tap/hold rearm tests, and frame-rate-independent smoothing.

### Limitations

Single camera stream, normally up to about 60 fps when the camera supports it (`?fps=30` lowers the target); the actual rate can fall below that under CPU inference or weak lighting. No per-user calibration. The reference checkpoint misses 3/54 frames at IoU 0.5, and fast motion blur can still produce misses. Camera permission and a localhost/HTTPS context are required.

---

## Shared Reference

These parts are common to both directions.

### Tech Stack

| Layer         | Technology                                             | Role                                                       |
| ------------- | ------------------------------------------------------ | ---------------------------------------------------------- |
| Language      | Python 3.10+                                           | server-authoritative game core, API, tooling               |
| Web framework | FastAPI 0.115 / Uvicorn 0.32                           | HTTP routes, static hosting, WebSocket endpoint            |
| Realtime      | WebSocket (`websockets` 16)                          | `/ws/game`: input messages in, snapshots out             |
| ML runtime    | PyTorch 2.11 + TorchVision, Pillow, NumPy, Ultralytics | YOLOv8n hand detector + tracker (query localizer fallback) |
| Frontend      | Vanilla JavaScript ES modules                          | no framework, no bundler, no build step                    |
| ChartMaker    | Separate FastAPI/Uvicorn app + vanilla JS              | optional standalone chart editor on port 18474              |
| Rendering     | HTML5 Canvas 2D                                        | lanes, notes, Holds, effects                               |
| Audio         | Web Audio API                                          | audio master clock, synthesized tracks, playback           |
| Data          | JSON charts and scores, PyTorch `.pt` checkpoint     | chart timing/notes, music score, model weights             |
| Tests         | Python `unittest`                                    | judgment, charts, scoring, input flow                      |

There is no database, no Node.js/npm dependency, and no bundler. The browser loads `app/static` directly through FastAPI.

### Environment Dependencies

- **Python 3.10+**. The code uses `X | Y` type annotations; the reference environment is Python 3.13.5 on Windows.
- **Python packages**:

```bash
pip install fastapi uvicorn websockets
# optional: hand-center training/inference (dl_model)
pip install torch torchvision pillow numpy tqdm ultralytics opencv-python
```

- **Model checkpoints**: `dl_model/checkpoints/yolo_hand.pt` (default gesture detector), plus `localizer.pt`, `gate.pt`, `points.json` as the query fallback. Training is optional and zero-setup inference never calibrates the player.
- **Browser**: a modern browser with Canvas, Web Audio, ES modules, and WebSocket support.
- **GPU (optional)**: PyTorch uses CUDA automatically when available; the game and tests run on CPU.
- **ChartMaker**: only needs FastAPI and Uvicorn. Install with `pip install -r ChartMaker/requirements.txt`; it does not require PyTorch.
- **Root dependencies**: `requirements.txt` lists the game's Python packages. `start.py` is the source of truth for launch configuration and dependency checks; `start.bat` is only a Windows wrapper. ChartMaker has its own smaller `ChartMaker/requirements.txt`.

Reference environment (not pinned):

```text
fastapi 0.115.0    uvicorn 0.32.0     websockets 16.0
torch 2.11.0       torchvision 0.26.0 pillow 11.1.0
numpy 2.3.4        tqdm 4.67.1
```

### Configuration

Configuration is code/script based; there is no `.env` file.

`start.py` (top-of-file constants):

| Variable              | Default       | Meaning                             |
| --------------------- | ------------- | ----------------------------------- |
| `GAME_HOST`         | `127.0.0.1` | Bind host                           |
| `GAME_PORT`         | `18473`     | Bind port                           |
| `GAME_RELOAD`       | `True`      | Uvicorn auto-reload on code changes |
| `GAME_OPEN_BROWSER` | `True`      | Open the game URL after startup     |

The interpreter is whichever Python runs `start.py`. Command-line flags `--host`, `--port`, `--reload` / `--no-reload`, and `--browser` / `--no-browser` override these defaults. ChartMaker uses matching `CHARTMAKER_*` constants.

Beyond the launcher constants, runtime configuration lives in three small files: `app/config.py` holds shared paths, data roots, HTTP route constants, and the gesture detector overrides; `app/game/input/gesture/config.py` (retired) held the old placeholder settings; gameplay tuning lives in `app/game/domain/constants.py`.

| Setting                       | Location                | Default           | Meaning                                                          |
| ----------------------------- | ----------------------- | ----------------- | ---------------------------------------------------------------- |
| `API_PREFIX`                | `app/config.py`       | `/api`          | HTTP API prefix                                                  |
| `STATIC_DIR`                | `app/config.py`       | `app/static`    | Browser client root                                              |
| `STATIC_MOUNT_NAME`         | `app/config.py`       | `static`        | Static mount name                                                |
| `ROOT`                      | `app/config.py`       | repository root   | Base path for data lookups                                       |
| `ROUTE_HEALTH`              | `app/config.py`       | `/health`       | Health check route                                               |
| `TRACKS_DIR`                | `app/config.py`       | `tracks/`       | Server-side chart and music root                                 |
| `CHART_DIR`                 | `app/config.py`       | `tracks/charts` | Playable chart directory                                         |
| `GESTURE_IMGSZ`             | `app/config.py` / env | `0` (auto)      | Detector input size; auto is 640 on CUDA, 448 on CPU             |
| `GESTURE_CONFIDENCE`        | `app/config.py` / env | `0.05`          | Detector confidence threshold                                    |
| `GESTURE_DOWN_ENTER`        | `app/config.py` / env | `0.30`          | Downward velocity that starts a gesture                          |
| `GESTURE_RELEASE_TRAVEL`    | `app/config.py` / env | `0.02`          | Return distance toward the start height that releases a hold     |
| `GESTURE_UP_RELEASE`        | `app/config.py` / env | `0.30`          | Upward velocity that releases a hold even below the start height |
| `GESTURE_TAP_REFRACTORY_MS` | `app/config.py` / env | `200`           | Minimum time between gesture starts                              |

`GESTURE_IMGSZ`, `GESTURE_CONFIDENCE`, and the motion thresholds can be overridden through environment variables, for example `GESTURE_IMGSZ=416` forces a faster, lower-resolution detector input, `GESTURE_DOWN_ENTER=0.22` makes taps easier to trigger, and `GESTURE_UP_RELEASE=0.20` makes the upward rebound release a hold more aggressively.

`app/game/domain/constants.py`:

| Setting                    | Default | Meaning                                     |
| -------------------------- | ------- | ------------------------------------------- |
| `TICK_HZ`                | `20`  | Judgment tick rate                          |
| `EP_TICKS`               | `0`   | Extremely Perfect window                    |
| `PERFECT_TICKS`          | `1`   | Perfect window                              |
| `GREAT_TICKS`            | `2`   | Great window                                |
| `FINALIZE_DELAY_TICKS`   | `2`   | Delay before an unmatched note becomes Miss |
| `HOLD_GRACE_TICKS`       | `2`   | Hold release grace                          |
| `MAX_CATCHUP_TICKS`      | `10`  | Maximum ticks advanced in one sync          |
| `MIN_NOTE_SPACING_TICKS` | `5`   | Minimum spacing on one lane                 |

Per-chart configuration lives in each chart JSON (`timing.mode`, `bpm`, `beats_per_bar`, `tick_hz`, `intro_ms` / `anchors`). Browser URL parameters: `mode` (`keyboard` or `gesture`), `chart` (`charts/...`), and `fps` (camera capture target, default `60`).

### Deployment

The supported deployment is a **single local process** started by `start.py` (or the Windows `start.bat` wrapper):

```bash
python start.py
```

```bat
start.bat
```

Manual equivalent:

```bash
python -m uvicorn app.main:app --host 127.0.0.1 --port 18473 --reload
```

Open [http://127.0.0.1:18473](http://127.0.0.1:18473). FastAPI serves the API under `/api`, the WebSocket at `/ws/game`, and the browser client from `/` (`app/static`, HTML mode).

Deployment notes:

- `start.py` validates the interpreter and core package imports before launching; `start.bat` forwards to it and repeats the dependency hint on failure.
- For LAN access, set `HOST=0.0.0.0` and open the port in the firewall. Do not expose the development server directly to the public internet.
- Disable `--reload` outside development.
- Each WebSocket owns its `GamePresenter` / `GameModel` in memory; there is no shared database or external session store.
- The app currently ships no Dockerfile, CI workflow, or production process manager.
- ChartMaker is an optional second process: `python start.py chartmaker` (or `ChartMaker\start.bat`) on `127.0.0.1:18474`. It shares `tracks/` and `app/static/audio/` with the game but does not require the game process to be running.
- The future camera direction requires a secure context (`https://` or `localhost`) for `getUserMedia`.

### ChartMaker (standalone app)

ChartMaker is an **optional separate application** in `ChartMaker/`, with its own FastAPI backend and its own port. The game server does not host it.

```bash
python start.py chartmaker
```

On Windows, `ChartMaker\start.bat` forwards to the same command.

Manual equivalent:

```bash
pip install -r ChartMaker/requirements.txt
python -m uvicorn ChartMaker.server:app --host 127.0.0.1 --port 18474 --reload
```

Open [http://127.0.0.1:18474](http://127.0.0.1:18474). Only `fastapi` and `uvicorn` are required; ChartMaker does not load PyTorch.

What it does:

- Uses an editor-first layout: File/Edit/Music/View menus, a collapsible sidebar, and a large timeline/transport area.
- The File menu owns chart lifecycle actions (new/open/save/import/export); the Music menu owns the chart's single music source; the sidebar holds Track, Timing, Calibrate, Notes, and Export panels.
- The Track panel starts with a compact **Selected** summary for Chart and Music source.
- A chart uses one music source: real `audio` (`audio/*.ogg`, decoded by the browser) **or** a synthesized `music` / `music_file` score (JSON timbre/note parts, rendered by Web Audio). They are alternatives, not both. The Selected summary shows the chosen path and its type (`audio` or `score`).
- Lists charts from `tracks/charts/` and opens them by name.
- Saves charts directly to `tracks/charts/` with the same URL-safe names the game expects.
- Uploads real audio to `app/static/audio/` or a synthesized score JSON to `tracks/music/`, then previews it immediately.
- Plays the chart's real recording when `audio` is set. When the chart uses `music_file` or inline `music`, ChartMaker synthesizes the score in the browser with the same Web Audio synth as the game; charts with neither fall back to the built-in demo track.
- Regenerates synthesized preview playback when BPM, beats per bar, or duration changes, so Play always uses the current grid settings.
- Sets title, BPM, beats per bar, intro offset, duration, and the music source (real audio or a synthesized score); available audio and score files appear as datalist suggestions.
- Snaps to 1/1, 1/2, 1/4, or 1/8. Click a lane to place a tap; with the Hold tool, drag across a lane to set a Hold.
- Supports selection, delete, undo, viewport scrolling/zooming, playback, a draggable seek bar, a synchronized waveform strip under the lanes, and JSON import/export.
- Includes a real-music calibration card: Tap BPM, ±1/±10 ms beat-offset nudges, loop A/B range, and waveform click/drag seeking.
- Edits both `grid` and `anchored` timing. Anchored charts expose editable bar/audio anchors, with add-at-playhead and fill-every-bar actions.
- Validates server-side with the game's own `app.game.domain.chart.build_chart`: 5-tick minimum spacing, Hold length and overlap, tap-inside-Hold, `tick_hz = 20`, and music-file resolution. Invalid saves return HTTP 422.
- Writes chart files atomically through the backend; downloaded JSON remains available as an offline backup.

ChartMaker edits both **grid** and **anchored** charts. Use anchored timing when a real recording drifts or needs per-bar alignment; the game's Anchor Tool remains available as a dedicated timeline/beat helper.

The app reuses the game's data directories:

```text
tracks/charts/           chart JSON, read and written by ChartMaker
tracks/music/            synthesized scores, suggested via the music_file datalist
app/static/audio/        uploaded/previewed real recordings
```

No database or separate copy of the data is used.

Keep ChartMaker bound to `127.0.0.1`: its save and upload endpoints write files directly into the repository.

### Chart Format

#### grid: fixed BPM

```json
{
  "title": "Demo",
  "audio": null,
  "duration_ms": 64000,
  "timing": {
    "mode": "grid",
    "bpm": 120,
    "beats_per_bar": 4,
    "tick_hz": 20,
    "intro_ms": 0
  },
  "notes": [
    { "id": 1, "beat": 4.0, "lane": "down", "type": "tap" },
    { "id": 2, "beat": 4.5, "lane": "up", "type": "tap" },
    { "id": 3, "beat": 6.0, "lane": "down", "type": "hold", "end_beat": 8.0 }
  ]
}
```

`audio: null` uses the built-in synthesized click/bass track. Set `"audio": "audio/xxx.ogg"` to use a real file. `audio` and `music` / `music_file` are alternatives: use one per chart, not both. ChartMaker enforces a single music source.

#### anchored: real recording

```json
{
  "timing": {
    "mode": "anchored",
    "bpm": 120,
    "beats_per_bar": 4,
    "tick_hz": 20,
    "anchors": [
      { "bar": 0, "audio_ms": 500 },
      { "bar": 1, "audio_ms": 2503 },
      { "bar": 2, "audio_ms": 4501 }
    ]
  }
}
```

`bpm` is only the nominal grid for chart authoring; `anchors` describe each bar's real audio start. Generate or edit them with ChartMaker's anchored timing panel, or with the Anchor Tool at [http://127.0.0.1:18473/tools/anchors.html](http://127.0.0.1:18473/tools/anchors.html).

#### Music score

A chart can point at a separate synthesized score. The chart keeps only a path:

```json
{
  "music_file": "music/canon-in-c.json"
}
```

When the server loads the chart, it resolves `music_file` relative to `tracks/`, validates it into a `MusicScore`, and sends the score inline in the WebSocket `init` payload. The browser therefore does not need to know or fetch the score path during a normal game session. Each part is a list of `[startBeat, durationBeats, noteName]` events:

```json
{
  "bpm": 100,
  "parts": [
    { "timbre": "bass",  "gain": 0.30, "notes": [[0, 1.9, "F2"], [2, 1.9, "F2"]] },
    { "timbre": "pluck", "gain": 0.10, "notes": [[0, 0.45, "A3"], [0.5, 0.45, "C4"]] },
    { "timbre": "bell",  "gain": 0.22, "notes": [[8, 0.95, "E5"], [9, 0.95, "D5"]] }
  ]
}
```

Available timbres are `bass`, `pluck`, `bell`, `pad`, and `piano`. The `piano` timbre uses additive partials with per-harmonic decay, slight inharmonicity, a detuned fundamental, an octave-below body resonance for high notes, and a gentle low-pass, so it is warmer than a plain sine/bell mix without requiring sample assets. Charts may still embed a `music` object directly for compatibility, but the built-in songs use `music_file` so chart and soundtrack can be edited or replaced independently.

Real recordings are different: `audio` stays an HTTP URL (`audio/xxx.ogg`) and is decoded by the browser, because audio files should not be sent through the WebSocket game channel. Score data is small enough to send inline; audio is not.

#### Validation

The server rejects:

- notes on the same lane closer than 5 ticks;
- same-lane tap notes inside a Hold interval;
- overlapping Holds on the same lane;
- invalid lane / type / beat;
- `tick_hz` other than 20.

Two Holds may overlap on different lanes (a double Hold).

#### Built-in tracks

```text
tracks/charts/
  canon-in-c.json     60s, 100 BPM, Canon in C (doubles + single-tap bridges)
  canon-in-d.json     60s, 100 BPM, Canon in D (original key, more doubles)
  la-campanella.json  92s, 120 BPM, La Campanella in G# minor
  rush-eb.json        72s, 120 BPM, RUSH E♭ (escalating E-flat-minor tribute)
  updraft.json        66s, 120 BPM, Updraft (density waves, rising register)

tracks/music/
  matching synthesized scores for the tracks above
```

Open a chart directly:

```text
http://127.0.0.1:18473/?chart=charts/canon-in-c.json
http://127.0.0.1:18473/?chart=charts/canon-in-d.json
http://127.0.0.1:18473/?chart=charts/la-campanella.json
http://127.0.0.1:18473/?chart=charts/rush-eb.json
http://127.0.0.1:18473/?chart=charts/updraft.json
```

### Project Layout

```text
start.py                     cross-platform launcher (source of truth)
start.bat                    Windows wrapper for start.py
requirements.txt             root Python dependencies

app/
  main.py                    FastAPI composition root
  config.py                  shared paths + HTTP route constants
  api.py                     /health HTTP adapter
  transport/
    ws.py                    /ws/game WebSocket transport
    binary_frame.py          binary frame header / payload decoding
    message_pump.py          ordered controls + latest-frame coalescing
  game/
    model.py                 authoritative game state (MVP Model)
    view.py                  snapshot / vision JSON (MVP View)
    presenter.py             input → model → view (MVP Presenter)
    session.py               transport messages → presenter actions
    chart_catalog.py         chart path resolution / loading
    domain/
      constants.py           tick / judgment parameters
      chart.py               chart loading, grid/anchored, tick ↔ audioMs
      music.py               MusicScore model, score loading and validation
      judge.py               Tap / Hold / Miss judgment
      score.py               combo / accuracy
    input/
      base.py                InputEvent / InputResult / InputCapabilities / InputSource
      registry.py            lazy ?mode= → module:class factory
      keyboard/              Direction 1
        source.py            KeyboardSource: key messages → tap / hold
      gesture/               Direction 2
        source.py            GestureSource: frames → events + visual diagnostics
        tracking.py          hand tracker: smoothing, gap bridging, active hold
        motion.py            downward motion → tap / hold / release
  static/
    index.html               jukebox selection + gameplay + pause/results
    style.css
    tools/anchors.html       anchor tool page
    js/
      app/main.js            composition root: wiring + play-session flow
      client/session.js      thin-client session: state, messages, loops, camera
      view/                  dumb DOM / canvas renderers
      infra/camera/capture.js getUserMedia + JPEG frame sampling
      audio/clock.js         audio master clock
      audio/track.js         audio context + track loading/caching
      audio/synth.js         built-in demo track + chart music renderer
      net/client.js          WebSocket client
      input/keyboard.js      raw key capture
      tracks.js              built-in track list
      config.js              tick constants for rendering
      tools/anchors.js       anchor tool logic

tracks/
  charts/                    playable chart JSON (server-side only)
  music/                     synthesized score JSON (server-side only)

tests/
  Python unit tests (46)

ChartMaker/
  server.py                  standalone FastAPI backend
  requirements.txt           ChartMaker-only dependencies
  start.bat                  Windows wrapper for `python start.py chartmaker`
  static/
    index.html               chart editor UI
    style.css
    app.js                   editor logic + backend API calls
    clock.js                 audio master clock
    synth.js                 Web Audio synth for music_file / demo preview

dl_model/
  checkpoints/
    yolo_hand.pt             YOLOv8n single-class hand detector
  model/structure/
    hand_detector.py         detector structure, returns RawHand
  model/scripts/
    data_loader.py           data.yaml parsing + image/label pairing + BatchGenerator
    train.py                 Trainer: train / test / save / load_checkpoint
  datasets/
    online_datasets.py       thin dataset CLI / import entry point
    scripts/                 download / prepare / build / preview commands + source adapters
    hand_boxes_clear/        dataset directory and figures

DevTools/                    local-only (gitignored) capture / annotation / evaluation scripts
  README.md                  capture / annotate / evaluate / demo workflow
  capture.py                 split-screen camera capture
  annotate_hands.py          manual hand-box annotation
  evaluate_yolo.py           detector evaluation
  demo.py                    motion demo renderer
```

### Development Notes

- Run the test suite before changing judgment, timing, or chart validation.
- Chart files live on the server; the browser only receives the validated display payload.
- `GestureSource` processes camera frames into tracked hand state and downward-motion tap/hold events; the browser camera layer sends `frame` messages through the same WebSocket.
- Static assets are served with `Cache-Control: no-store` during development so ES modules reload immediately.

### Roadmap

Keyboard Game is the reference implementation. The Gesture Sensing Game direction shares the same core:

1. Browser camera capture + bottom-right feed. **Done.**
2. Frames over the same WebSocket with `audioMs` at capture. **Done.**
3. `GestureSource` frame decode + hand detection. **Done.**
4. Tracked boxes and trails rendered in the front-end. **Done.**
5. Downward motion → tap / hold; `GameModel` and `GameView` unchanged. **Done.**
6. Remaining: per-user calibration, latency offset, and broader pose robustness.

## Acknowledgement of AI Usage

With DeepSeek-V4.1-Flash-1017 (LLM) working in Opencode (agent), this project is built, based on another of my public repository (Bamder/pytorch-inference-example).

The architecture Model - Presenter - SerializationView - RenderingView was personally designed by me.

To be more distinct, AI was used as an implementation and documentation assistant, not as the author of the architecture. And I made the core design decisions for the game rules, input abstraction, scoring/Hold model, and final integration.

Model training, dataset search, and format adaptation were assisted by AI tools; the main model-training framework is based on my hand-written example repository (`Bamder/pytorch-inference-example`).

This README was drafted by AI and revised under my guidance.
