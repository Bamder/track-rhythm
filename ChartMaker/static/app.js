import { SongClock } from "./clock.js";
import { createChartTrack } from "./synth.js";

const TICK_HZ = 20;
const TICK_MS = 1000 / TICK_HZ;
const MIN_SPACING_TICKS = 5;
const GREAT_TICKS = 2;
const MIN_HOLD_TICKS = 4;

const MIN_VISIBLE_BEATS = 4;
const MAX_VISIBLE_BEATS = 128;
const DEFAULT_VISIBLE_BEATS = 32;

const PAD_LEFT = 58;
const PAD_RIGHT = 18;
const RULER_H = 30;
const PAD_BOTTOM = 14;
const WAVE_GAP = 10;
const WAVE_H = 64;
const WAVEFORM_RATE = 100;

const canvas = document.getElementById("editor");
const ctx = canvas.getContext("2d");

const titleInput = document.getElementById("title");
const audioFileInput = document.getElementById("audio-file");
const audioNameEl = document.getElementById("audio-name");
const audioPathInput = document.getElementById("audio-path");
const timingModeSelect = document.getElementById("timing-mode");
const anchorPanel = document.getElementById("anchor-panel");
const anchorListEl = document.getElementById("anchor-list");
const anchorStatusEl = document.getElementById("anchor-status");
const addAnchorButton = document.getElementById("add-anchor");
const fillAnchorsButton = document.getElementById("fill-anchors");
const bpmInput = document.getElementById("bpm");
const beatsInput = document.getElementById("beats");
const introInput = document.getElementById("intro");
const durationInput = document.getElementById("duration");
const musicFileInput = document.getElementById("music-file");
const musicJsonFileInput = document.getElementById("music-json-file");
const musicJsonNameEl = document.getElementById("music-json-name");
const chartFileInput = document.getElementById("chart-file");
const chartNameEl = document.getElementById("chart-name");
const statusEl = document.getElementById("status");
const openDialog = document.getElementById("open-dialog");
const openDialogCloseButton = document.getElementById("open-dialog-close");
const openDialogCancelButton = document.getElementById("open-dialog-cancel");
const mediaDialog = document.getElementById("media-dialog");
const mediaDialogCloseButton = document.getElementById("media-dialog-close");
const mediaDialogDoneButton = document.getElementById("media-dialog-done");
const selectedChartEl = document.getElementById("selected-chart");
const selectedMusicEl = document.getElementById("selected-music");
const audioSourceFields = document.getElementById("audio-source-fields");
const scoreSourceFields = document.getElementById("score-source-fields");
const noSourceHint = document.getElementById("no-source-hint");
const musicSourceRadios = [...document.querySelectorAll("input[name='music-source']")];
const appBody = document.getElementById("app-body");
const sidebarToggleButton = document.getElementById("sidebar-toggle");
const sidebarTabs = [...document.querySelectorAll("[data-sidebar-target]")];
const sidebarPanels = [...document.querySelectorAll("[data-sidebar-panel]")];
const menuItems = [...document.querySelectorAll("[data-menu]")];
const serverStateEl = document.getElementById("server-state");
const chartSelect = document.getElementById("chart-select");
const chartMetaEl = document.getElementById("chart-meta");
const openChartButton = document.getElementById("open-chart");
const refreshChartsButton = document.getElementById("refresh-charts");
const saveNameInput = document.getElementById("save-name");
const saveChartButton = document.getElementById("save-chart");
const audioOptionsEl = document.getElementById("audio-options");
const musicOptionsEl = document.getElementById("music-options");

const playButton = document.getElementById("play");
const stopButton = document.getElementById("stop");
const toolSelect = document.getElementById("tool");
const snapSelect = document.getElementById("snap");
const zoomInButton = document.getElementById("zoom-in");
const zoomOutButton = document.getElementById("zoom-out");
const undoButton = document.getElementById("undo");
const clearButton = document.getElementById("clear");
const clockEl = document.getElementById("clock");
const previewNameEl = document.getElementById("preview-name");
const seekBarEl = document.getElementById("seekbar");
const seekFillEl = document.getElementById("seek-fill");
const seekHandleEl = document.getElementById("seek-handle");
const tapBpmButton = document.getElementById("tap-bpm");
const tapCountEl = document.getElementById("tap-count");
const tapHintEl = document.getElementById("tap-hint");
const offsetDisplayEl = document.getElementById("offset-display");
const offsetMinus10Button = document.getElementById("offset-minus-10");
const offsetMinus1Button = document.getElementById("offset-minus-1");
const offsetPlus1Button = document.getElementById("offset-plus-1");
const offsetPlus10Button = document.getElementById("offset-plus-10");
const loopEnabledInput = document.getElementById("loop-enabled");
const loopStartInput = document.getElementById("loop-start");
const loopEndInput = document.getElementById("loop-end");
const setLoopStartButton = document.getElementById("set-loop-start");
const setLoopEndButton = document.getElementById("set-loop-end");
const clearLoopButton = document.getElementById("clear-loop");

const noteListEl = document.getElementById("note-list");
const noteCountEl = document.getElementById("note-count");
const noteEmptyEl = document.getElementById("note-empty");
const validationEl = document.getElementById("validation");
const outputEl = document.getElementById("output");
const downloadButton = document.getElementById("download");
const copyButton = document.getElementById("copy");

const COLORS = {
  up: cssVar("--up", "#3e6ff4"),
  down: cssVar("--down", "#ef6a5b"),
  ink: cssVar("--ink", "#2a2620"),
  inkSoft: cssVar("--ink-soft", "#6f6659"),
  muted: cssVar("--muted", "#9c9282"),
  line: cssVar("--line", "rgba(42, 38, 32, 0.16)"),
  hair: cssVar("--hair", "rgba(42, 38, 32, 0.08)"),
  paper: cssVar("--paper-hi", "#fffefb"),
};

let notes = [];
let anchors = [];
let selected = -1;
let viewStartBeat = 0;
let visibleBeats = DEFAULT_VISIBLE_BEATS;
let undoStack = [];
let hover = null;
let drag = null;
let inlineMusic = null;

let serverCharts = [];
let currentChartName = "";
let existingAudioPaths = new Set();

let audioContext = null;
let audioBuffer = null;
let clock = null;

let silentBaseMs = 0;
let silentStartAt = 0;
let silentPlaying = false;

let playbackKind = "none"; // "audio" | "music" | "demo" | "none"
let playbackSource = "";
let playbackSignature = "";
let preparingPlayback = false;
const musicScoreCache = new Map();

let waveformPeaks = null;
let scrubbing = false;
let scrubWasPlaying = false;

let waveScrubbing = false;
let waveScrubWasPlaying = false;

let tapTimes = [];
let tapResetTimer = 0;

let canvasWidth = 0;
let canvasHeight = 0;

/* ----------------------------- settings ----------------------------- */

function cssVar(name, fallback) {
  const value = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  return value || fallback;
}

function clamp(value, min, max) {
  return Math.min(max, Math.max(min, value));
}

function cleanBeat(value) {
  return Math.round(value * 1000) / 1000;
}

function getBpm() {
  const value = Number(bpmInput.value);
  return Number.isFinite(value) && value > 0 ? value : 120;
}

function getBeatsPerBar() {
  const value = Number(beatsInput.value);
  return Number.isFinite(value) && value >= 1 ? Math.floor(value) : 4;
}

function getIntroMs() {
  const value = Number(introInput.value);
  return Number.isFinite(value) && value >= 0 ? value : 0;
}

function getDurationMs() {
  const value = Number(durationInput.value);
  return Number.isFinite(value) && value > 0 ? value * 1000 : 60000;
}

function beatMs() {
  return 60000 / getBpm();
}

function ticksPerBeat() {
  return 60000 / getBpm() / TICK_MS;
}

function timingMode() {
  return timingModeSelect.value === "anchored" ? "anchored" : "grid";
}

function ticksPerBar() {
  return Math.max(1, Math.round(ticksPerBeat() * getBeatsPerBar()));
}

function normalizeAnchors() {
  anchors = anchors.filter((anchor) => {
    anchor.bar = Math.max(0, Math.floor(Number(anchor.bar) || 0));
    anchor.audioMs = Number(anchor.audioMs) || 0;
    return Number.isFinite(anchor.audioMs);
  });
  anchors.sort((a, b) => a.bar - b.bar);
  return anchors;
}

function anchorCoverageMs() {
  return timingMode() === "anchored" && anchors.length
    ? anchors[anchors.length - 1].audioMs
    : 0;
}

function durationBeats() {
  return Math.max(1, msToBeat(getDurationMs()));
}

function beatToMs(beat) {
  if (timingMode() !== "anchored" || anchors.length < 2) {
    return getIntroMs() + beat * beatMs();
  }

  const ticksBar = ticksPerBar();
  const tick = beat * ticksPerBeat();
  let index = 0;

  for (let i = 0; i < anchors.length - 1; i += 1) {
    const startTick = anchors[i].bar * ticksBar;
    const endTick = anchors[i + 1].bar * ticksBar;
    index = i;
    if (tick >= startTick && tick <= endTick) break;
  }

  const a = anchors[index];
  const b = anchors[index + 1];
  if (!b) return a.audioMs;

  const startTick = a.bar * ticksBar;
  const endTick = b.bar * ticksBar;
  if (endTick === startTick) return a.audioMs;

  const ratio = (tick - startTick) / (endTick - startTick);
  return a.audioMs + ratio * (b.audioMs - a.audioMs);
}

function msToBeat(ms) {
  if (timingMode() !== "anchored" || anchors.length < 2) {
    return (ms - getIntroMs()) / beatMs();
  }

  let index = 0;
  for (let i = 0; i < anchors.length - 1; i += 1) {
    const startMs = anchors[i].audioMs;
    const endMs = anchors[i + 1].audioMs;
    index = i;
    if (ms >= startMs && ms <= endMs) break;
  }

  const a = anchors[index];
  const b = anchors[index + 1];
  const ticksBar = ticksPerBar();
  if (!b || b.audioMs === a.audioMs) {
    return (a.bar * ticksBar) / ticksPerBeat();
  }

  const ratio = (ms - a.audioMs) / (b.audioMs - a.audioMs);
  const tick = a.bar * ticksBar + ratio * (b.bar - a.bar) * ticksBar;
  return tick / ticksPerBeat();
}

function maxViewStart() {
  return Math.max(0, durationBeats() - visibleBeats);
}

function clampView() {
  viewStartBeat = clamp(viewStartBeat, 0, maxViewStart());
}

function snapStep() {
  return 1 / Number(snapSelect.value || 4);
}

function snapBeat(value) {
  const step = snapStep();
  return cleanBeat(Math.round(value / step) * step);
}

/* ------------------------------- clock ------------------------------ */

function isPlaying() {
  if (audioBuffer && clock) return clock.playing;
  return silentPlaying;
}

function currentMs() {
  if (audioBuffer && clock) return clock.songMs();
  if (silentPlaying) {
    return Math.min(getDurationMs(), silentBaseMs + performance.now() - silentStartAt);
  }
  return silentBaseMs;
}

async function ensureAudioContext() {
  if (!audioContext) {
    const Context = window.AudioContext || window.webkitAudioContext;
    if (!Context) throw new Error("This browser does not support Web Audio.");
    audioContext = new Context();
  }

  if (audioContext.state === "suspended") {
    // Auto-loading a chart may happen outside a trusted gesture. Do not let a
    // pending resume() block synthesis; the Play button can resume again.
    await Promise.race([
      audioContext.resume().catch(() => {}),
      new Promise((resolve) => window.setTimeout(resolve, 400)),
    ]);
  }
  return audioContext;
}

function startPlaybackAt(ms) {
  const target = clamp(ms, 0, getDurationMs());
  if (audioBuffer && clock) {
    clock.start(target, 0.06);
  } else {
    silentBaseMs = target;
    silentStartAt = performance.now();
    silentPlaying = true;
  }
  updateTransport();
}

