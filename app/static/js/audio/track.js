export function createTrackLoader(createChartTrack) {
  let context = null;
  let buffer = null;
  let bufferPath = "";

  async function ensureContext() {
    const Context = window.AudioContext || window.webkitAudioContext;
    if (!Context) throw new Error("This browser does not support WebAudio");
    if (!context) context = new Context();
    if (context.state === "suspended") await context.resume();
    return context;
  }

  function musicScore(chart) {
    return chart.music && typeof chart.music === "object" ? chart.music : null;
  }

  async function load(chart, chartPath) {
    // A restart should not re-fetch or re-decode the same track.
    if (buffer && bufferPath === chartPath) return buffer;

    let next;
    if (!chart.audio) {
      next = createChartTrack(context, {
        ...chart,
        music: musicScore(chart),
      });
    } else {
      const response = await fetch(chart.audio);
      if (!response.ok) {
        throw new Error(`Failed to load audio: ${response.status} ${response.statusText}`);
      }
      next = await context.decodeAudioData(await response.arrayBuffer());
    }

    buffer = next;
    bufferPath = chartPath;
    return buffer;
  }

  return { ensureContext, load };
}
