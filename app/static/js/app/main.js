import { GameSocket } from "../net/client.js";
import { KeyboardInput } from "../input/keyboard.js";
import { SongClock } from "../audio/clock.js";
import { createChartTrack } from "../audio/synth.js";
import { Stage } from "../view/stage.js";

import { els } from "../view/dom.js";
import { TRACKS } from "../tracks.js";
import { createHud } from "../view/hud.js";
import { createCoverFan } from "../view/covers.js";
import { createCountdown } from "../view/countdown.js";
import { createDebug } from "../view/debug.js";
import { createTrackLoader } from "../audio/track.js";
import { CameraView } from "../view/camera.js";
import { createSettings } from "../view/settings.js";

import { GameSession } from "../client/session.js";

const COUNTDOWN_SECONDS = 3;

const params = new URLSearchParams(window.location.search);
const mode = params.get("mode") || "keyboard";
const requestedChart = params.get("chart") || "charts/canon-in-c.json";
const requestedFps = Number(params.get("fps")) || undefined;

let socket = null;
let session = null;
let clock = null;
let selectTimer = 0;

const stage = new Stage(els.canvas);
const keyboard = new KeyboardInput(sendKey);
const hud = createHud(els);
const trackLoader = createTrackLoader(createChartTrack);
const countdown = createCountdown({
  overlay: els.countdownOverlay,
  number: els.countdownNumber,
});
const cameraView = new CameraView({
  dock: els.cameraDock,
  card: els.cameraCard,
  video: els.cameraVideo,
  canvas: els.cameraOverlay,
  badge: els.cameraBadge,
  upperState: els.cameraUpperState,
  lowerState: els.cameraLowerState,
});
let cameraMode = mode === "gesture";
if (cameraMode) {
  document.body.classList.add("gesture-mode");
}
if (params.get("debug") === "1") {
  window.__gestureDebug = { capture: 0, send: 0, vision: 0 };
}

const covers = createCoverFan({
  elements: els,
  tracks: TRACKS,
  isBusy: () => Boolean(session?.started) || countdown.running,
  canSelect: () => Boolean(socket?.ready),
  onStart: startGame,
  onSelect: selectCover,
});

const settings = createSettings({
  elements: els,
  mode,
  onApply: applyMode,
});

const debug = createDebug({
  element: els.debug,
  getStatus: () => ({
    mode,
    socketReady: Boolean(socket?.ready),
    snapshot: session?.latestSnapshot ?? null,
    lastSyncAt: session?.lastSyncAt ?? 0,
    lastSnapshotAt: session?.lastSnapshotAt ?? 0,
  }),
});

socket = new GameSocket(buildSocketUrl(), {
  onInit: (message) => {
    session.handleInit(message);
    syncInputMode();
  },
  onSnapshot: (snapshot) => session.handleSnapshot(snapshot),
  onVision: (message) => session.handleVision(message),
  onError: handleSocketError,
  onClose: handleSocketClose,
});

session = new GameSession({
  defaultChartPath: requestedChart,
  socket,
  tracks: TRACKS,
  stage,
  hud,
  cameraView,
  video: els.cameraVideo,
  covers,
  debug,
  captureFps: requestedFps,
  isCountdownRunning: () => countdown.running,
  getClock: () => clock,
  onFinished: (snapshot) => finishGame(snapshot),
});

keyboard.setEnabled(false);
stage.reset();
hud.reset();
covers.render(false);
hud.setStartState("loading");
hud.setLoading("Connecting to server...");
socket.connect();

els.startButton.addEventListener("click", startGame);
els.resume.addEventListener("click", resumeGame);
els.pauseRestart.addEventListener("click", restart);
els.resultRestart.addEventListener("click", restart);
els.pauseExit.addEventListener("click", exitToSelection);
els.resultExit.addEventListener("click", exitToSelection);

window.addEventListener("keydown", (event) => {
  if (event.repeat) return;

  if (!els.settingsOverlay.hidden) {
    if (event.code === "Escape") {
      event.preventDefault();
      settings.close();
    }
    return;
  }

  if (event.code === "KeyD") {
    els.debug.hidden = !els.debug.hidden;
    return;
  }

  if (event.code === "ArrowLeft" || event.code === "ArrowRight") {
    if (session.started) return;
    event.preventDefault();
    covers.rotate(event.code === "ArrowRight" ? 1 : -1);
    return;
  }

  if (event.code === "Escape" || event.code === "KeyP") {
    if (!session.started) return;
    event.preventDefault();
    if (session.paused) resumeGame();
    else pauseGame(false);
  }
});

document.addEventListener("visibilitychange", () => {
  if (document.hidden && session.started && !session.paused) {
    pauseGame(true, "Tab hidden; paused automatically.");
  }
});

function buildSocketUrl() {
  const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
  const query = new URLSearchParams({
    mode,
    chart: requestedChart,
  });
  return `${protocol}//${window.location.host}/ws/game?${query.toString()}`;
}

function syncInputMode() {
  cameraMode = Boolean(session.input.camera);
  document.body.classList.toggle("gesture-mode", cameraMode);
}

async function startCamera() {
  if (!cameraMode) return true;
  try {
    await session.startCamera();
    return true;
  } catch (error) {
    session.stopCamera();
    showStartError(`Camera unavailable: ${error.message}`);
    return false;
  }
}