function pausePlayback() {
  if (!isPlaying()) return;
  if (audioBuffer && clock) {
    clock.pause();
    silentBaseMs = clock.pausedMs;
  } else {
    silentBaseMs = currentMs();
    silentPlaying = false;
  }
  updateTransport();
}

async function togglePlayback() {
  if (isPlaying()) {
    pausePlayback();
    return;
  }
  if (preparingPlayback) return;

  preparingPlayback = true;
  try {
    const ready = await ensurePlaybackReady();
    if (!ready || !audioBuffer) return;

    if (currentMs() >= getDurationMs() - 10) {
      silentBaseMs = 0;
      if (clock) clock.seek(0);
    }

    const context = await ensureAudioContext();
    if (context.state !== "running") {
      setStatus("Audio is suspended by the browser. Click Play again to enable sound.", true);
      return;
    }

    const loop = loopRange();
    if (loop && (currentMs() < loop.startMs || currentMs() >= loop.endMs)) {
      setPlaybackPosition(loop.startMs);
    }

    startPlaybackAt(currentMs());
    viewStartBeat = clamp(msToBeat(currentMs()) - visibleBeats * 0.2, 0, maxViewStart());
  } catch (error) {
    console.error(error);
    setStatus(`Playback failed: ${error.message}`, true);
  } finally {
    preparingPlayback = false;
  }
}

function stopPlayback() {
  pausePlayback();
  silentBaseMs = 0;
  if (clock) clock.seek(0);
  viewStartBeat = 0;
  updateTransport();
  draw();
}

function seekMs(ms) {
  const wasPlaying = isPlaying();
  pausePlayback();
  const target = clamp(ms, 0, getDurationMs());
  silentBaseMs = target;
  if (clock) clock.seek(target);
  if (wasPlaying) startPlaybackAt(target);
  draw();
}

function updateTransport() {
  playButton.textContent = isPlaying() ? "Pause" : "Play";
  playButton.setAttribute("aria-pressed", isPlaying() ? "true" : "false");
}

function setPlaybackPosition(ms) {
  silentBaseMs = clamp(ms, 0, getDurationMs());
  if (clock) clock.seek(silentBaseMs);
  draw();
  updateSeekbar();
}

function updateSeekbar() {
  const duration = Math.max(1, getDurationMs());
  const ms = clamp(currentMs(), 0, duration);
  const percent = (ms / duration) * 100;
  seekFillEl.style.width = `${percent}%`;
  seekHandleEl.style.left = `${percent}%`;
  seekBarEl.setAttribute("aria-valuemin", "0");
  seekBarEl.setAttribute("aria-valuemax", String(Math.round(duration)));
  seekBarEl.setAttribute("aria-valuenow", String(Math.round(ms)));
  seekBarEl.setAttribute(
    "aria-valuetext",
    `${(ms / 1000).toFixed(3)}s / ${(duration / 1000).toFixed(3)}s`,
  );
}

function seekFromPointer(event) {
  const rect = seekBarEl.getBoundingClientRect();
  if (!rect.width) return;
  const ratio = clamp((event.clientX - rect.left) / rect.width, 0, 1);
  setPlaybackPosition(ratio * getDurationMs());
}

function beginScrub(event) {
  if (event.button !== undefined && event.button !== 0) return;
  scrubWasPlaying = isPlaying();
  if (scrubWasPlaying) pausePlayback();
  scrubbing = true;
  seekBarEl.setPointerCapture?.(event.pointerId);
  seekFromPointer(event);
  event.preventDefault();
}

function moveScrub(event) {
  if (!scrubbing) return;
  seekFromPointer(event);
}

function endScrub(event) {
  if (!scrubbing) return;
  scrubbing = false;
  seekBarEl.releasePointerCapture?.(event.pointerId);
  if (scrubWasPlaying) {
    startPlaybackAt(currentMs());
  }
  scrubWasPlaying = false;
  updateSeekbar();
}

function updateOffsetDisplay() {
  if (timingMode() === "anchored") {
    offsetDisplayEl.textContent = "per anchor";
    return;
  }
  const value = Math.round(Number(introInput.value) || 0);
  offsetDisplayEl.textContent = `${value} ms`;
}

function nudgeOffset(delta) {
  if (timingMode() === "anchored") {
    setStatus("In anchored mode, edit the anchor rows instead of the global offset.", true);
    return;
  }
  const current = Number(introInput.value) || 0;
  introInput.value = String(Math.max(0, Math.round(current + delta)));
  introInput.dispatchEvent(new Event("input", { bubbles: true }));
  updateOffsetDisplay();
}

function updateTimingModeUI() {
  const anchored = timingMode() === "anchored";
  anchorPanel.hidden = !anchored;
  introInput.disabled = anchored;

  for (const button of [
    offsetMinus10Button,
    offsetMinus1Button,
    offsetPlus1Button,
    offsetPlus10Button,
  ]) {
    button.disabled = anchored;
  }

  updateOffsetDisplay();
  renderAnchors();
}

function ensureMinimumAnchors() {
  if (anchors.length >= 2) return;

  const barMs = ticksPerBar() * TICK_MS;
  const base = anchors[0] || { bar: 0, audioMs: Math.round(getIntroMs()) };
  if (base.bar === 0) {
    anchors.push({ bar: 1, audioMs: base.audioMs + barMs });
  } else {
    anchors.push({
      bar: 0,
      audioMs: Math.max(0, base.audioMs - base.bar * barMs),
    });
  }
  normalizeAnchors();
}

function fillAnchorsFromGrid(confirmReplace = true) {
  if (timingMode() !== "anchored") return;
  if (
    confirmReplace &&
    anchors.length &&
    !window.confirm("Replace all timing anchors with a per-bar grid?")
  ) {
    return;
  }

  const barMs = ticksPerBar() * TICK_MS;
  const first = anchors.length
    ? Math.round(anchors[0].audioMs)
    : Math.round(getIntroMs());
  const bars = Math.max(1, Math.ceil((getDurationMs() - first) / barMs));

  anchors = [];
  for (let bar = 0; bar <= bars; bar += 1) {
    anchors.push({ bar, audioMs: Math.round(first + bar * barMs) });
  }
  normalizeAnchors();
  renderAnchors();
  refresh();
  setStatus(`Filled ${anchors.length} timing anchors from the current grid.`);
}

function addAnchorAtPlayhead() {
  if (timingMode() !== "anchored") return;

  const audioMs = Math.max(0, Math.round(currentMs()));
  const beat = Math.max(0, msToBeat(audioMs));
  const bar = Math.max(0, Math.round(beat / getBeatsPerBar()));
  const existing = anchors.find((anchor) => anchor.bar === bar);

  if (existing) existing.audioMs = audioMs;
  else anchors.push({ bar, audioMs });

  normalizeAnchors();
  ensureMinimumAnchors();
  renderAnchors();
  refresh();
  setStatus(`Anchor bar ${bar} set to ${audioMs} ms.`);
}

function renderAnchors() {
  normalizeAnchors();
  anchorListEl.replaceChildren();

  let previous = null;
  for (const anchor of anchors) {
    const row = document.createElement("tr");
    const invalid = previous
      ? anchor.bar <= previous.bar || anchor.audioMs <= previous.audioMs
      : anchor.bar !== 0;
    if (invalid) row.classList.add("is-invalid");

    const barCell = document.createElement("td");
    const barInput = document.createElement("input");
    barInput.type = "number";
    barInput.min = "0";
    barInput.step = "1";
    barInput.value = String(anchor.bar);
    barInput.setAttribute("aria-label", "Anchor bar");
    barInput.addEventListener("change", () => {
      anchor.bar = Math.max(0, Math.floor(Number(barInput.value) || 0));
      normalizeAnchors();
      renderAnchors();
      refresh();
    });
    barCell.append(barInput);

    const audioCell = document.createElement("td");
    const audioInput = document.createElement("input");
    audioInput.type = "number";
    audioInput.step = "1";
    audioInput.value = String(Math.round(anchor.audioMs));
    audioInput.setAttribute("aria-label", "Anchor audio milliseconds");
    audioInput.addEventListener("change", () => {
      anchor.audioMs = Math.round(Number(audioInput.value) || 0);
      normalizeAnchors();
      renderAnchors();
      refresh();
    });
    audioCell.append(audioInput);

    const actionCell = document.createElement("td");
    actionCell.className = "cm-anchor-actions";

    const useButton = document.createElement("button");
    useButton.type = "button";
    useButton.textContent = "Set";
    useButton.title = "Set this anchor's audio time to the playhead";
    useButton.addEventListener("click", () => {
      anchor.audioMs = Math.max(0, Math.round(currentMs()));
      normalizeAnchors();
      renderAnchors();
      refresh();
      setStatus(`Anchor bar ${anchor.bar} set to ${Math.round(anchor.audioMs)} ms.`);
    });

    const deleteButton = document.createElement("button");
    deleteButton.type = "button";
    deleteButton.textContent = "×";
    deleteButton.setAttribute("aria-label", `Delete anchor at bar ${anchor.bar}`);
    deleteButton.addEventListener("click", () => {
      anchors = anchors.filter((item) => item !== anchor);
      normalizeAnchors();
      renderAnchors();
      refresh();
      setStatus("Anchor removed.");
    });

    actionCell.append(useButton, deleteButton);
    row.append(barCell, audioCell, actionCell);
    anchorListEl.append(row);
    previous = anchor;
  }

  const invalidCount = anchors.filter((anchor, index) => {
    if (index === 0) return anchor.bar !== 0;
    return (
      anchor.bar <= anchors[index - 1].bar ||
      anchor.audioMs <= anchors[index - 1].audioMs
    );
  }).length;

  anchorStatusEl.classList.toggle(
    "is-error",
    anchors.length < 2 || invalidCount > 0,
  );
  anchorStatusEl.textContent =
    anchors.length < 2
      ? "At least two anchors are required."
      : `${anchors.length} anchors` +
        (invalidCount ? " · fix the highlighted rows" : "");
}

function resetTapTempo() {
  tapTimes = [];
  window.clearTimeout(tapResetTimer);
  tapResetTimer = 0;
  tapCountEl.textContent = "0";
  tapHintEl.textContent = "Tap at least twice on the beat.";
}

function handleTapBpm() {
  const now = performance.now();
  if (tapTimes.length && now - tapTimes[tapTimes.length - 1] > 2500) {
    tapTimes = [];
  }
  tapTimes.push(now);

  window.clearTimeout(tapResetTimer);
  tapResetTimer = window.setTimeout(resetTapTempo, 3000);
  tapCountEl.textContent = String(tapTimes.length);

  if (tapTimes.length < 2) {
    tapHintEl.textContent = "Keep tapping on the beat...";
    return;
  }

  const intervals = [];
  for (let index = 1; index < tapTimes.length; index += 1) {
    intervals.push(tapTimes[index] - tapTimes[index - 1]);
  }
  const recent = intervals.slice(-8).sort((a, b) => a - b);
  const median = recent[Math.floor(recent.length / 2)];
  const bpm = 60000 / median;

  if (!Number.isFinite(bpm) || bpm < 20 || bpm > 400) {
    tapHintEl.textContent = "Tap interval is out of range.";
    return;
  }

  bpmInput.value = bpm.toFixed(2);
  bpmInput.dispatchEvent(new Event("input", { bubbles: true }));
  tapHintEl.textContent = `${tapTimes.length} taps · ${bpm.toFixed(2)} BPM`;
  setStatus(`BPM set from taps: ${bpm.toFixed(2)}.`);
}

function loopRange() {
  if (!loopEnabledInput.checked) return null;

  const startValue = Number(loopStartInput.value);
  const endValue = Number(loopEndInput.value);
  if (!Number.isFinite(startValue) || !Number.isFinite(endValue)) return null;

  const maximum = durationBeats();
  const startBeat = clamp(startValue, 0, maximum);
  const endBeat = clamp(endValue, 0, maximum);
  if (endBeat - startBeat < 0.0625) return null;

  return {
    startBeat,
    endBeat,
    startMs: beatToMs(startBeat),
    endMs: beatToMs(endBeat),
  };
}

