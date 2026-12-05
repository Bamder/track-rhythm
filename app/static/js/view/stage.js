import { TICK_MS } from "../config.js";

export const STAGE_WIDTH = 1280;
export const STAGE_HEIGHT = 720;
export const HIT_X = 180;
export const LANE_Y = { up: 310, down: 512 };
export const NOTE_R = 20;
export const PX_PER_MS = 0.6;

const LANE_COLOR = { up: "#3E6FF4", down: "#EF6A5B" };
const PAPER = "#FBF8F1";
const PAPER_HI = "#FFFEFB";
const INK = "#2A2620";
const MUTED = "#A79C8B";

const GRADE_COLOR = {
  EP: "#C08A1E",
  Perfect: "#2F8F83",
  Great: "#3F6FA8",
  Miss: "#A79C8B",
  HOLD: "#4E7A3E",
  BREAK: "#C2564A",
};

const HIT_FX_MS = 360;

export class Stage {
  constructor(canvas) {
    this.canvas = canvas;
    this.ctx = canvas.getContext("2d");
    this.dpr = Math.min(2, window.devicePixelRatio || 1);

    canvas.width = Math.round(STAGE_WIDTH * this.dpr);
    canvas.height = Math.round(STAGE_HEIGHT * this.dpr);
    this.ctx.setTransform(this.dpr, 0, 0, this.dpr, 0, 0);

    this.flash = { up: -Infinity, down: -Infinity };
    this.hits = [];
  }

  reset() {
    this.flash = { up: -Infinity, down: -Infinity };
    this.hits = [];
    this.clear();
  }

  // Called on every key press, hit or miss; note misses never trigger it.
  flashLane(lane) {
    this.flash[lane] = performance.now();
  }

  // Hit effects appear where the note was struck, not on the fixed judgment line.
  addHit(grade, lane, deltaTicks = 0) {
    this.hits.push({
      grade,
      lane,
      x: HIT_X - deltaTicks * TICK_MS * PX_PER_MS,
      at: performance.now(),
    });
  }

  clear() {
    const { ctx } = this;
    ctx.fillStyle = PAPER;
    ctx.fillRect(0, 0, STAGE_WIDTH, STAGE_HEIGHT);
  }

  render({ songMs, notes, nowMs }) {
    this.clear();

    this.drawLanes(nowMs);
    this.drawHitLine();
    this.drawHoldBodies(songMs, notes);
    this.drawNoteCircles(songMs, notes);
    this.drawTargets(nowMs);
    this.drawHits(nowMs);
  }

  drawLanes(nowMs) {
    const { ctx } = this;

    for (const lane of ["up", "down"]) {
      const y = LANE_Y[lane];
      const color = LANE_COLOR[lane];
      const age = nowMs - this.flash[lane];

      // A faint horizontal band on a key press
      if (age >= 0 && age < 220) {
        ctx.save();
        ctx.globalAlpha = (1 - age / 220) * 0.1;
        ctx.fillStyle = color;
        ctx.fillRect(0, y - 46, STAGE_WIDTH, 92);
        ctx.restore();
      }

      // Lane: a single straight line
      ctx.save();
      ctx.strokeStyle = color;
      ctx.globalAlpha = 0.3;
      ctx.lineWidth = 1.5;
      ctx.beginPath();
      ctx.moveTo(0, y + 0.5);
      ctx.lineTo(STAGE_WIDTH, y + 0.5);
      ctx.stroke();
      ctx.restore();

      // Ruler ticks along the line, nearly paper texture
      ctx.save();
      ctx.strokeStyle = "rgba(42, 38, 32, 0.1)";
      ctx.lineWidth = 1;
      ctx.beginPath();
      for (let x = 60; x < STAGE_WIDTH; x += 100) {
        ctx.moveTo(x + 0.5, y - 7);
        ctx.lineTo(x + 0.5, y - 1);
      }
      ctx.stroke();
      ctx.restore();

      // Key hint on the left
      ctx.save();
      ctx.fillStyle = MUTED;
      ctx.font = "600 12px ui-monospace, SFMono-Regular, Consolas, monospace";
      ctx.textAlign = "center";
      ctx.fillText(lane === "up" ? "F" : "J", 34, y - 18);
      ctx.restore();
    }
  }

  drawHitLine() {
    const { ctx } = this;
    const top = 168;
    const bottom = 648;

    ctx.save();
    ctx.strokeStyle = "rgba(42, 38, 32, 0.16)";
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(HIT_X + 0.5, top);
    ctx.lineTo(HIT_X + 0.5, bottom);
    ctx.stroke();

    // Short caps at both ends of the judgment line
    ctx.strokeStyle = "rgba(42, 38, 32, 0.24)";
    ctx.beginPath();
    ctx.moveTo(HIT_X - 6, top);
    ctx.lineTo(HIT_X + 6, top);
    ctx.moveTo(HIT_X - 6, bottom);
    ctx.lineTo(HIT_X + 6, bottom);
    ctx.stroke();
    ctx.restore();
  }

  // Hollow judgment ring where each lane meets the line
  drawTargets(nowMs) {
    const { ctx } = this;

    for (const lane of ["up", "down"]) {
      const y = LANE_Y[lane];
      const color = LANE_COLOR[lane];
      const age = nowMs - this.flash[lane];
      const k = age >= 0 && age < 260 ? 1 - age / 260 : 0;
      const radius = 29 + k * 5;

      ctx.save();
      ctx.strokeStyle = color;
      ctx.globalAlpha = 0.32 + k * 0.5;
      ctx.lineWidth = 1.5;
      ctx.beginPath();
      ctx.arc(HIT_X, y, radius, 0, Math.PI * 2);
      ctx.stroke();

      // Small ticks above and below, like a reticle
      ctx.globalAlpha = 0.2 + k * 0.45;
      ctx.beginPath();
      ctx.moveTo(HIT_X, y - 42);
      ctx.lineTo(HIT_X, y - 34);
      ctx.moveTo(HIT_X, y + 34);
      ctx.lineTo(HIT_X, y + 42);
      ctx.stroke();
      ctx.restore();
    }
  }

