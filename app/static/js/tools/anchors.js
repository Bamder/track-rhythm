import { SongClock } from "../audio/clock.js";

const TICK_HZ = 20;

const fileInput = document.getElementById("file");
const bpmInput = document.getElementById("bpm");
const beatsInput = document.getElementById("beats");
const playButton = document.getElementById("play");
const pauseButton = document.getElementById("pause");
const clearButton = document.getElementById("clear");
const exportButton = document.getElementById("export");
const listEl = document.getElementById("list");
const outputEl = document.getElementById("output");
const timeEl = document.getElementById("time");
const barEl = document.getElementById("bar");
const barMsEl = document.getElementById("bar-ms");
const statusEl = document.getElementById("status");
const fileNameEl = document.getElementById("file-name");

let audioContext = null;
let clock = null;
let buffer = null;
let anchors = [];

fileInput.addEventListener("change", loadFile);
playButton.addEventListener("click", play);
pauseButton.addEventListener("click", pause);
clearButton.addEventListener("click", clearAnchors);
exportButton.addEventListener("click", exportTiming);
window.addEventListener("keydown", handleKeyDown);
bpmInput.addEventListener("input", updateBarLength);
beatsInput.addEventListener("input", updateBarLength);

setInterval(updateClockDisplay, 100);
updateBarLength();
renderAnchors();

async function loadFile() {
  const file = fileInput.files?.[0];
  if (!file) return;

  fileNameEl.textContent = file.name;
  fileNameEl.classList.add("has-file");

  try {
    statusEl.textContent = "Decoding...";
    audioContext = audioContext || new (window.AudioContext || window.webkitAudioContext)();
    if (audioContext.state === "suspended") await audioContext.resume();

    const data = await file.arrayBuffer();
    buffer = await audioContext.decodeAudioData(data);

    clock = new SongClock(audioContext);
    clock.setBuffer(buffer);
    clock.pausedMs = 0;
    anchors = [];

    statusEl.textContent = `Loaded: ${file.name} (${(buffer.duration).toFixed(2)}s)`;
    renderAnchors();
    updateClockDisplay();
  } catch (error) {
    console.error(error);
    statusEl.textContent = `Load failed: ${error.message}`;
  }
}

function play() {
  if (!clock || !buffer) {
    statusEl.textContent = "Load an audio file first.";
    return;
  }
  if (clock.playing) return;

  const fromMs = clock.pausedMs >= clock.durationMs - 50 ? 0 : clock.pausedMs;
  clock.start(fromMs, 0.06);
  playButton.blur();
  statusEl.textContent = "Recording: press Space on the first beat of each bar.";
}

function pause() {
  if (!clock) return;
  clock.pause();
  statusEl.textContent = "Paused.";
  updateClockDisplay();
}

function clearAnchors() {
  if (clock) {
    clock.pause();
    clock.pausedMs = 0;
  }
  anchors = [];
  outputEl.value = "";
  statusEl.textContent = "Anchors cleared.";
  renderAnchors();
  updateClockDisplay();
}

function handleKeyDown(event) {
  const tag = event.target?.tagName;
  if (tag === "INPUT" || tag === "TEXTAREA") return;

  if (event.code === "Space") {
    event.preventDefault();
    if (tag === "BUTTON") event.target.blur();
    if (!clock?.playing) return;

    const audioMs = clock.songMs();
    if (audioMs < 0) return;

    anchors.push({
      bar: anchors.length,
      audio_ms: Math.round(audioMs),
    });
    renderAnchors();
    statusEl.textContent = `Recorded bar ${anchors.length - 1}`;
    return;
  }

  if (event.code === "Backspace") {
    event.preventDefault();
    if (!anchors.length) return;
    anchors.pop();
    renderAnchors();
    statusEl.textContent = "Removed the last anchor.";
  }
}

function renderAnchors() {
  listEl.replaceChildren();

  for (let index = 0; index < anchors.length; index += 1) {
    const anchor = anchors[index];
    const previous = anchors[index - 1];
    const delta = previous ? anchor.audio_ms - previous.audio_ms : null;

    const item = document.createElement("li");
    const left = document.createElement("span");
    const right = document.createElement("span");
    left.textContent = `bar ${anchor.bar}`;
    right.textContent = `${anchor.audio_ms}ms${delta == null ? "" : `  (+${delta})`}`;
    item.append(left, right);
    listEl.append(item);
  }

  barEl.textContent = String(anchors.length);
  updateBarLength();
}

function updateBarLength() {
  const bpm = Number(bpmInput.value) || 120;
  const beats = Number(beatsInput.value) || 4;
  barMsEl.textContent = `${Math.round((60000 / bpm) * beats)}ms`;
}

function updateClockDisplay() {
  if (!clock) {
    timeEl.textContent = "0.000s";
    return;
  }

  const songMs = clock.songMs();
  timeEl.textContent = `${(Math.max(0, songMs) / 1000).toFixed(3)}s`;

  if (clock.playing && songMs >= clock.durationMs + 50) {
    clock.pause();
    clock.pausedMs = clock.durationMs;
    statusEl.textContent = "Playback finished.";
  }
}

function exportTiming() {
  const bpm = Number(bpmInput.value) || 120;
  const beats = Number(beatsInput.value) || 4;
  const ticksPerBar = Math.max(1, Math.round(TICK_HZ * 60 / bpm * beats));

  for (let index = 1; index < anchors.length; index += 1) {
    if (anchors[index].audio_ms <= anchors[index - 1].audio_ms) {
      statusEl.textContent = `Anchor ${index} is not increasing. Please check.`;
      return;
    }
  }

  const timing = {
    mode: "anchored",
    bpm,
    beats_per_bar: beats,
    tick_hz: TICK_HZ,
    anchors: anchors.map((anchor, index) => ({
      bar: index,
      audio_ms: anchor.audio_ms,
    })),
  };

  outputEl.value = JSON.stringify({ timing }, null, 2);
  outputEl.focus();
  outputEl.select();
  statusEl.textContent = `Generated ${anchors.length} anchors (${ticksPerBar} ticks per bar).`;
}
