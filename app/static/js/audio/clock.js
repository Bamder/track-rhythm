/**
 * Audio master clock.
 *
 * All game time comes from here; rAF/setInterval time is never accumulated.
 * Browsers with getOutputTimestamp return the time currently being heard;
 * otherwise fall back to currentTime - outputLatency.
 */
export class SongClock {
  constructor(context) {
    this.context = context;
    this.buffer = null;
    this.source = null;
    this.anchorCtx = 0;
    this.anchorSong = 0;
    this.pausedMs = 0;
    this.playing = false;
  }

  setBuffer(buffer) {
    this.buffer = buffer;
  }

  get durationMs() {
    return this.buffer ? this.buffer.duration * 1000 : 0;
  }

  start(fromMs = 0, leadSec = 0.06) {
    if (!this.buffer) throw new Error("Audio is not loaded yet.");

    this.stopSource();

    const source = this.context.createBufferSource();
    source.buffer = this.buffer;
    source.connect(this.context.destination);
    this.source = source;

    this.anchorCtx = this.context.currentTime + leadSec;
    this.anchorSong = Math.max(0, Math.min(fromMs, Math.max(0, this.durationMs - 1)));
    this.pausedMs = this.anchorSong;
    this.playing = true;

    source.start(this.anchorCtx, this.anchorSong / 1000);
  }

  stopSource() {
    if (!this.source) return;
    try {
      this.source.stop();
      this.source.disconnect();
    } catch {
      // Calling stop() on an already-finished source throws; ignore it.
    }
    this.source = null;
  }

  pause() {
    if (!this.playing) return;
    this.pausedMs = Math.max(0, this.songMs());
    this.stopSource();
    this.playing = false;
  }

  // Freeze the clock at an arbitrary song position without playing.
  seek(ms) {
    this.stopSource();
    this.playing = false;
    this.pausedMs = Math.max(0, Math.min(Number(ms) || 0, this.durationMs || 0));
  }

  stop() {
    this.stopSource();
    this.playing = false;
    this.pausedMs = this.durationMs;
  }

  songMs() {
    if (!this.playing) return this.pausedMs;
    return this.anchorSong + (this.heardContextTime() - this.anchorCtx) * 1000;
  }

  heardContextTime() {
    const context = this.context;

    if (typeof context.getOutputTimestamp === "function") {
      const timestamp = context.getOutputTimestamp();
      if (timestamp && timestamp.contextTime > 0 && timestamp.performanceTime > 0) {
        return timestamp.contextTime + (performance.now() - timestamp.performanceTime) / 1000;
      }
    }

    return context.currentTime - (context.outputLatency || 0);
  }
}