  drawHoldBodies(songMs, notes) {
    const { ctx } = this;

    for (const note of notes) {
      if (note.type !== "hold" || note.state === "done") continue;

      const headX = HIT_X + (note.timeMs - songMs) * PX_PER_MS;
      const tailX = HIT_X + (note.endMs - songMs) * PX_PER_MS;
      const head = note.state === "holding" ? HIT_X : headX;

      if (tailX < HIT_X - 40 || head > STAGE_WIDTH + 80) continue;

      const color = LANE_COLOR[note.lane];
      const active = note.state === "holding";
      const y = LANE_Y[note.lane];
      const x1 = Math.min(head, tailX);
      const x2 = Math.max(head, tailX);
      const half = 13;
      const top = y - half;
      const bottom = y + half;

      ctx.save();

      // Clear the Hold interior: no lane line or ticks inside this span
      ctx.fillStyle = PAPER;
      ctx.fillRect(x1, top, x2 - x1, half * 2);

      // A soft colored band keeps a long Hold readable after its head is hit.
      ctx.globalAlpha = active ? 0.16 : 0.09;
      ctx.fillStyle = color;
      ctx.fillRect(x1, top, x2 - x1, half * 2);

      // Hold edges, with no center line
      ctx.globalAlpha = active ? 1 : 0.7;
      ctx.strokeStyle = color;
      ctx.lineWidth = 2;
      ctx.lineCap = "butt";
      ctx.setLineDash([7, 6]);
      ctx.beginPath();
      ctx.moveTo(x1, top + 0.5);
      ctx.lineTo(x2, top + 0.5);
      ctx.moveTo(x1, bottom - 0.5);
      ctx.lineTo(x2, bottom - 0.5);
      ctx.stroke();

      // Persistent dot at the judgment line while the Hold is active.
      if (active) {
        ctx.setLineDash([]);
        ctx.globalAlpha = 0.9;
        ctx.fillStyle = color;
        ctx.beginPath();
        ctx.arc(HIT_X, y, 6, 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.restore();
    }
  }

  drawNoteCircles(songMs, notes) {
    for (const note of notes) {
      if (note.state === "done") continue;

      const headX = HIT_X + (note.timeMs - songMs) * PX_PER_MS;
      const tailX = note.type === "hold"
        ? HIT_X + (note.endMs - songMs) * PX_PER_MS
        : headX;

      if (headX < -60 && tailX < -60) continue;
      if (headX > STAGE_WIDTH + 80 && tailX > STAGE_WIDTH + 80) continue;

      const color = LANE_COLOR[note.lane];
      const y = LANE_Y[note.lane];

      if (note.type === "hold") {
        // The head disappears once hit, leaving only the tail and Hold edges
        if (note.state !== "holding") {
          this.drawCircle(headX, y, NOTE_R, color, 1);
        }
        if (tailX > HIT_X - NOTE_R) {
          this.drawCircle(tailX, y, NOTE_R, color, 0.9);
        }
      } else {
        this.drawCircle(headX, y, NOTE_R, color, 1);
      }
    }
  }

  drawCircle(x, y, radius, color, alpha) {
    const { ctx } = this;

    ctx.save();
    ctx.globalAlpha = alpha;

    // Paper fill so the note covers the lane line
    ctx.beginPath();
    ctx.arc(x, y, radius, 0, Math.PI * 2);
    ctx.fillStyle = PAPER_HI;
    ctx.fill();

    ctx.lineWidth = 2.4;
    ctx.strokeStyle = color;
    ctx.stroke();

    ctx.beginPath();
    ctx.arc(x, y, 3.4, 0, Math.PI * 2);
    ctx.fillStyle = color;
    ctx.fill();

    ctx.restore();
  }

  // Local hit effect: ring + four ticks + center dot
  drawHits(nowMs) {
    const { ctx } = this;

    this.hits = this.hits.filter((hit) => nowMs - hit.at < HIT_FX_MS);

    for (const hit of this.hits) {
      const age = nowMs - hit.at;
      const progress = age / HIT_FX_MS;
      const color = GRADE_COLOR[hit.grade] ?? INK;
      const y = LANE_Y[hit.lane];
      const radius = 16 + progress * 32;
      const alpha = Math.max(0, 1 - progress);

      ctx.save();
      ctx.strokeStyle = color;

      ctx.globalAlpha = alpha * 0.9;
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.arc(hit.x, y, radius, 0, Math.PI * 2);
      ctx.stroke();

      ctx.globalAlpha = alpha * 0.7;
      ctx.lineWidth = 1.5;
      ctx.beginPath();
      for (let i = 0; i < 4; i += 1) {
        const angle = Math.PI / 4 + (i * Math.PI) / 2;
        const inner = radius + 4;
        const outer = radius + 11;
        ctx.moveTo(hit.x + Math.cos(angle) * inner, y + Math.sin(angle) * inner);
        ctx.lineTo(hit.x + Math.cos(angle) * outer, y + Math.sin(angle) * outer);
      }
      ctx.stroke();

      ctx.globalAlpha = alpha;
      ctx.fillStyle = color;
      ctx.beginPath();
      ctx.arc(hit.x, y, 3.5 * (1 - progress) + 1, 0, Math.PI * 2);
      ctx.fill();
      ctx.restore();
    }
  }
}
