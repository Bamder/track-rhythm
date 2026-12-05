export function createDebug({ element, getStatus }) {
  let fps = 0;
  let frames = 0;
  let at = performance.now();
  let gestureFps = null;
  let lastCounters = null;
  let lastCountersAt = 0;

  function update(audioMs, now) {
    frames += 1;
    if (now - at >= 500) {
      fps = (frames * 1000) / (now - at);
      frames = 0;
      at = now;

      const counters = window.__gestureDebug;
      if (counters && lastCounters) {
        const seconds = (now - lastCountersAt) / 1000;
        if (seconds > 0) {
          gestureFps = {
            capture: (counters.capture - lastCounters.capture) / seconds,
            send: (counters.send - lastCounters.send) / seconds,
            vision: (counters.vision - lastCounters.vision) / seconds,
          };
        }
      }
      if (counters) {
        lastCounters = { ...counters };
        lastCountersAt = now;
      }
    }

    if (element.hidden) return;

    const { mode, socketReady, snapshot, lastSyncAt, lastSnapshotAt } = getStatus();
    const last = snapshot?.lastEvent;
    const rtt = lastSyncAt && lastSnapshotAt ? lastSnapshotAt - lastSyncAt : null;

    element.textContent =
      `mode ${mode}  ws ${socketReady ? "open" : "closed"}  audio ${audioMs.toFixed(0)}ms\n` +
      `tick ${snapshot?.tick ?? "n/a"}  pending ${snapshot?.pending ?? "n/a"}  fps ${fps.toFixed(1)}  ` +
      `rtt ${rtt == null ? "n/a" : rtt.toFixed(1) + "ms"}` +
      (gestureFps
        ? `\ngesture cap ${gestureFps.capture.toFixed(1)}  send ${gestureFps.send.toFixed(1)}  ` +
          `vision ${gestureFps.vision.toFixed(1)}/s`
        : "") +
      "\n" +
      (last
        ? `last ${last.kind} ${last.grade ?? "n/a"}  delta ${last.deltaTicks ?? "n/a"}t  note ${last.noteId ?? "n/a"}`
        : "last n/a") +
      `\nscore ${snapshot?.score ?? 0}  combo ${snapshot?.combo ?? 0}  ` +
      `resync ${snapshot?.resynced ? "yes" : "no"}`;
  }

  return { update };
}