function setLoopStartFromPlayhead() {
  let start = cleanBeat(clamp(msToBeat(currentMs()), 0, durationBeats()));
  let end = Number(loopEndInput.value);

  if (!Number.isFinite(end) || end <= start) {
    end = Math.min(durationBeats(), start + 4);
    if (end <= start) {
      start = Math.max(0, end - 4);
    }
  }

  loopStartInput.value = String(cleanBeat(start));
  loopEndInput.value = String(cleanBeat(end));
  loopEnabledInput.checked = true;
  draw();
  setStatus(`Loop A set to beat ${cleanBeat(start).toFixed(2)}.`);
}

function setLoopEndFromPlayhead() {
  let end = cleanBeat(clamp(msToBeat(currentMs()), 0, durationBeats()));
  let start = Number(loopStartInput.value);

  if (!Number.isFinite(start) || start >= end) {
    start = Math.max(0, end - 4);
    if (start >= end) {
      end = Math.min(durationBeats(), start + 4);
    }
  }

  loopStartInput.value = String(cleanBeat(start));
  loopEndInput.value = String(cleanBeat(end));
  loopEnabledInput.checked = true;
  draw();
  setStatus(`Loop B set to beat ${cleanBeat(end).toFixed(2)}.`);
}

function clearLoop() {
  loopEnabledInput.checked = false;
  loopStartInput.value = "0";
  loopEndInput.value = "4";
  draw();
  setStatus("Loop cleared.");
}

/* ------------------------------- audio ------------------------------ */

const AUDIO_EXTENSIONS = [".ogg", ".mp3", ".wav", ".m4a", ".flac", ".webm"];

function clearAudio() {
  pausePlayback();
  audioBuffer = null;
  clock = null;
  silentPlaying = false;
  silentBaseMs = 0;
  playbackKind = "none";
  playbackSource = "";
  playbackSignature = "";
  waveformPeaks = null;
  previewNameEl.textContent = "none";
  audioFileInput.value = "";
  audioNameEl.textContent = "No file selected";
  audioNameEl.classList.remove("has-file");
  draw();
}

function buildWaveform(buffer) {
  const channels = [];
  for (let channel = 0; channel < buffer.numberOfChannels; channel += 1) {
    channels.push(buffer.getChannelData(channel));
  }

  const bins = Math.max(1, Math.ceil(buffer.duration * WAVEFORM_RATE));
  const samplesPerBin = buffer.sampleRate / WAVEFORM_RATE;
  const peaks = new Float32Array(bins);
  let maximum = 0;

  for (let bin = 0; bin < bins; bin += 1) {
    const start = Math.floor(bin * samplesPerBin);
    const end = Math.min(buffer.length, Math.floor((bin + 1) * samplesPerBin));
    if (end <= start) continue;

    const step = Math.max(1, Math.floor((end - start) / 8));
    let peak = 0;
    for (const data of channels) {
      for (let index = start; index < end; index += step) {
        const value = Math.abs(data[index]);
        if (value > peak) peak = value;
      }
    }

    peaks[bin] = peak;
    if (peak > maximum) maximum = peak;
  }

  if (maximum > 0) {
    const gain = 1 / maximum;
    for (let bin = 0; bin < bins; bin += 1) peaks[bin] *= gain;
  }
  return peaks;
}

function installAudioBuffer(context, buffer, label) {
  pausePlayback();
  audioBuffer = buffer;
  waveformPeaks = buildWaveform(buffer);
  clock = new SongClock(context);
  clock.setBuffer(buffer);
  clock.seek(0);
  silentBaseMs = 0;
  previewNameEl.textContent = label;

  const lastBeat = notes.reduce((max, note) => Math.max(max, note.endBeat ?? note.beat), 0);
  const minimumDuration = Math.max(
    buffer.duration * 1000,
    getDurationMs(),
    beatToMs(lastBeat) + 4000,
    anchorCoverageMs(),
  );
  durationInput.value = (minimumDuration / 1000).toFixed(3);
  viewStartBeat = 0;
  clampView();
  updateTransport();
  refresh();
}

async function loadAudioUrl(path) {
  const clean = String(path || "").trim().replace(/^\/+/, "");
  if (!clean) return false;

  try {
    setStatus(`Loading ${clean}...`);
    const context = await ensureAudioContext();
    const url = `/${clean.split("/").map(encodeURIComponent).join("/")}`;
    const response = await fetch(url);
    if (!response.ok) throw new Error(`${response.status} ${response.statusText}`);
    const buffer = await context.decodeAudioData(await response.arrayBuffer());
    installAudioBuffer(context, buffer, clean.split("/").pop());
    playbackKind = "audio";
    playbackSource = clean;
    playbackSignature = "";
    setStatus(`Loaded ${clean}.`);
    return true;
  } catch (error) {
    console.error(error);
    clearAudio();
    setStatus(`Audio unavailable at ${clean}: ${error.message}`, true);
    return false;
  }
}

function safeAudioFilename(filename) {
  const dot = filename.lastIndexOf(".");
  const rawBase = dot >= 0 ? filename.slice(0, dot) : filename;
  const extension = dot >= 0 ? filename.slice(dot).toLowerCase() : "";
  const base =
    rawBase
      .replace(/[^A-Za-z0-9._-]+/g, "-")
      .replace(/^[^A-Za-z0-9]+/, "")
      .replace(/[-.]+$/, "") || "audio";
  return `${base}${extension}`;
}

function safeJsonFilename(filename) {
  const dot = filename.lastIndexOf(".");
  const rawBase = dot >= 0 ? filename.slice(0, dot) : filename;
  const base =
    rawBase
      .replace(/[^A-Za-z0-9._-]+/g, "-")
      .replace(/^[^A-Za-z0-9]+/, "")
      .replace(/[-.]+$/, "") || "score";
  return `${base}.json`;
}