async function startGame() {
  if (!session.initialized || !session.chart || session.started || els.startButton.disabled) return;

  hud.setStartState("loading");
  hud.setLoading(cameraMode ? "Starting camera..." : "Loading audio...");

  const contextPromise = trackLoader.ensureContext();
  if (!(await startCamera())) return;

  hud.setLoading("Loading audio...");

  try {
    const context = await contextPromise;

    if (!context.__rhythmHooked) {
      context.__rhythmHooked = true;
      context.addEventListener("statechange", () => {
        if (session.started && !session.paused && context.state !== "running") {
          pauseGame(true, "Audio output interrupted; paused automatically.");
        }
      });
    }

    const buffer = await trackLoader.load(session.chart, session.currentChartPath);

    clock = new SongClock(context);
    clock.setBuffer(buffer);

    session.rebuildNotes();
    session.latestSnapshot = null;
    session.lastSyncAt = 0;
    session.lastSnapshotAt = 0;
    session.markStarted();

    stage.reset();
    hud.reset();
    hud.hideStart();
    hud.hidePause();
    hud.hideResults();

    keyboard.setEnabled(!cameraMode);
    clock.start(0, 0.08);
    socket.send({ type: "start", audioMs: 0 });

    session.startSync();
    session.startFrames();
    hud.setStartState("ready");
    hud.setLoading("");
  } catch (error) {
    session.stopCamera();
    console.error(error);
    hud.setLoading(`Start failed: ${error.message}`, true);
    hud.setStartState("ready");
  }
}

function sendKey({ code, down }) {
  if (!session.started || session.paused || !clock) return;

  // Lane flash follows the key press, whether or not it hits a note.
  if (down) {
    const lane = keyboard.laneFor(code);
    if (lane) stage.flashLane(lane);
  }

  socket.send({
    type: "key",
    code,
    down,
    audioMs: clock.songMs(),
  });
}

function pauseGame(auto, message = "") {
  if (!session.started || session.paused) return;

  const audioMs = clock.songMs();

  keyboard.releaseAll();
  keyboard.setEnabled(false);

  session.markPaused();
  session.stopSync();
  clock.pause();
  socket.send({ type: "pause", audioMs });

  hud.showPause(auto, message);
}

function resumeGame() {
  if (!session.started || !session.paused) return;

  const fromMs = clock.pausedMs;

  session.markResumed();
  hud.hidePause();

  socket.send({ type: "resume", audioMs: fromMs });
  keyboard.setEnabled(!cameraMode);
  clock.start(fromMs, 0.08);

  session.startSync();
  session.startFrames();
}

function finishGame(snapshot) {
  if (session.resultShown) return;

  session.markFinished();
  session.stopLoops();

  keyboard.releaseAll();
  keyboard.setEnabled(false);
  clock.pause();
  session.stopCamera();

  hud.showResults(snapshot);
}

function selectCover(index, track) {
  if (!track) return;

  if (track.chart === session.currentChartPath) {
    hud.setLoading("");
    return;
  }

  hud.setStartState("loading");
  session.beginChartLoad(track);
  hud.setLoading("Loading...");

  window.clearTimeout(selectTimer);
  selectTimer = window.setTimeout(() => {
    socket.send({ type: "load", chart: track.chart });
  }, 80);
}

function handleSocketError(message) {
  session.stopCamera();
  const text = message?.message || "Server error";
  if (session.started && !session.paused) {
    pauseGame(true, text);
  } else {
    showStartError(text);
  }
}

function applyMode(next) {
  if (next === mode) {
    settings.close();
    return;
  }
  const url = new URL(window.location.href);
  url.searchParams.set("mode", next);
  window.location.assign(url.toString());
}

function handleSocketClose() {
  session.stopCamera();
  if (session.started && !session.paused) {
    pauseGame(true, "Connection lost. Please refresh the page.");
  } else {
    showStartError("Connection lost. Please refresh the page.");
  }
}

function showStartError(text) {
  countdown.stop();
  session.markDisconnected();
  hud.hidePause();
  hud.hideResults();
  hud.showError(text);
}

async function restart() {
  if (!session.chart || !session.beginRestart() || countdown.running) {
    session.endRestart();
    return;
  }

  countdown.stop();
  session.stopLoops();

  const contextPromise = trackLoader.ensureContext();
  if (!(await startCamera())) {
    session.endRestart();
    return;
  }

  keyboard.releaseAll();
  keyboard.setEnabled(false);
  clock?.pause();

  session.resetForReplay();

  hud.hidePause();
  hud.hideResults();

  try {
    const context = await contextPromise;
    const buffer = await trackLoader.load(session.chart, session.currentChartPath);

    clock = new SongClock(context);
    clock.setBuffer(buffer);
    clock.seek(0);

    session.rebuildNotes();
    session.latestSnapshot = null;
    session.lastSyncAt = 0;
    session.lastSnapshotAt = 0;

    stage.reset();
    hud.reset();

    // Render the chart frozen at 0 ms behind the countdown.
    session.startFrames();
    countdown.start(COUNTDOWN_SECONDS, beginPlayback);
  } catch (error) {
    session.stopCamera();
    console.error(error);
    showStartError(`Restart failed: ${error.message}`);
  } finally {
    session.endRestart();
  }
}

function beginPlayback() {
  if (!session.chart || !clock) return;

  session.markStarted();
  session.lastSyncAt = 0;
  session.lastSnapshotAt = 0;

  keyboard.setEnabled(!cameraMode);
  clock.start(0, 0.08);
  socket.send({ type: "restart", audioMs: 0 });

  session.startSync();
  session.startFrames();
}

function exitToSelection() {
  session.stopCamera();
  window.location.reload();
}
