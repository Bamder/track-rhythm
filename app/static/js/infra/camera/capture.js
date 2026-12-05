const CAPTURE_FPS = 60;
const CAPTURE_MAX_SIDE = 640;
// Accept frames a little early: video-frame timestamps jitter around the
// nominal interval, and a strict comparison would drop every other 60 fps frame.
const CAPTURE_INTERVAL_TOLERANCE = 0.9;

/**
 * Camera infrastructure: media stream, frame sampling, mirroring and JPEG encoding.
 * It never touches layout or overlay DOM; that belongs to the view.
 *
 * Frames are paced by `requestVideoFrameCallback` when the browser supports it,
 * so we send one frame per decoded camera frame instead of sampling a fixed
 * timer (which duplicates or misses frames). The target fps still throttles
 * cameras that can deliver more than we need.
 */
export class CameraCapture {
  constructor({ video, fps = CAPTURE_FPS, maxSide = CAPTURE_MAX_SIDE, mirror = true }) {
    this.video = video;
    this.fps = Math.max(10, Math.min(Number(fps) || CAPTURE_FPS, 120));
    this.intervalMs = 1000 / this.fps;
    this.maxSide = maxSide;
    this.mirror = mirror;
    this.stream = null;
    this.timer = 0;
    this.frameCallback = 0;
    this.lastCapture = 0;
    this.onFrame = null;
    this.offscreen = document.createElement("canvas");
    this.encoding = false;
  }

  get running() {
    return Boolean(this.stream);
  }

  get aspectRatio() {
    const width = this.video.videoWidth;
    const height = this.video.videoHeight;
    return width && height ? `${width} / ${height}` : null;
  }

  async start(onFrame) {
    this.onFrame = onFrame;
    if (this.stream) return;

    this.stream = await navigator.mediaDevices.getUserMedia({
      video: {
        width: { ideal: 1280 },
        height: { ideal: 720 },
        frameRate: { ideal: this.fps },
        facingMode: "user",
      },
      audio: false,
    });

    this.video.srcObject = this.stream;
    if (!this.video.videoWidth) {
      await new Promise((resolve) => {
        if (this.video.readyState >= 1) {
          resolve(undefined);
          return;
        }
        this.video.addEventListener("loadedmetadata", resolve, { once: true });
      });
    }
    await this.video.play();
    this.lastCapture = 0;
    this.schedule();
  }

  schedule() {
    if (!this.stream) return;

    if (typeof this.video.requestVideoFrameCallback === "function") {
      this.frameCallback = this.video.requestVideoFrameCallback((now) => {
        this.frameCallback = 0;
        if (now - this.lastCapture >= this.intervalMs * CAPTURE_INTERVAL_TOLERANCE) {
          this.lastCapture = now;
          this.capture();
        }
        this.schedule();
      });
      return;
    }

    // Fallback for browsers without requestVideoFrameCallback.
    this.timer = window.setTimeout(() => {
      this.timer = 0;
      this.capture();
      this.schedule();
    }, this.intervalMs);
  }

  capture() {
    if (window.__gestureDebug) window.__gestureDebug.capture += 1;
    if (!this.stream || this.encoding || !this.onFrame || this.video.readyState < 2) return;

    const width = this.video.videoWidth;
    const height = this.video.videoHeight;
    if (!width || !height) return;

    const scale = Math.min(1, this.maxSide / Math.max(width, height));
    const targetWidth = Math.max(1, Math.round(width * scale));
    const targetHeight = Math.max(1, Math.round(height * scale));
    if (this.offscreen.width !== targetWidth || this.offscreen.height !== targetHeight) {
      this.offscreen.width = targetWidth;
      this.offscreen.height = targetHeight;
    }

    const context = this.offscreen.getContext("2d");
    context.save();
    if (this.mirror) {
      context.translate(targetWidth, 0);
      context.scale(-1, 1);
    }
    context.drawImage(this.video, 0, 0, targetWidth, targetHeight);
    context.restore();
    // Timestamp the actual video frame, not the moment JPEG encoding finishes.
    const capturedAt = performance.now();

    this.encoding = true;
    this.offscreen.toBlob(async (blob) => {
      try {
        if (blob && this.onFrame) {
          await this.onFrame({ type: "frame", image: blob, timeMs: capturedAt });
        }
      } catch (error) {
        console.error("camera frame error", error);
      } finally {
        this.encoding = false;
      }
    }, "image/jpeg", 0.62);
  }

  stop() {
    this.encoding = false;
    if (this.frameCallback && typeof this.video.cancelVideoFrameCallback === "function") {
      this.video.cancelVideoFrameCallback(this.frameCallback);
    }
    this.frameCallback = 0;
    if (this.timer) {
      window.clearTimeout(this.timer);
      this.timer = 0;
    }
    for (const track of this.stream?.getTracks() ?? []) {
      track.stop();
    }
    this.stream = null;
    this.video.srcObject = null;
  }
}