async function uploadMusicJson() {
  const file = musicJsonFileInput.files?.[0];
  if (!file) return;

  const filename = safeJsonFilename(file.name);
  musicJsonNameEl.textContent = file.name;
  musicJsonNameEl.classList.add("has-file");
  setMusicSourceType("score", { clearPreview: false });
  setStatus(`Uploading ${filename}...`);

  try {
    const response = await fetch(`/api/music?filename=${encodeURIComponent(filename)}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: file,
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      throw new Error(data.detail || `${response.status} ${response.statusText}`);
    }

    musicFileInput.value = data.path;
    updateValidation();
    updateSelectedSummary();
    const previewLoaded = await loadMusicPlayback(data.path);
    await refreshServerLists();
    setStatus(
      previewLoaded
        ? `Uploaded ${data.path}.`
        : `Uploaded ${data.path}, but preview synthesis failed.`,
      !previewLoaded,
    );
  } catch (error) {
    console.error(error);
    setStatus(`Music upload failed: ${error.message}`, true);
  } finally {
    musicJsonFileInput.value = "";
  }
}

async function uploadAudioFile() {
  const file = audioFileInput.files?.[0];
  if (!file) return;

  const filename = safeAudioFilename(file.name);
  const extension = filename.slice(filename.lastIndexOf(".")).toLowerCase();
  if (!AUDIO_EXTENSIONS.includes(extension)) {
    setStatus(`Unsupported audio type. Use ${AUDIO_EXTENSIONS.join(", ")}.`, true);
    audioFileInput.value = "";
    return;
  }

  setMusicSourceType("audio", { clearPreview: false });
  setStatus(`Uploading ${filename}...`);

  try {
    const response = await fetch(`/api/audio?filename=${encodeURIComponent(filename)}`, {
      method: "POST",
      headers: { "Content-Type": "application/octet-stream" },
      body: file,
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      throw new Error(data.detail || `${response.status} ${response.statusText}`);
    }

    audioPathInput.value = data.path;
    updateValidation();
    updateSelectedSummary();
    const previewLoaded = await loadAudioUrl(data.path);
    await refreshServerLists();
    setStatus(
      previewLoaded
        ? `Uploaded ${data.path}.`
        : `Uploaded ${data.path}, but the preview could not be decoded.`,
      !previewLoaded,
    );
  } catch (error) {
    console.error(error);
    setStatus(`Audio upload failed: ${error.message}`, true);
  } finally {
    audioFileInput.value = "";
  }
}

function synthSignature(source) {
  return `${source}|${getBpm().toFixed(6)}|${getBeatsPerBar()}|${Math.round(getDurationMs())}`;
}

async function getMusicScore(path) {
  if (musicScoreCache.has(path)) return musicScoreCache.get(path);
  const score = await apiJson(`/api/music-score?path=${encodeURIComponent(path)}`);
  musicScoreCache.set(path, score);
  return score;
}

async function synthesizePlayback(score, source, label) {
  const context = await ensureAudioContext();
  const buffer = createChartTrack(context, {
    bpm: getBpm(),
    beats_per_bar: getBeatsPerBar(),
    duration_ms: getDurationMs(),
    music: score,
  });
  installAudioBuffer(context, buffer, label);
  playbackKind = source === "demo" ? "demo" : "music";
  playbackSource = source;
  playbackSignature = synthSignature(source);
}

async function loadMusicPlayback(path) {
  const clean = String(path || "").trim();
  if (!clean) return false;

  try {
    setStatus(`Synthesizing ${clean}...`);
    const score = await getMusicScore(clean);
    await synthesizePlayback(score, clean, `${clean} (synth)`);
    setStatus(`Previewing synthesized ${clean}.`);
    return true;
  } catch (error) {
    console.error(error);
    clearAudio();
    setStatus(`Music preview failed for ${clean}: ${error.message}`, true);
    return false;
  }
}

async function loadInlineMusicPlayback(score) {
  if (!score || !Array.isArray(score.parts) || !score.parts.length) return false;

  try {
    await synthesizePlayback(score, "inline", "Inline music (synth)");
    setStatus("Previewing inline synthesized music.");
    return true;
  } catch (error) {
    console.error(error);
    clearAudio();
    setStatus(`Inline music preview failed: ${error.message}`, true);
    return false;
  }
}

async function loadDemoPlayback() {
  try {
    await synthesizePlayback(null, "demo", "Built-in demo track");
    setStatus("Previewing the built-in demo track (no audio or music score).");
    return true;
  } catch (error) {
    console.error(error);
    clearAudio();
    setStatus(`Demo preview failed: ${error.message}`, true);
    return false;
  }
}

async function loadPlaybackForChart(raw) {
  clearAudio();

  const audioPath = typeof raw?.audio === "string" ? raw.audio.trim() : "";
  if (audioPath && (await loadAudioUrl(audioPath))) return true;

  const musicPath = typeof raw?.music_file === "string" ? raw.music_file.trim() : "";
  if (musicPath && (await loadMusicPlayback(musicPath))) return true;

  if (inlineMusic && (await loadInlineMusicPlayback(inlineMusic))) return true;

  return loadDemoPlayback();
}

async function ensurePlaybackReady() {
  const sourceType = musicSourceType();

  if (sourceType === "audio") {
    const audioPath = audioPathInput.value.trim();
    if (audioPath) {
      if (playbackKind === "audio" && playbackSource === audioPath && audioBuffer) return true;
      if (await loadAudioUrl(audioPath)) return true;
    }
  } else if (sourceType === "score") {
    const musicPath = musicFileInput.value.trim();
    if (musicPath) {
      if (
        playbackKind === "music" &&
        playbackSource === musicPath &&
        playbackSignature === synthSignature(musicPath) &&
        audioBuffer
      ) {
        return true;
      }
      if (await loadMusicPlayback(musicPath)) return true;
    }

    if (inlineMusic) {
      if (
        playbackKind === "music" &&
        playbackSource === "inline" &&
        playbackSignature === synthSignature("inline") &&
        audioBuffer
      ) {
        return true;
      }
      if (await loadInlineMusicPlayback(inlineMusic)) return true;
    }
  }

  if (
    playbackKind === "demo" &&
    playbackSignature === synthSignature("demo") &&
    audioBuffer
  ) {
    return true;
  }

  return loadDemoPlayback();
}

/* ------------------------------- notes ------------------------------ */

function sortNotes() {
  notes.sort((a, b) => a.beat - b.beat || laneOrder(a.lane) - laneOrder(b.lane));
}

function laneOrder(lane) {
  return lane === "up" ? 0 : 1;
}

function noteTicks(note) {
  return Math.round(note.beat * ticksPerBeat());
}

function noteEndTicks(note) {
  return note.type === "hold" ? Math.round(note.endBeat * ticksPerBeat()) : null;
}

function pushUndo() {
  undoStack.push(JSON.stringify(notes));
  if (undoStack.length > 100) undoStack.shift();
}

function undo() {
  if (!undoStack.length) {
    setStatus("Nothing to undo.");
    return;
  }
  notes = JSON.parse(undoStack.pop());
  selected = -1;
  refresh();
  setStatus("Undone.");
}

function addNote(note) {
  const duplicate = notes.some(
    (existing) => existing.lane === note.lane && Math.abs(existing.beat - note.beat) < 1e-6,
  );
  if (duplicate) {
    setStatus("A note already starts on that lane and beat.", true);
    return;
  }

  pushUndo();
  notes.push(note);
  sortNotes();
  selected = notes.indexOf(note);
  extendDuration(note.endBeat ?? note.beat);
  refresh();
  setStatus(note.type === "hold" ? "Hold added." : "Tap added.");
}

function deleteSelected() {
  if (selected < 0 || selected >= notes.length) return;
  pushUndo();
  notes.splice(selected, 1);
  selected = -1;
  refresh();
  setStatus("Note deleted.");
}

function clearNotes() {
  if (!notes.length) return;
  if (!window.confirm(`Remove all ${notes.length} notes?`)) return;
  pushUndo();
  notes = [];
  selected = -1;
  refresh();
  setStatus("All notes cleared.");
}

function extendDuration(beat) {
  const neededMs = beatToMs(beat) + 4000;
  if (neededMs > getDurationMs()) {
    durationInput.value = (Math.ceil(neededMs / 100) / 10).toFixed(1);
  }
}

/* ----------------------------- validation --------------------------- */

function validate() {
  const errors = [];
  const bpm = Number(bpmInput.value);
  const beatsPerBar = Number(beatsInput.value);
  const introMs = Number(introInput.value);
  const durationMs = Number(durationInput.value) * 1000;
  const mode = timingMode();

  if (!Number.isFinite(bpm) || bpm <= 0) errors.push("BPM must be greater than 0.");
  if (!Number.isFinite(beatsPerBar) || beatsPerBar < 1) {
    errors.push("Beats per bar must be at least 1.");
  }

  if (mode === "grid") {
    if (!Number.isFinite(introMs) || introMs < 0) {
      errors.push("Intro offset cannot be negative.");
    }
  } else {
    normalizeAnchors();
    if (anchors.length < 2) {
      errors.push("Anchored timing requires at least two anchors.");
    }
    if (anchors.length && anchors[0].bar !== 0) {
      errors.push("Anchors must start at bar 0.");
    }
    for (let index = 0; index < anchors.length; index += 1) {
      const anchor = anchors[index];
      if (anchor.bar < 0 || anchor.audioMs < 0) {
        errors.push(`Anchor ${index + 1} has a negative bar or audio time.`);
      }
      if (index === 0) continue;
      const previous = anchors[index - 1];
      if (anchor.bar <= previous.bar) {
        errors.push(`Anchor bars must increase (bar ${previous.bar} → ${anchor.bar}).`);
      }
      if (anchor.audioMs <= previous.audioMs) {
        errors.push(
          `Anchor audio times must increase (bar ${anchor.bar}: ` +
            `${Math.round(previous.audioMs)} → ${Math.round(anchor.audioMs)} ms).`,
        );
      }
    }
  }

  if (!Number.isFinite(durationMs) || durationMs <= 0) {
    errors.push("Duration must be greater than 0.");
  } else if (mode === "grid" && Number.isFinite(introMs) && introMs >= durationMs) {
    errors.push("Intro offset must be less than duration.");
  }

  const sourceType = musicSourceType();
  if (sourceType === "audio") {
    if (!audioPathInput.value.trim()) {
      errors.push("Choose an audio file or set an audio path.");
    }
  } else if (sourceType === "score") {
    const musicFile = musicFileInput.value.trim();
    if (!musicFile && !inlineMusic) {
      errors.push("Choose a synthesized score or use inline music.");
    }
    if (musicFile) {
      if (musicFile.includes("..") || musicFile.includes("://") || /^[\\/]/.test(musicFile)) {
        errors.push("Music file must be a relative path inside tracks/, without '..'.");
      }
      if (inlineMusic) errors.push("Use either inline music or music_file, not both.");
    }
  }

  if (!notes.length) {
    errors.push("Add at least one note.");
  }

  if (errors.length || !Number.isFinite(bpm) || bpm <= 0) return errors;

  for (const [index, note] of notes.entries()) {
    const label = `Note ${index + 1}`;
    if (!["up", "down"].includes(note.lane)) {
      errors.push(`${label} has an invalid lane.`);
      continue;
    }
    if (!["tap", "hold"].includes(note.type)) {
      errors.push(`${label} has an invalid type.`);
      continue;
    }
    if (!Number.isFinite(note.beat) || note.beat < 0) {
      errors.push(`${label} has an invalid beat.`);
      continue;
    }
    if (note.type === "hold") {
      if (!Number.isFinite(note.endBeat) || note.endBeat <= note.beat) {
        errors.push(`${label} has an invalid hold end.`);
        continue;
      }
      const length = noteEndTicks(note) - noteTicks(note);
      if (length < MIN_HOLD_TICKS) {
        errors.push(`${label} is too short; a Hold needs at least ${MIN_HOLD_TICKS} judgment ticks.`);
      }
    }
  }

  for (const lane of ["up", "down"]) {
    const laneNotes = notes
      .filter((note) => note.lane === lane)
      .map((note) => ({ note, tick: noteTicks(note) }))
      .sort((a, b) => a.tick - b.tick);

    for (let index = 1; index < laneNotes.length; index += 1) {
      const previous = laneNotes[index - 1];
      const current = laneNotes[index];
      const gap = current.tick - previous.tick;
      if (gap < MIN_SPACING_TICKS) {
        errors.push(
          `${lane.toUpperCase()} notes at beats ${previous.note.beat.toFixed(2)} and ` +
            `${current.note.beat.toFixed(2)} are only ${gap} ticks apart; minimum is ${MIN_SPACING_TICKS}.`,
        );
      }
    }
  }

  const holds = notes.filter((note) => note.type === "hold");

  for (const hold of holds) {
    const holdStart = noteTicks(hold);
    const holdEnd = noteEndTicks(hold);
    for (const note of notes) {
      if (note === hold || note.type !== "tap" || note.lane !== hold.lane) continue;
      const tick = noteTicks(note);
      if (holdStart <= tick && tick <= holdEnd + GREAT_TICKS) {
        errors.push(
          `The Hold at beat ${hold.beat.toFixed(2)} overlaps a tap at beat ` +
            `${note.beat.toFixed(2)} on the same lane.`,
        );
      }
    }
  }

  for (let first = 0; first < holds.length; first += 1) {
    for (let second = first + 1; second < holds.length; second += 1) {
      const a = holds[first];
      const b = holds[second];
      if (a.lane !== b.lane) continue;
      if (noteTicks(a) < noteEndTicks(b) && noteTicks(b) < noteEndTicks(a)) {
        errors.push(
          `Holds at beats ${a.beat.toFixed(2)} and ${b.beat.toFixed(2)} overlap on ` +
            `${a.lane.toUpperCase()}.`,
        );
      }
    }
  }

  return errors;
}

/* ------------------------------- chart ------------------------------ */

function buildChart() {
  sortNotes();
  normalizeAnchors();
  const lastBeat = notes.reduce((max, note) => Math.max(max, note.endBeat ?? note.beat), 0);
  const mode = timingMode();
  const durationMs = Math.max(
    getDurationMs(),
    beatToMs(lastBeat) + 4000,
    anchorCoverageMs(),
  );
  const timing = {
    mode,
    bpm: Number(bpmInput.value),
    beats_per_bar: Number(beatsInput.value),
    tick_hz: TICK_HZ,
  };

  if (mode === "grid") {
    timing.intro_ms = Number(introInput.value) || 0;
  } else {
    timing.anchors = anchors.map((anchor) => ({
      bar: anchor.bar,
      audio_ms: Math.round(anchor.audioMs),
    }));
  }

  const sourceType = musicSourceType();
  const chart = {
    title: titleInput.value.trim() || "Untitled",
    audio: null,
    duration_ms: Math.round(durationMs),
    timing,
    notes: notes.map((note, index) => {
      const item = {
        id: index + 1,
        beat: cleanBeat(note.beat),
        lane: note.lane,
        type: note.type,
      };
      if (note.type === "hold") item.end_beat = cleanBeat(note.endBeat);
      return item;
    }),
  };

  if (sourceType === "audio") {
    chart.audio = audioPathInput.value.trim() || null;
  } else if (sourceType === "score") {
    const musicFile = musicFileInput.value.trim();
    if (musicFile) chart.music_file = musicFile;
    if (inlineMusic) chart.music = inlineMusic;
  }

  return chart;
}

function updateValidation() {
  const errors = validate();
  validationEl.replaceChildren();

  if (!errors.length) {
    const ok = document.createElement("p");
    ok.className = "cm-ok";
    ok.textContent = "Chart is valid and ready to export.";
    validationEl.append(ok);
  } else {
    const heading = document.createElement("p");
    heading.className = "cm-error-title";
    heading.textContent = `${errors.length} issue${errors.length === 1 ? "" : "s"} to fix`;
    validationEl.append(heading);

    const list = document.createElement("ul");
    list.className = "cm-error-list";
    for (const error of errors) {
      const item = document.createElement("li");
      item.textContent = error;
      list.append(item);
    }
    validationEl.append(list);
  }

  downloadButton.disabled = errors.length > 0;
  copyButton.disabled = errors.length > 0;
  outputEl.value = errors.length ? "" : `${JSON.stringify(buildChart(), null, 2)}\n`;
}

function refresh() {
  renderNoteList();
  updateValidation();
  draw();
}

/* ------------------------------ note list --------------------------- */

function renderNoteList() {
  noteListEl.replaceChildren();
  noteCountEl.textContent = String(notes.length);
  noteEmptyEl.hidden = notes.length > 0;

  notes.forEach((note, index) => {
    const row = document.createElement("li");
    row.className = `cm-note-row${index === selected ? " is-selected" : ""}`;

    const main = document.createElement("button");
    main.type = "button";
    main.className = "cm-note-main";

    const lane = document.createElement("span");
    lane.className = `cm-lane is-${note.lane}`;
    lane.textContent = note.lane.toUpperCase();

    const text = document.createElement("span");
    text.className = "cm-note-text";
    const start = `${note.beat.toFixed(2)}  ${(beatToMs(note.beat) / 1000).toFixed(3)}s`;
    text.textContent =
      note.type === "hold"
        ? `${note.type}  ${start}  → ${note.endBeat.toFixed(2)}`
        : `${note.type}  ${start}`;

    main.append(lane, text);
    main.addEventListener("click", () => {
      selected = index;
      seekMs(beatToMs(note.beat));
      renderNoteList();
      draw();
    });

    const remove = document.createElement("button");
    remove.type = "button";
    remove.className = "cm-note-delete";
    remove.setAttribute("aria-label", `Delete note at beat ${note.beat.toFixed(2)}`);
    remove.textContent = "×";
    remove.addEventListener("click", () => {
      pushUndo();
      notes.splice(index, 1);
      selected = -1;
      refresh();
      setStatus("Note deleted.");
    });

    row.append(main, remove);
    noteListEl.append(row);
  });
}

/* ------------------------------ rendering --------------------------- */

function resizeCanvas() {
  const rect = canvas.getBoundingClientRect();
  const dpr = window.devicePixelRatio || 1;
  canvasWidth = Math.max(1, rect.width);
  canvasHeight = Math.max(1, rect.height);
  canvas.width = Math.round(canvasWidth * dpr);
  canvas.height = Math.round(canvasHeight * dpr);
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  draw();
}

function plotWidth() {
  return Math.max(1, canvasWidth - PAD_LEFT - PAD_RIGHT);
}

function laneHeight() {
  return Math.max(
    1,
    (canvasHeight - RULER_H - PAD_BOTTOM - WAVE_GAP - WAVE_H) / 2,
  );
}

function laneTop(index) {
  return RULER_H + index * laneHeight();
}

function waveformTop() {
  return RULER_H + laneHeight() * 2 + WAVE_GAP;
}

function waveformBottom() {
  return waveformTop() + WAVE_H;
}

function beatToX(beat) {
  return PAD_LEFT + ((beat - viewStartBeat) / visibleBeats) * plotWidth();
}

function xToBeat(x) {
  return viewStartBeat + ((x - PAD_LEFT) / plotWidth()) * visibleBeats;
}

function laneAtY(y) {
  const noteBottom = RULER_H + laneHeight() * 2;
  if (y < RULER_H || y > noteBottom) return null;
  return y < RULER_H + laneHeight() ? "up" : "down";
}

function noteAt(x, y) {
  const lane = laneAtY(y);
  if (!lane) return null;

  for (let index = notes.length - 1; index >= 0; index -= 1) {
    const note = notes[index];
    if (note.lane !== lane) continue;

    const startX = beatToX(note.beat);
    if (note.type === "tap") {
      if (Math.abs(x - startX) <= 11) return note;
    } else {
      const endX = beatToX(note.endBeat);
      if (x >= startX - 11 && x <= endX + 11) return note;
    }
  }
  return null;
}

function roundRectPath(x, y, width, height, radius) {
  const r = Math.max(0, Math.min(radius, width / 2, height / 2));
  ctx.beginPath();
  ctx.moveTo(x + r, y);
  ctx.lineTo(x + width - r, y);
  ctx.quadraticCurveTo(x + width, y, x + width, y + r);
  ctx.lineTo(x + width, y + height - r);
  ctx.quadraticCurveTo(x + width, y + height, x + width - r, y + height);
  ctx.lineTo(x + r, y + height);
  ctx.quadraticCurveTo(x, y + height, x, y + height - r);
  ctx.lineTo(x, y + r);
  ctx.quadraticCurveTo(x, y, x + r, y);
  ctx.closePath();
}

function draw() {
  if (!canvasWidth || !canvasHeight) return;

  const width = canvasWidth;
  const height = canvasHeight;
  const lanes = laneHeight();
  const top = RULER_H;
  const noteBottom = RULER_H + lanes * 2;
  const waveTop = noteBottom + WAVE_GAP;
  const bottom = height - PAD_BOTTOM;

  ctx.clearRect(0, 0, width, height);
  ctx.fillStyle = COLORS.paper;
  ctx.fillRect(0, 0, width, height);

  ctx.fillStyle = "rgba(42, 38, 32, 0.035)";
  ctx.fillRect(0, 0, width, RULER_H);

  for (let index = 0; index < 2; index += 1) {
    const y = laneTop(index);
    ctx.fillStyle = index === 0 ? "rgba(62, 111, 244, 0.045)" : "rgba(239, 106, 91, 0.045)";
    ctx.fillRect(PAD_LEFT, y, plotWidth(), lanes);
    ctx.strokeStyle = COLORS.hair;
    ctx.beginPath();
    ctx.moveTo(PAD_LEFT, y + lanes);
    ctx.lineTo(width - PAD_RIGHT, y + lanes);
    ctx.stroke();
  }

  ctx.fillStyle = "rgba(42, 38, 32, 0.025)";
  ctx.fillRect(PAD_LEFT, waveTop, plotWidth(), WAVE_H);

  ctx.textBaseline = "middle";
  ctx.font = "600 10px ui-monospace, SFMono-Regular, Consolas, monospace";
  ctx.textAlign = "right";
  ctx.fillStyle = COLORS.up;
  ctx.fillText("UP", PAD_LEFT - 10, laneTop(0) + lanes / 2);
  ctx.fillStyle = COLORS.down;
  ctx.fillText("DOWN", PAD_LEFT - 10, laneTop(1) + lanes / 2);
  ctx.fillStyle = COLORS.muted;
  ctx.font = "600 8px ui-monospace, SFMono-Regular, Consolas, monospace";
  ctx.fillText("MUSIC", PAD_LEFT - 10, waveTop + WAVE_H / 2);

  drawGrid(width, top, bottom);
  drawLoopRegion(top, bottom);
  drawWaveform(waveTop, width);

  ctx.save();
  ctx.beginPath();
  ctx.rect(PAD_LEFT, top, plotWidth(), noteBottom - top);
  ctx.clip();
  drawNotes(lanes);
  drawHover(lanes);
  drawDragPreview(lanes);
  ctx.restore();

  drawPlayhead(width, top, bottom);
}

function drawGrid(width, top, bottom) {
  const bar = getBeatsPerBar();
  const pxPerBeat = plotWidth() / visibleBeats;
  const lastBeat = viewStartBeat + visibleBeats;

  if (pxPerBeat >= 28) {
    ctx.strokeStyle = COLORS.hair;
    ctx.lineWidth = 1;
    const first = Math.ceil(viewStartBeat * 4) / 4;
    for (let beat = first; beat <= lastBeat; beat += 0.25) {
      const x = beatToX(beat);
      ctx.beginPath();
      ctx.moveTo(x, top);
      ctx.lineTo(x, bottom);
      ctx.stroke();
    }
  }

  if (pxPerBeat >= 8) {
    ctx.strokeStyle = "rgba(42, 38, 32, 0.1)";
    ctx.lineWidth = 1;
    for (let beat = Math.ceil(viewStartBeat); beat <= lastBeat; beat += 1) {
      const x = beatToX(beat);
      ctx.beginPath();
      ctx.moveTo(x, top);
      ctx.lineTo(x, bottom);
      ctx.stroke();
    }
  }

  const firstBar = Math.floor(viewStartBeat / bar) * bar;
  ctx.font = "10px ui-monospace, SFMono-Regular, Consolas, monospace";
  ctx.textBaseline = "middle";
  ctx.textAlign = "left";

  for (let beat = firstBar; beat <= lastBeat + 1e-6; beat += bar) {
    const x = beatToX(beat);
    ctx.strokeStyle = "rgba(42, 38, 32, 0.28)";
    ctx.lineWidth = 1.25;
    ctx.beginPath();
    ctx.moveTo(x, top);
    ctx.lineTo(x, bottom);
    ctx.stroke();

    ctx.fillStyle = COLORS.muted;
    ctx.fillText(`bar ${Math.round(beat / bar) + 1}`, x + 4, 15);
  }

  ctx.strokeStyle = COLORS.line;
  ctx.lineWidth = 1;
  ctx.beginPath();
  ctx.moveTo(PAD_LEFT, top);
  ctx.lineTo(PAD_LEFT, bottom);
  ctx.moveTo(width - PAD_RIGHT, top);
  ctx.lineTo(width - PAD_RIGHT, bottom);
  ctx.stroke();
}

function drawLoopRegion(top, bottom) {
  const loop = loopRange();
  if (!loop) return;

  const left = Math.max(PAD_LEFT, beatToX(loop.startBeat));
  const right = Math.min(canvasWidth - PAD_RIGHT, beatToX(loop.endBeat));
  if (right <= left) return;

  ctx.fillStyle = "rgba(62, 111, 244, 0.055)";
  ctx.fillRect(left, top, right - left, bottom - top);

  ctx.save();
  ctx.setLineDash([5, 4]);
  ctx.strokeStyle = "rgba(62, 111, 244, 0.55)";
  ctx.lineWidth = 1.5;
  ctx.beginPath();
  ctx.moveTo(left, top);
  ctx.lineTo(left, bottom);
  ctx.moveTo(right, top);
  ctx.lineTo(right, bottom);
  ctx.stroke();
  ctx.restore();

  ctx.fillStyle = COLORS.up;
  ctx.font = "600 9px ui-monospace, SFMono-Regular, Consolas, monospace";
  ctx.textAlign = "left";
  if (loop.startBeat >= viewStartBeat && loop.startBeat <= viewStartBeat + visibleBeats) {
    ctx.fillText("A", left + 3, top + 11);
  }
  if (loop.endBeat >= viewStartBeat && loop.endBeat <= viewStartBeat + visibleBeats) {
    ctx.textAlign = "right";
    ctx.fillText("B", right - 3, top + 11);
  }
}

function drawWaveform(waveTop, width) {
  const center = waveTop + WAVE_H / 2;
  const half = WAVE_H / 2 - 5;

  ctx.save();
  ctx.beginPath();
  ctx.rect(PAD_LEFT, waveTop, plotWidth(), WAVE_H);
  ctx.clip();

  ctx.strokeStyle = COLORS.hair;
  ctx.lineWidth = 1;
  ctx.beginPath();
  ctx.moveTo(PAD_LEFT, center + 0.5);
  ctx.lineTo(width - PAD_RIGHT, center + 0.5);
  ctx.stroke();

  if (!audioBuffer || !waveformPeaks) {
    ctx.fillStyle = COLORS.muted;
    ctx.font = "10px ui-monospace, SFMono-Regular, Consolas, monospace";
    ctx.textAlign = "center";
    ctx.fillText("No preview", PAD_LEFT + plotWidth() / 2, center + 3);
    ctx.restore();
    return;
  }

  const audioDurationMs = audioBuffer.duration * 1000;
  ctx.strokeStyle = "rgba(42, 38, 32, 0.4)";
  ctx.lineWidth = 1;
  ctx.beginPath();

  for (let x = PAD_LEFT; x <= width - PAD_RIGHT; x += 1) {
    const startMs = beatToMs(xToBeat(x));
    const endMs = beatToMs(xToBeat(x + 1));
    if (endMs <= 0 || startMs >= audioDurationMs) continue;

    const startBin = clamp(
      Math.floor((Math.max(0, startMs) / 1000) * WAVEFORM_RATE),
      0,
      waveformPeaks.length - 1,
    );
    const endBin = clamp(
      Math.ceil((Math.min(audioDurationMs, endMs) / 1000) * WAVEFORM_RATE),
      startBin + 1,
      waveformPeaks.length,
    );

    let peak = 0;
    for (let bin = startBin; bin < endBin; bin += 1) {
      if (waveformPeaks[bin] > peak) peak = waveformPeaks[bin];
    }

    const amplitude = Math.max(0.5, peak * half);
    ctx.moveTo(x + 0.5, center - amplitude);
    ctx.lineTo(x + 0.5, center + amplitude);
  }

  ctx.stroke();
  ctx.restore();
}

function drawNotes(lanes) {
  for (const [index, note] of notes.entries()) {
    const laneIndex = laneOrder(note.lane);
    const centerY = laneTop(laneIndex) + lanes / 2;
    const color = COLORS[note.lane];
    const startX = beatToX(note.beat);
    const isSelected = index === selected;

    if (note.type === "hold") {
      const endX = beatToX(note.endBeat);
      if (endX < PAD_LEFT || startX > canvasWidth - PAD_RIGHT) continue;

      const barHeight = Math.min(17, lanes * 0.26);
      const barX = Math.max(startX, PAD_LEFT);
      const barW = Math.max(barHeight, endX - barX);

      ctx.globalAlpha = 0.68;
      ctx.fillStyle = color;
      roundRectPath(barX, centerY - barHeight / 2, barW, barHeight, barHeight / 2);
      ctx.fill();
      ctx.globalAlpha = 1;

      const radius = Math.min(9.5, lanes * 0.21);
      ctx.beginPath();
      ctx.arc(startX, centerY, radius, 0, Math.PI * 2);
      ctx.fillStyle = color;
      ctx.fill();
      ctx.strokeStyle = COLORS.paper;
      ctx.lineWidth = 2;
      ctx.stroke();

      if (isSelected) {
        ctx.strokeStyle = COLORS.ink;
        ctx.lineWidth = 2;
        ctx.beginPath();
        ctx.arc(startX, centerY, radius + 4, 0, Math.PI * 2);
        ctx.stroke();
      }
    } else {
      if (startX < PAD_LEFT - 12 || startX > canvasWidth - PAD_RIGHT + 12) continue;

      const radius = Math.min(9.5, lanes * 0.21);
      ctx.beginPath();
      ctx.arc(startX, centerY, radius, 0, Math.PI * 2);
      ctx.fillStyle = color;
      ctx.fill();
      ctx.strokeStyle = COLORS.paper;
      ctx.lineWidth = 2;
      ctx.stroke();

      if (isSelected) {
        ctx.strokeStyle = COLORS.ink;
        ctx.lineWidth = 2;
        ctx.beginPath();
        ctx.arc(startX, centerY, radius + 4, 0, Math.PI * 2);
        ctx.stroke();
      }
    }
  }
}

function drawHover(lanes) {
  if (!hover || drag) return;

  const laneIndex = laneOrder(hover.lane);
  const centerY = laneTop(laneIndex) + lanes / 2;
  const x = beatToX(hover.beat);
  const radius = Math.min(9.5, lanes * 0.21);

  ctx.globalAlpha = 0.22;
  ctx.fillStyle = COLORS[hover.lane];
  ctx.beginPath();
  ctx.arc(x, centerY, radius, 0, Math.PI * 2);
  ctx.fill();
  ctx.globalAlpha = 1;
}

function drawDragPreview(lanes) {
  if (!drag || drag.outside) return;

  const laneIndex = laneOrder(drag.lane);
  const centerY = laneTop(laneIndex) + lanes / 2;
  const startX = beatToX(drag.startBeat);
  const color = COLORS[drag.lane];
  const tool = toolSelect.value;

  if (tool === "hold") {
    const endX = beatToX(drag.endBeat);
    const barHeight = Math.min(17, lanes * 0.26);
    ctx.globalAlpha = 0.32;
    ctx.fillStyle = color;
    roundRectPath(startX, centerY - barHeight / 2, Math.max(barHeight, endX - startX), barHeight, barHeight / 2);
    ctx.fill();
    ctx.globalAlpha = 1;
    ctx.setLineDash([4, 4]);
    ctx.strokeStyle = color;
    ctx.lineWidth = 1.5;
    roundRectPath(startX, centerY - barHeight / 2, Math.max(barHeight, endX - startX), barHeight, barHeight / 2);
    ctx.stroke();
    ctx.setLineDash([]);
  } else {
    const radius = Math.min(9.5, lanes * 0.21);
    ctx.globalAlpha = 0.4;
    ctx.beginPath();
    ctx.arc(startX, centerY, radius, 0, Math.PI * 2);
    ctx.fillStyle = color;
    ctx.fill();
    ctx.globalAlpha = 1;
  }
}

function drawPlayhead(width, top, bottom) {
  let beat = Math.max(0, msToBeat(currentMs()));
  beat = Math.min(beat, durationBeats());
  const x = beatToX(beat);

  if (x < PAD_LEFT || x > width - PAD_RIGHT) return;

  ctx.strokeStyle = "rgba(42, 38, 32, 0.62)";
  ctx.lineWidth = 1.5;
  ctx.beginPath();
  ctx.moveTo(x, top);
  ctx.lineTo(x, bottom);
  ctx.stroke();

  ctx.fillStyle = COLORS.ink;
  ctx.beginPath();
  ctx.moveTo(x - 5, top);
  ctx.lineTo(x + 5, top);
  ctx.lineTo(x, top + 7);
  ctx.closePath();
  ctx.fill();
}

/* ------------------------------ interaction ------------------------- */

function pointerPosition(event) {
  const rect = canvas.getBoundingClientRect();
  return { x: event.clientX - rect.left, y: event.clientY - rect.top };
}

function seekFromWavePointer(event) {
  const { x } = pointerPosition(event);
  const beat = clamp(xToBeat(x), 0, durationBeats());
  setPlaybackPosition(beatToMs(beat));
}

function beginWaveScrub(event) {
  waveScrubWasPlaying = isPlaying();
  if (waveScrubWasPlaying) pausePlayback();
  waveScrubbing = true;
  hover = null;
  canvas.setPointerCapture?.(event.pointerId);
  seekFromWavePointer(event);
  event.preventDefault();
}

function endWaveScrub(event) {
  if (!waveScrubbing) return;
  waveScrubbing = false;
  canvas.releasePointerCapture?.(event.pointerId);
  if (waveScrubWasPlaying) startPlaybackAt(currentMs());
  waveScrubWasPlaying = false;
  updateSeekbar();
}

function previewEndBeat(pointerBeat) {
  if (!drag) return 0;
  const minimum = drag.startBeat + MIN_HOLD_TICKS / ticksPerBeat();
  if (!drag.moved) return Math.max(minimum, drag.startBeat + 1);
  return Math.max(minimum, snapBeat(pointerBeat));
}

canvas.addEventListener("pointerdown", (event) => {
  if (event.button !== 0) return;
  const { x, y } = pointerPosition(event);

  if (y < RULER_H) {
    const beat = clamp(snapBeat(xToBeat(x)), 0, durationBeats());
    seekMs(beatToMs(beat));
    return;
  }

  if (y >= waveformTop() && y <= waveformBottom()) {
    beginWaveScrub(event);
    return;
  }

  const lane = laneAtY(y);
  if (!lane) return;

  const hit = noteAt(x, y);
  if (hit) {
    selected = notes.indexOf(hit);
    renderNoteList();
    draw();
    return;
  }

  const beat = clamp(snapBeat(xToBeat(x)), 0, durationBeats());
  drag = {
    lane,
    startBeat: beat,
    endBeat: beat,
    moved: false,
    outside: false,
    pointerId: event.pointerId,
  };
  selected = -1;
  canvas.setPointerCapture?.(event.pointerId);
  renderNoteList();
  draw();
  event.preventDefault();
});

canvas.addEventListener("pointermove", (event) => {
  const { x, y } = pointerPosition(event);

  if (waveScrubbing) {
    seekFromWavePointer(event);
    return;
  }

  if (drag) {
    drag.outside = y < RULER_H || y > canvasHeight - PAD_BOTTOM;
    const pointerBeat = clamp(xToBeat(x), 0, durationBeats());
    if (Math.abs(snapBeat(pointerBeat) - drag.startBeat) > 1e-6) drag.moved = true;
    drag.endBeat = previewEndBeat(pointerBeat);
    draw();
    return;
  }

  if (y >= waveformTop() && y <= waveformBottom()) {
    canvas.style.cursor = "ew-resize";
    if (hover) {
      hover = null;
      draw();
    }
    return;
  }

  const lane = laneAtY(y);
  if (!lane) {
    if (hover) {
      hover = null;
      draw();
    }
    return;
  }

  hover = {
    lane,
    beat: clamp(snapBeat(xToBeat(x)), 0, durationBeats()),
  };
  canvas.style.cursor = noteAt(x, y) ? "pointer" : "crosshair";
  draw();
});

canvas.addEventListener("pointerleave", () => {
  if (!drag) {
    hover = null;
    draw();
  }
});

canvas.addEventListener("pointerup", (event) => {
  if (waveScrubbing) {
    endWaveScrub(event);
    return;
  }
  if (!drag) return;

  const finished = drag;
  drag = null;

  if (!finished.outside) {
    if (toolSelect.value === "hold") {
      const endBeat = Math.max(
        finished.endBeat,
        finished.startBeat + MIN_HOLD_TICKS / ticksPerBeat(),
      );
      addNote({
        beat: cleanBeat(finished.startBeat),
        lane: finished.lane,
        type: "hold",
        endBeat: cleanBeat(endBeat),
      });
    } else {
      addNote({
        beat: cleanBeat(finished.startBeat),
        lane: finished.lane,
        type: "tap",
      });
    }
  }

  canvas.releasePointerCapture?.(event.pointerId);
  hover = null;
  draw();
});

canvas.addEventListener("pointercancel", () => {
  drag = null;
  hover = null;
  waveScrubbing = false;
  waveScrubWasPlaying = false;
  draw();
});

canvas.addEventListener("wheel", (event) => {
  if (!event.deltaX && !event.deltaY) return;
  event.preventDefault();
  if (isPlaying()) return;
  viewStartBeat = clamp(
    viewStartBeat + (event.deltaX + event.deltaY) * 0.002 * visibleBeats,
    0,
    maxViewStart(),
  );
  draw();
}, { passive: false });

/* ------------------------------- actions ---------------------------- */

function setZoom(multiplier) {
  const center = viewStartBeat + visibleBeats / 2;
  visibleBeats = clamp(visibleBeats * multiplier, MIN_VISIBLE_BEATS, MAX_VISIBLE_BEATS);
  viewStartBeat = center - visibleBeats / 2;
  clampView();
  draw();
}

function setStatus(text, isError = false) {
  statusEl.textContent = text;
  statusEl.classList.toggle("is-error", isError);
}

function chartSlug() {
  const slug = (titleInput.value || "chart")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "");
  return slug || "chart";
}

function downloadChart() {
  if (downloadButton.disabled) return;
  const text = outputEl.value || `${JSON.stringify(buildChart(), null, 2)}\n`;
  const blob = new Blob([text], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `${chartSlug()}.json`;
  document.body.append(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  setStatus(`Downloaded ${link.download}. Move it to tracks/charts/.`);
}

async function copyChart() {
  if (copyButton.disabled) return;
  const text = outputEl.value;
  try {
    await navigator.clipboard.writeText(text);
    setStatus("Chart JSON copied to the clipboard.");
  } catch {
    outputEl.focus();
    outputEl.select();
    document.execCommand("copy");
    setStatus("Chart JSON copied to the clipboard.");
  }
}

async function applyChart(raw, sourceLabel) {
  if (!raw || typeof raw !== "object") throw new Error("Chart JSON must be an object.");

  const timing = raw.timing && typeof raw.timing === "object" ? raw.timing : {};
  if (!Array.isArray(raw.notes)) throw new Error("Chart notes must be an array.");

  const imported = raw.notes.map((note, index) => {
    if (!note || typeof note !== "object") {
      throw new Error(`Note ${index + 1} is not an object.`);
    }
    const lane = String(note.lane || "");
    const type = note.type === "hold" ? "hold" : "tap";
    const beat = Number(note.beat);

    if (!["up", "down"].includes(lane)) {
      throw new Error(`Note ${index + 1} has an invalid lane.`);
    }
    if (note.type !== undefined && !["tap", "hold"].includes(note.type)) {
      throw new Error(`Note ${index + 1} has an invalid type.`);
    }
    if (!Number.isFinite(beat) || beat < 0) {
      throw new Error(`Note ${index + 1} has an invalid beat.`);
    }

    const item = { beat: cleanBeat(beat), lane, type };
    if (type === "hold") {
      const endBeat = Number(note.end_beat);
      if (!Number.isFinite(endBeat) || endBeat <= beat) {
        throw new Error(`Hold ${index + 1} has an invalid end_beat.`);
      }
      item.endBeat = cleanBeat(endBeat);
    }
    return item;
  });

  clearAudio();

  const mode = timing.mode === "anchored" ? "anchored" : "grid";
  anchors = Array.isArray(timing.anchors)
    ? timing.anchors.map((anchor) => ({
        bar: Math.max(0, Math.floor(Number(anchor?.bar) || 0)),
        audioMs: Math.max(0, Number(anchor?.audio_ms) || 0),
      }))
    : [];
  normalizeAnchors();
  timingModeSelect.value = mode;

  titleInput.value = String(raw.title || "Untitled");
  bpmInput.value = String(Number(timing.bpm) > 0 ? Number(timing.bpm) : 120);
  beatsInput.value = String(
    Number(timing.beats_per_bar) >= 1 ? Math.floor(Number(timing.beats_per_bar)) : 4,
  );
  introInput.value = String(
    Number(timing.intro_ms) >= 0
      ? Number(timing.intro_ms)
      : mode === "anchored" && anchors.length
        ? anchors[0].audioMs
        : 0,
  );
  durationInput.value = String(
    Number(raw.duration_ms) > 0 ? (Number(raw.duration_ms) / 1000).toFixed(3) : 60,
  );
  const anchorCoverage = anchorCoverageMs();
  if (anchorCoverage > Number(durationInput.value) * 1000) {
    durationInput.value = (anchorCoverage / 1000).toFixed(3);
  }
  const rawAudio = typeof raw.audio === "string" ? raw.audio.trim() : "";
  const rawMusicFile =
    typeof raw.music_file === "string"
      ? raw.music_file
      : typeof raw.music === "string"
        ? raw.music
        : "";
  const rawInlineMusic = raw.music && typeof raw.music === "object" ? raw.music : null;
  const sourceType = rawAudio
    ? "audio"
    : rawMusicFile || rawInlineMusic
      ? "score"
      : "none";

  audioPathInput.value = sourceType === "audio" ? rawAudio : "";
  musicFileInput.value = sourceType === "score" ? rawMusicFile : "";
  inlineMusic = sourceType === "score" ? rawInlineMusic : null;
  setMusicSourceType(sourceType, { clearPreview: false, update: false });

  resetTapTempo();
  updateTimingModeUI();
  updateSelectedSummary();
  loopEnabledInput.checked = false;
  loopStartInput.value = "0";
  loopEndInput.value = "4";

  notes = imported;
  sortNotes();
  const lastBeat = notes.reduce((max, note) => Math.max(max, note.endBeat ?? note.beat), 0);
  extendDuration(lastBeat);
  selected = -1;
  undoStack = [];
  hover = null;
  drag = null;
  viewStartBeat = 0;
  clampView();
  refresh();
  setStatus(`Loaded ${notes.length} notes from ${sourceLabel}.`);
  return raw;
}

async function importChart() {
  const file = chartFileInput.files?.[0];
  if (!file) return;

  chartNameEl.textContent = file.name;
  chartNameEl.classList.add("has-file");
  setStatus(`Reading ${file.name}...`);

  try {
    const raw = JSON.parse(await file.text());
    await applyChart(raw, `file ${file.name}`);
    currentChartName = "";
    saveNameInput.value = chartSlug();
    updateSelectedSummary();
    await loadPlaybackForChart(raw);
    setStatus(`Imported ${notes.length} notes from ${file.name}.`);
    closeOpenDialog();
  } catch (error) {
    console.error(error);
    setStatus(`Import failed: ${error.message}`, true);
  } finally {
    chartFileInput.value = "";
  }
}

/* ------------------------------- server ----------------------------- */

async function apiJson(url, options = {}) {
  const response = await fetch(url, options);
  let data = {};
  try {
    data = await response.json();
  } catch {
    // Keep the status text as the fallback error below.
  }
  if (!response.ok) {
    throw new Error(data.detail || `${response.status} ${response.statusText}`);
  }
  return data;
}

function setServerState(text, online = null) {
  serverStateEl.textContent = text;
  serverStateEl.classList.toggle("is-online", online === true);
  serverStateEl.classList.toggle("is-offline", online === false);
}

function fillDatalist(element, values) {
  element.replaceChildren();
  for (const value of values) {
    const option = document.createElement("option");
    option.value = value;
    element.append(option);
  }
}

function updateChartMeta() {
  const chart = serverCharts.find((item) => item.name === chartSelect.value);
  if (!chart) {
    chartMetaEl.textContent = "";
    chartMetaEl.classList.remove("is-error");
    return;
  }

  if (chart.error) {
    chartMetaEl.textContent = `Invalid chart: ${chart.error}`;
    chartMetaEl.classList.add("is-error");
    return;
  }

  const duration = Number(chart.duration_ms || 0) / 1000;
  chartMetaEl.textContent =
    `${Number(chart.bpm || 0).toFixed(2)} BPM · ${chart.notes ?? 0} notes · ` +
    `${duration.toFixed(1)}s`;
  chartMetaEl.classList.remove("is-error");
}

function renderChartSelect(charts) {
  const selected = chartSelect.value || currentChartName;
  chartSelect.replaceChildren(new Option("Select a saved chart...", ""));

  for (const chart of charts) {
    const warning = chart.error ? " ⚠" : "";
    const option = new Option(`${chart.title || chart.name} — ${chart.name}${warning}`, chart.name);
    chartSelect.append(option);
  }

  if (charts.some((chart) => chart.name === selected)) {
    chartSelect.value = selected;
  }
  updateChartMeta();
}

async function refreshServerLists() {
  setServerState("Connecting...", null);
  try {
    const [charts, audio, music] = await Promise.all([
      apiJson("/api/charts"),
      apiJson("/api/audio"),
      apiJson("/api/music"),
    ]);

    serverCharts = charts.charts || [];
    existingAudioPaths = new Set((audio.audio || []).map((item) => item.path));
    renderChartSelect(serverCharts);
    fillDatalist(audioOptionsEl, [...existingAudioPaths]);
    fillDatalist(musicOptionsEl, (music.music || []).map((item) => item.path));
    setServerState(`Connected · ${serverCharts.length} charts`, true);
  } catch (error) {
    console.error(error);
    setServerState("Backend offline", false);
    throw error;
  }
}

function openOpenDialog() {
  closeMediaDialog();
  openDialog.hidden = false;
  updateChartMeta();
  chartSelect.focus();
}

function closeOpenDialog() {
  openDialog.hidden = true;
}

function musicSourceType() {
  return musicSourceRadios.find((radio) => radio.checked)?.value || "none";
}

function updateMusicSourceFields() {
  const type = musicSourceType();
  audioSourceFields.hidden = type !== "audio";
  scoreSourceFields.hidden = type !== "score";
  noSourceHint.hidden = type !== "none";
}

function setMusicSourceType(type, { clearPreview = true, update = true } = {}) {
  const normalized = ["audio", "score", "none"].includes(type) ? type : "none";
  for (const radio of musicSourceRadios) radio.checked = radio.value === normalized;
  updateMusicSourceFields();
  if (clearPreview) clearAudio();
  updateSelectedSummary();
  if (update) updateValidation();
}

function openMediaDialog(focus = null) {
  closeOpenDialog();
  mediaDialog.hidden = false;

  if (focus === "music") {
    musicFileInput.focus();
    musicFileInput.select();
  } else if (focus === "audio") {
    audioPathInput.focus();
    audioPathInput.select();
  } else if (musicSourceType() === "score") {
    musicFileInput.focus();
    musicFileInput.select();
  } else if (musicSourceType() === "audio") {
    audioPathInput.focus();
    audioPathInput.select();
  } else {
    musicSourceRadios[0]?.focus();
  }
}

function closeMediaDialog() {
  mediaDialog.hidden = true;
}

function updateSelectedSummary() {
  const chart = currentChartName ? `${currentChartName}.json` : "Unsaved";
  const type = musicSourceType();
  let music;

  if (type === "audio") {
    const path = audioPathInput.value.trim();
    music = path ? `${path} (audio)` : "No audio file";
  } else if (type === "score") {
    const path = musicFileInput.value.trim();
    music = path
      ? `${path} (score)`
      : inlineMusic
        ? "Inline score (synthesized)"
        : "No synthesized score";
  } else {
    music = "None (demo)";
  }

  selectedChartEl.textContent = chart;
  selectedMusicEl.textContent = music;
  selectedChartEl.title = chart;
  selectedMusicEl.title = music;
}

function clearMusicSource() {
  audioPathInput.value = "";
  musicFileInput.value = "";
  inlineMusic = null;
  setMusicSourceType("none", { clearPreview: false, update: false });
  clearAudio();
  updateValidation();
  updateSelectedSummary();
  setStatus("Music source cleared; preview falls back to the built-in demo.");
}

async function openServerChart() {
  const name = chartSelect.value;
  if (!name) {
    setStatus("Choose a saved chart first.", true);
    return false;
  }

  try {
    setStatus(`Opening ${name}...`);
    const raw = await apiJson(`/api/charts/${encodeURIComponent(name)}`);
    currentChartName = name;
    await applyChart(raw, `server chart ${name}`);
    saveNameInput.value = name;
    chartSelect.value = name;
    updateChartMeta();
    await loadPlaybackForChart(raw);
    setStatus(`Opened ${name}.`);
    closeOpenDialog();
    return true;
  } catch (error) {
    console.error(error);
    setStatus(`Open failed: ${error.message}`, true);
    return false;
  }
}

async function saveServerChart() {
  const errors = validate();
  if (errors.length) {
    setStatus("Fix the validation issues before saving.", true);
    return;
  }

  const name = (saveNameInput.value.trim() || chartSlug()).replace(/\.json$/i, "");
  if (!/^[A-Za-z0-9][A-Za-z0-9._-]*$/.test(name)) {
    setStatus("Chart name may contain only letters, numbers, dots, dashes, and underscores.", true);
    return;
  }

  const exists = serverCharts.some((chart) => chart.name === name);
  if (exists && name !== currentChartName) {
    if (!window.confirm(`Overwrite tracks/charts/${name}.json?`)) return;
  }

  try {
    setStatus(`Saving ${name}.json...`);
    const data = await apiJson(`/api/charts/${encodeURIComponent(name)}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(buildChart()),
    });

    currentChartName = name;
    saveNameInput.value = name;
    await refreshServerLists();
    chartSelect.value = name;
    updateChartMeta();
    updateSelectedSummary();
    setStatus(`Saved ${data.path}.`);
  } catch (error) {
    console.error(error);
    setStatus(`Save failed: ${error.message}`, true);
  }
}

