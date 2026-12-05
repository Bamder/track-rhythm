export class KeyboardInput {
  constructor(onKey) {
    this.onKey = onKey;
    this.enabled = false;
    this.held = { up: false, down: false };

    window.addEventListener("keydown", (event) => this.handleKeyDown(event));
    window.addEventListener("keyup", (event) => this.handleKeyUp(event));
    window.addEventListener("blur", () => this.releaseAll());
  }

  setEnabled(enabled) {
    this.enabled = Boolean(enabled);
  }

  laneFor(code) {
    if (code === "KeyF") return "up";
    if (code === "KeyJ") return "down";
    return null;
  }

  handleKeyDown(event) {
    const lane = this.laneFor(event.code);
    if (!lane) return;

    event.preventDefault();
    if (event.repeat || this.held[lane]) return;

    this.held[lane] = true;
    if (!this.enabled) return;
    this.onKey({ code: event.code, down: true });
  }

  handleKeyUp(event) {
    const lane = this.laneFor(event.code);
    if (!lane) return;

    event.preventDefault();
    if (!this.held[lane]) return;

    this.held[lane] = false;
    if (!this.enabled) return;
    this.onKey({ code: event.code, down: false });
  }

  releaseAll() {
    for (const lane of ["up", "down"]) {
      if (!this.held[lane]) continue;
      this.held[lane] = false;
      if (this.enabled) {
        this.onKey({
          code: lane === "up" ? "KeyF" : "KeyJ",
          down: false,
        });
      }
    }
  }
}
