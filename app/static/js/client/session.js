import { CameraCapture } from "../infra/camera/capture.js";

/**
 * Thin-client session: the single place that holds client state, handles server
 * messages, drives the render/sync loops, and owns the camera adapter.
 * Judgment, scoring, and chart rules stay authoritative on the Python side.
 */
export class GameSession {
  constructor({
    defaultChartPath,
    socket,
    tracks,
    stage,
    hud,
    cameraView,
    video,
    covers,
    debug,
    captureFps,
    isCountdownRunning,
    getClock,
    onFinished,
  }) {
    this.socket = socket;
    this.tracks = tracks;
    this.stage = stage;
    this.hud = hud;
    this.cameraView = cameraView;
    this.cameraCapture = new CameraCapture({ video, fps: captureFps });
    this.covers = covers;
    this.debug = debug;
    this.isCountdownRunning = isCountdownRunning;
    this.getClock = getClock;
    this.onFinished = onFinished;

    this.chart = null;
    this.currentChartPath = defaultChartPath;
    this.pendingChartPath = defaultChartPath;
    this.notes = [];
    this.noteById = new Map();
    this.input = { name: "", label: "", camera: false, visual: false };

    this.initialized = false;
    this.started = false;
    this.paused = false;
    this.resultShown = false;
    this.restarting = false;

    this.latestSnapshot = null;
    this.lastSyncAt = 0;
    this.lastSnapshotAt = 0;

    this.syncTimer = 0;
    this.frameHandle = 0;
  }

  // ---------- server messages ----------

  handleInit(message) {
    this.setChart(message);
    this.syncActiveCover();

    this.hud.reset();
    this.stage.reset();
    this.hud.setStartState("ready");
    this.hud.setLoading("");
  }

  handleSnapshot(snapshot) {
    if (!snapshot) return;
    // Ignore stale snapshots while the restart countdown shows a clean chart.
    if (this.isCountdownRunning()) return;

    this.latestSnapshot = snapshot;
    this.lastSnapshotAt = performance.now();
    this.applySnapshot(snapshot);

    for (const event of snapshot.events ?? []) {
      this.handleJudgeEvent(event);
    }

    this.hud.update(snapshot);

    if (snapshot.finished && this.started) {
      this.onFinished?.(snapshot);
    }
  }

  handleVision(message) {
    if (window.__gestureDebug) {
      window.__gestureDebug.vision += 1;
      if ((message.inputs ?? []).length) {
        window.__gestureDebug.lastInputs = message.inputs;
        window.__gestureDebug.lastInputAt = performance.now();
      }
    }
    if (message.snapshot) this.handleSnapshot(message.snapshot);
    for (const input of message.inputs ?? []) {
      if (input.kind === "tap" || (input.kind === "hold" && input.active)) {
        this.stage.flashLane(input.lane);
      }
    }
    this.cameraView.updateStatus(message.inputs ?? []);
    this.cameraView.render(message.vision);
  }

  // ---------- chart and note mirror ----------

  setChart(message) {
    this.chart = message.chart;
    this.currentChartPath = message.chartPath || this.pendingChartPath;
    this.input = message.input ?? {
      name: message.mode,
      label: message.mode,
      camera: message.mode === "gesture",
      visual: message.mode === "gesture",
    };
    this.initialized = true;
    this.rebuildNotes();
  }

  rebuildNotes() {
    this.notes = (this.chart?.notes ?? []).map((note) => ({
      id: note.id,
      lane: note.lane,
      type: note.type,
      timeMs: note.start_ms,
      endMs: note.end_ms,
      state: "pending",
      grade: null,
      headGrade: null,
      tailGrade: null,
      deltaTicks: null,
      broken: false,
      doneTick: null,
    }));
    this.noteById = new Map(this.notes.map((note) => [note.id, note]));
  }

  applySnapshot(snapshot) {
    if (!snapshot) return;
    for (const state of snapshot.notes ?? []) {
      const note = this.noteById.get(state.id);
      if (!note) continue;
      note.state = state.state;
      note.grade = state.grade;
      note.headGrade = state.headGrade;
      note.tailGrade = state.tailGrade;
      note.deltaTicks = state.deltaTicks;
      note.broken = state.broken;
      note.doneTick = state.doneTick;
    }
  }

  // ---------- session state ----------

  markStarted() {
    this.started = true;
    this.paused = false;
    this.resultShown = false;
  }

  markPaused() {
    this.paused = true;
  }