function newChart() {
  if (notes.length && !window.confirm("Discard the current notes and start a new chart?")) return;

  clearAudio();
  inlineMusic = null;
  currentChartName = "";
  chartSelect.value = "";
  updateChartMeta();
  titleInput.value = "Untitled";
  timingModeSelect.value = "grid";
  anchors = [];
  bpmInput.value = "120";
  beatsInput.value = "4";
  introInput.value = "0";
  durationInput.value = "60";
  audioPathInput.value = "";
  musicFileInput.value = "";
  setMusicSourceType("none", { clearPreview: false, update: false });
  saveNameInput.value = "new-chart";
  resetTapTempo();
  updateTimingModeUI();
  updateSelectedSummary();
  loopEnabledInput.checked = false;
  loopStartInput.value = "0";
  loopEndInput.value = "4";
  notes = [];
  selected = -1;
  undoStack = [];
  hover = null;
  drag = null;
  viewStartBeat = 0;
  clampView();
  refresh();
  switchSidebarPanel("track");
  setStatus("New chart. Place notes, then save it to tracks/charts/.");
}

/* ------------------------------- shell ------------------------------ */

function closeMenus() {
  for (const item of menuItems) {
    item.classList.remove("is-open");
    item.querySelector(".menu-trigger")?.setAttribute("aria-expanded", "false");
  }
}

