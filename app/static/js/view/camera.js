const COLORS = {
  left: "#3E6FF4",
  right: "#EF6A5B",
};

// A downward flick also starts an optimistic hold (like a keydown). Hide that
// hold state until it has lasted long enough that it is a real Hold, otherwise
// every tap would flash "Holding" and look like a mis-detected hold.
const HOLD_DISPLAY_DELAY_MS = 200;

function emptyStatus() {
  return { tapUntil: 0, holdSince: null };
}

/**
 * Camera view: layout and overlay only. Stream acquisition lives in
 * infra/camera/capture.js and is joined by client/session.js.
 */
export class CameraView {
  constructor({ dock, card, video, canvas, badge, upperState, lowerState }) {
    this.dock = dock;
    this.card = card;
    this.video = video;
    this.canvas = canvas;
    this.badge = badge;
    this.upperState = upperState;
    this.lowerState = lowerState;
    this.ctx = canvas.getContext("2d");
    this.status = { up: emptyStatus(), down: emptyStatus() };
  }

  showStream(aspectRatio, { mirrored = true } = {}) {
    if (aspectRatio) this.card.style.aspectRatio = aspectRatio;
    this.card.hidden = false;
    this.card.classList.add("is-live");
    this.card.classList.toggle("is-mirrored", mirrored);
    if (this.dock) this.dock.hidden = false;
    if (this.badge) this.badge.textContent = "LIVE";
    this.updateStatus([]);
  }

  updateStatus(inputs = []) {
    const now = performance.now();
    for (const input of inputs) {
      const state = this.status[input.lane];
      if (!state) continue;
      if (input.kind === "tap") {
        state.tapUntil = now + 400;
      } else if (input.kind === "hold") {
        state.holdSince = input.active ? (state.holdSince ?? now) : null;
      }
    }
    this.renderStatus(now);
  }

  renderStatus(now = performance.now()) {
    for (const [lane, element] of [["up", this.upperState], ["down", this.lowerState]]) {
      const state = this.status[lane];
      const holding = Boolean(
        state && state.holdSince !== null && now - state.holdSince >= HOLD_DISPLAY_DELAY_MS,
      );
      const tapping = Boolean(state?.tapUntil && now < state.tapUntil);
      const active = holding || tapping;
      if (!element) continue;
      element.textContent = holding ? "Holding" : tapping ? "Tapping" : "";
      const row = element.closest(".camera-lane");
      if (row) row.classList.toggle("is-active", active);
    }
  }

  render(vision) {
    const { ctx, canvas } = this;
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    if (!vision) return;

    const trails = vision.trails ?? {};
    for (const side of ["left", "right"]) {
      const points = trails[side] ?? [];
      if (points.length < 2) continue;
      ctx.strokeStyle = COLORS[side];
      ctx.lineWidth = 3;
      ctx.lineCap = "round";
      for (let index = 1; index < points.length; index += 1) {
        const previous = points[index - 1];
        const current = points[index];
        ctx.globalAlpha = 0.2 + 0.8 * (index / (points.length - 1));
        ctx.beginPath();
        ctx.moveTo(previous[0] * canvas.width, previous[1] * canvas.height);
        ctx.lineTo(current[0] * canvas.width, current[1] * canvas.height);
        ctx.stroke();
      }
      ctx.globalAlpha = 1;

      const head = points[points.length - 1];
      ctx.fillStyle = COLORS[side];
      ctx.beginPath();
      ctx.arc(head[0] * canvas.width, head[1] * canvas.height, 3, 0, Math.PI * 2);
      ctx.fill();
    }

    for (const hand of vision.hands ?? []) {
      const [x1, y1, x2, y2] = hand.box;
      const color = COLORS[hand.side] ?? "#ffffff";
      const x = x1 * canvas.width;
      const y = y1 * canvas.height;
      const width = (x2 - x1) * canvas.width;
      const height = (y2 - y1) * canvas.height;

      ctx.strokeStyle = color;
      ctx.lineWidth = hand.active ? 3 : 2;
      ctx.globalAlpha = hand.active ? 1 : 0.72;
      ctx.strokeRect(x, y, width, height);
      ctx.globalAlpha = 1;

      const label = (hand.side ?? "").toUpperCase();
      if (!label) continue;
      ctx.font = "600 11px ui-monospace, SFMono-Regular, Consolas, monospace";
      const labelWidth = ctx.measureText(label).width + 8;
      const labelY = Math.max(0, y - 15);
      ctx.fillStyle = "rgba(10, 10, 10, 0.62)";
      ctx.fillRect(x, labelY, labelWidth, 14);
      ctx.fillStyle = color;
      ctx.fillText(label, x + 4, labelY + 10);
    }
  }

  clear() {
    this.ctx.clearRect(0, 0, this.canvas.width, this.canvas.height);
  }

  hide() {
    if (this.dock) this.dock.hidden = true;
    this.card.classList.remove("is-live");
    this.status = { up: emptyStatus(), down: emptyStatus() };
    this.renderStatus();
    this.clear();
  }
}