  markResumed() {
    this.paused = false;
  }

  markFinished() {
    this.started = false;
    this.paused = false;
    this.resultShown = true;
  }

  beginRestart() {
    if (this.restarting) return false;
    this.restarting = true;
    return true;
  }

  endRestart() {
    this.restarting = false;
  }

  resetForReplay() {
    this.started = false;
    this.paused = false;
    this.resultShown = false;
  }

  beginChartLoad(track) {
    this.initialized = false;
    this.pendingChartPath = track.chart;
  }

  markDisconnected() {
    this.started = false;
    this.paused = false;
  }

  // ---------- sync and render loops ----------

  startSync() {
    this.stopSync();
    this.syncTimer = window.setInterval(() => {
      const clock = this.getClock();
      if (this.paused || !this.started || !clock) return;
      this.lastSyncAt = performance.now();
      this.socket.send({ type: "sync", audioMs: clock.songMs() });
    }, 50);
  }

  stopSync() {
    if (!this.syncTimer) return;
    window.clearInterval(this.syncTimer);
    this.syncTimer = 0;
  }

  startFrames() {
    this.stopFrames();
    this.frameHandle = requestAnimationFrame((now) => this.frame(now));
  }

  stopFrames() {
    if (!this.frameHandle) return;
    cancelAnimationFrame(this.frameHandle);
    this.frameHandle = 0;
  }

  stopLoops() {
    this.stopSync();
    this.stopFrames();
  }

  frame(now) {
    this.frameHandle = 0;
    if (this.paused) return;
    if (!this.started && !this.isCountdownRunning()) return;

    const audioMs = this.getClock()?.songMs() ?? 0;
    this.stage.render({ songMs: audioMs, notes: this.notes, nowMs: now });
    this.debug?.update(audioMs, now);

    this.frameHandle = requestAnimationFrame((next) => this.frame(next));
  }

  // ---------- camera ----------

  async startCamera() {
    await this.cameraCapture.start((frame) => this.sendCameraFrame(frame));
    this.cameraView.showStream(this.cameraCapture.aspectRatio, {
      mirrored: this.cameraCapture.mirror,
    });
  }

  stopCamera() {
    this.cameraCapture.stop();
    this.cameraView.hide();
  }

  async sendCameraFrame(frame) {
    const clock = this.getClock();
    if (!this.started || this.paused || !clock) return;
    if (window.__gestureDebug) window.__gestureDebug.send += 1;

    const bytes = await frame.image.arrayBuffer();
    // Align the judgment clock with the video frame itself, not with the
    // (slightly later) JPEG-encode + WebSocket send moment.
    const captureDelay = Math.max(0, performance.now() - frame.timeMs);
    const audioMs = Math.max(0, clock.songMs() - captureDelay);
    const header = new TextEncoder().encode(JSON.stringify({
      audioMs,
      timeMs: frame.timeMs,
    }));
    const packet = new Uint8Array(4 + header.length + bytes.byteLength);
    new DataView(packet.buffer).setUint32(0, header.length, true);
    packet.set(header, 4);
    packet.set(new Uint8Array(bytes), 4 + header.length);
    this.socket.sendBinary(packet.buffer);
  }

  // ---------- presentation helpers ----------

  syncActiveCover() {
    if (!this.chart) return;
    let matchedIndex = this.tracks.findIndex(
      (track) => track.chart === this.currentChartPath,
    );
    if (matchedIndex < 0) {
      matchedIndex = this.tracks.findIndex(
        (track) => this.chart.title?.startsWith(track.title),
      );
    }
    if (matchedIndex >= 0 && !this.started) {
      this.covers.setActive(matchedIndex);
    }
  }

  handleJudgeEvent(event) {
    const isTail = event.kind === "tail";
    let label;
    let tone;

    if (isTail) {
      const complete = event.grade === "Complete";
      label = complete ? "Hold Complete" : "Hold Broken";
      tone = complete ? "hold" : "break";
    } else if (event.grade === "EP") {
      label = "Extremely Perfect";
      tone = "ep";
    } else {
      label = event.grade ?? "Miss";
      tone = String(label).toLowerCase();
    }

    this.hud.showJudge(label, tone);

    if (event.kind === "miss") return;

    if (isTail) {
      this.stage.addHit(event.grade === "Complete" ? "HOLD" : "BREAK", event.lane, 0);
    } else {
      this.stage.addHit(event.grade, event.lane, event.deltaTicks ?? 0);
    }
  }
}