function switchSidebarPanel(name) {
  if (appBody.classList.contains("is-sidebar-hidden")) {
    toggleSidebar(false);
  }

  for (const tab of sidebarTabs) {
    const active = tab.dataset.sidebarTarget === name;
    tab.classList.toggle("is-active", active);
    tab.setAttribute("role", "tab");
    tab.setAttribute("aria-selected", String(active));
  }
  for (const panel of sidebarPanels) {
    panel.hidden = panel.dataset.sidebarPanel !== name;
  }
}

function toggleSidebar(forceHidden = null) {
  const hidden =
    forceHidden === null
      ? !appBody.classList.contains("is-sidebar-hidden")
      : Boolean(forceHidden);
  appBody.classList.toggle("is-sidebar-hidden", hidden);
  sidebarToggleButton.textContent = hidden ? "Show sidebar" : "Hide sidebar";
  sidebarToggleButton.setAttribute("aria-pressed", hidden ? "false" : "true");
  window.requestAnimationFrame(resizeCanvas);
}

function handleMenuAction(action) {
  closeMenus();

  switch (action) {
    case "new":
      newChart();
      break;
    case "open":
      openOpenDialog();
      break;
    case "save":
      switchSidebarPanel("export");
      if (!currentChartName) {
        saveNameInput.focus();
        saveNameInput.select();
        setStatus("Choose a chart name, then press Save.");
      } else {
        saveServerChart();
      }
      break;
    case "refresh":
      refreshServerLists().catch((error) =>
        setStatus(`Refresh failed: ${error.message}`, true),
      );
      break;
    case "import":
      openOpenDialog();
      chartFileInput.click();
      break;
    case "media":
      openMediaDialog();
      break;
    case "load-audio":
      setMusicSourceType("audio", { clearPreview: false });
      openMediaDialog("audio");
      audioFileInput.click();
      break;
    case "focus-music":
      setMusicSourceType("score", { clearPreview: false });
      openMediaDialog("music");
      break;
    case "clear-music":
      clearMusicSource();
      break;
    case "download":
      downloadChart();
      break;
    case "copy":
      copyChart();
      break;
    case "undo":
      undo();
      break;
    case "delete-note":
      deleteSelected();
      break;
    case "clear-notes":
      clearNotes();
      break;
    case "toggle-sidebar":
      toggleSidebar();
      break;
    case "zoom-in":
      setZoom(0.5);
      break;
    case "zoom-out":
      setZoom(2);
      break;
    case "toggle-loop":
      loopEnabledInput.checked = !loopEnabledInput.checked;
      loopEnabledInput.dispatchEvent(new Event("change", { bubbles: true }));
      break;
    default:
      break;
  }
}

/* ------------------------------ listeners --------------------------- */

for (const item of menuItems) {
  const trigger = item.querySelector(".menu-trigger");
  const popover = item.querySelector(".menu-popover");

  trigger.setAttribute("aria-haspopup", "true");
  trigger.setAttribute("aria-expanded", "false");
  trigger.addEventListener("click", (event) => {
    event.stopPropagation();
    const wasOpen = item.classList.contains("is-open");
    closeMenus();
    item.classList.toggle("is-open", !wasOpen);
    trigger.setAttribute("aria-expanded", String(!wasOpen));
  });

  popover?.addEventListener("click", (event) => event.stopPropagation());
}

for (const button of document.querySelectorAll("[data-menu-action]")) {
  button.addEventListener("click", () => handleMenuAction(button.dataset.menuAction));
}

for (const tab of sidebarTabs) {
  tab.addEventListener("click", () => switchSidebarPanel(tab.dataset.sidebarTarget));
}

sidebarToggleButton.addEventListener("click", () => toggleSidebar());
openDialogCloseButton.addEventListener("click", closeOpenDialog);
openDialogCancelButton.addEventListener("click", closeOpenDialog);
document.querySelector("[data-close-open]")?.addEventListener("click", closeOpenDialog);
mediaDialogCloseButton.addEventListener("click", closeMediaDialog);
mediaDialogDoneButton.addEventListener("click", closeMediaDialog);
document.querySelector("[data-close-media]")?.addEventListener("click", closeMediaDialog);
document.addEventListener("click", closeMenus);
document.addEventListener("keydown", (event) => {
  if (event.key !== "Escape") return;
  closeMenus();
  if (!openDialog.hidden) closeOpenDialog();
  if (!mediaDialog.hidden) closeMediaDialog();
});

playButton.addEventListener("click", togglePlayback);
stopButton.addEventListener("click", stopPlayback);
zoomInButton.addEventListener("click", () => setZoom(0.5));
zoomOutButton.addEventListener("click", () => setZoom(2));
undoButton.addEventListener("click", undo);
clearButton.addEventListener("click", clearNotes);
downloadButton.addEventListener("click", downloadChart);
copyButton.addEventListener("click", copyChart);

seekBarEl.addEventListener("pointerdown", beginScrub);
seekBarEl.addEventListener("pointermove", moveScrub);
seekBarEl.addEventListener("pointerup", endScrub);
seekBarEl.addEventListener("pointercancel", endScrub);
seekBarEl.addEventListener("keydown", (event) => {
  const duration = getDurationMs();
  const step = event.shiftKey ? 5000 : 1000;
  let target = null;

  if (event.key === "ArrowLeft") target = currentMs() - step;
  else if (event.key === "ArrowRight") target = currentMs() + step;
  else if (event.key === "Home") target = 0;
  else if (event.key === "End") target = duration;

  if (target === null) return;
  event.preventDefault();
  seekMs(clamp(target, 0, duration));
});

for (const radio of musicSourceRadios) {
  radio.addEventListener("change", () => {
    if (!radio.checked) return;
    setMusicSourceType(radio.value);
    const label = radio.value === "audio" ? "audio file" : radio.value === "score" ? "synthesized score" : "none (demo)";
    setStatus(`Music source set to ${label}.`);
  });
}

tapBpmButton.addEventListener("click", handleTapBpm);
offsetMinus10Button.addEventListener("click", () => nudgeOffset(-10));
offsetMinus1Button.addEventListener("click", () => nudgeOffset(-1));
offsetPlus1Button.addEventListener("click", () => nudgeOffset(1));
offsetPlus10Button.addEventListener("click", () => nudgeOffset(10));
setLoopStartButton.addEventListener("click", setLoopStartFromPlayhead);
setLoopEndButton.addEventListener("click", setLoopEndFromPlayhead);
clearLoopButton.addEventListener("click", clearLoop);
addAnchorButton.addEventListener("click", addAnchorAtPlayhead);
fillAnchorsButton.addEventListener("click", () => fillAnchorsFromGrid(true));

timingModeSelect.addEventListener("change", () => {
  if (timingMode() === "anchored" && anchors.length < 2) {
    fillAnchorsFromGrid(false);
  }
  updateTimingModeUI();
  refresh();
});

loopEnabledInput.addEventListener("change", () => {
  if (loopEnabledInput.checked && !loopRange()) {
    setStatus("Loop needs A < B and a non-zero range.", true);
  }
  draw();
});

for (const input of [loopStartInput, loopEndInput]) {
  input.addEventListener("input", draw);
}

introInput.addEventListener("input", updateOffsetDisplay);

audioFileInput.addEventListener("change", uploadAudioFile);
musicJsonFileInput.addEventListener("change", uploadMusicJson);
chartFileInput.addEventListener("change", importChart);
chartSelect.addEventListener("change", updateChartMeta);
openChartButton.addEventListener("click", openServerChart);
refreshChartsButton.addEventListener("click", () => {
  refreshServerLists().catch((error) => setStatus(`Refresh failed: ${error.message}`, true));
});
saveChartButton.addEventListener("click", saveServerChart);

for (const input of [bpmInput, beatsInput, introInput, durationInput]) {
  input.addEventListener("input", () => {
    clampView();
    refresh();
    draw();
  });
}

titleInput.addEventListener("input", updateValidation);

for (const input of [audioPathInput, musicFileInput]) {
  input.addEventListener("input", () => {
    updateValidation();
    updateSelectedSummary();
  });
}

toolSelect.addEventListener("change", () => {
  drag = null;
  draw();
});

snapSelect.addEventListener("change", () => {
  drag = null;
  draw();
});

window.addEventListener("keydown", (event) => {
  if (event.defaultPrevented) return;

  const target = event.target;
  const typing =
    target instanceof HTMLElement &&
    (target.tagName === "INPUT" || target.tagName === "TEXTAREA" || target.tagName === "SELECT" || target.isContentEditable);
  const onButton = target instanceof HTMLElement && target.tagName === "BUTTON";

  if (event.code === "Space" && !typing && !onButton) {
    event.preventDefault();
    togglePlayback();
    return;
  }

  if ((event.key === "Delete" || event.key === "Backspace") && !typing) {
    event.preventDefault();
    deleteSelected();
    return;
  }

  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "z") {
    event.preventDefault();
    undo();
    return;
  }

  if (!typing && (event.key === "ArrowLeft" || event.key === "ArrowRight")) {
    event.preventDefault();
    const step = event.shiftKey ? 4 : 1;
    const direction = event.key === "ArrowRight" ? 1 : -1;
    const beat = clamp(snapBeat(msToBeat(currentMs())) + direction * step, 0, durationBeats());
    seekMs(beatToMs(beat));
  }
});

new ResizeObserver(resizeCanvas).observe(canvas);

/* -------------------------------- boot ------------------------------ */

function frame() {
  if (isPlaying()) {
    const loop = loopRange();
    if (loop && currentMs() >= loop.endMs) {
      startPlaybackAt(loop.startMs);
    }
  }

  if (isPlaying() && currentMs() >= getDurationMs()) {
    pausePlayback();
    silentBaseMs = getDurationMs();
    if (clock) clock.seek(getDurationMs());
  }

  if (isPlaying()) {
    const beat = msToBeat(currentMs());
    if (beat < viewStartBeat || beat > viewStartBeat + visibleBeats * 0.82) {
      viewStartBeat = clamp(beat - visibleBeats * 0.25, 0, maxViewStart());
    }
  }

  drawPlayheadOnly();
  updateClockLabel();
  updateSeekbar();
  requestAnimationFrame(frame);
}

let lastClockText = "";

function updateClockLabel() {
  const ms = Math.max(0, currentMs());
  const text =
    `${(ms / 1000).toFixed(3)}s / ${(getDurationMs() / 1000).toFixed(3)}s` +
    ` · beat ${Math.max(0, msToBeat(ms)).toFixed(2)}`;
  if (text === lastClockText) return;
  lastClockText = text;
  clockEl.textContent = text;
}

// The full redraw is cheap for a chart editor, but redrawing every frame is
// unnecessary while idle. This redraws when the playhead or viewport moves.
let lastDrawnMs = null;
let lastDrawnStart = null;
let lastDrawnVisible = null;

function drawPlayheadOnly() {
  const ms = currentMs();
  if (ms === lastDrawnMs && viewStartBeat === lastDrawnStart && visibleBeats === lastDrawnVisible) {
    return;
  }
  lastDrawnMs = ms;
  lastDrawnStart = viewStartBeat;
  lastDrawnVisible = visibleBeats;
  draw();
}

function unlockAudio() {
  ensureAudioContext().catch(() => {});
  window.removeEventListener("pointerdown", unlockAudio, true);
  window.removeEventListener("keydown", unlockAudio, true);
}

window.addEventListener("pointerdown", unlockAudio, true);
window.addEventListener("keydown", unlockAudio, true);

sidebarToggleButton.setAttribute("aria-pressed", "true");
for (const tab of sidebarTabs) {
  tab.setAttribute("role", "tab");
  tab.setAttribute("aria-selected", String(tab.classList.contains("is-active")));
}
if (window.matchMedia("(max-width: 760px)").matches) {
  toggleSidebar(true);
}
resizeCanvas();
refresh();
updateTransport();
updateTimingModeUI();
updateMusicSourceFields();
updateSelectedSummary();
updateSeekbar();
refreshServerLists()
  .then(() => setStatus("Connected. Open a saved chart or start placing notes."))
  .catch((error) => setStatus(`Backend unavailable: ${error.message}`, true));
requestAnimationFrame(frame);
