/**
 * Built-in M0 track: no audio assets required.
 *
 * Generates a 120 BPM beat and bass loop to exercise charts, clock, and judging.
 * Real songs use decodeAudioData when a chart specifies "audio": "audio/xxx.ogg".
 */
export function createDemoTrack(context, {
  bpm = 120,
  beatsPerBar = 4,
  durationMs = 64000,
} = {}) {
  const sampleRate = context.sampleRate;
  const length = Math.max(1, Math.floor((durationMs / 1000) * sampleRate));
  const buffer = context.createBuffer(1, length, sampleRate);
  const data = buffer.getChannelData(0);

  const beatSec = 60 / bpm;
  const totalBeats = Math.ceil((durationMs / 1000) / beatSec);
  const roots = [110, 87.31, 98, 130.81]; // A2 / F2 / G2 / C3

  for (let beat = 0; beat < totalBeats; beat += 1) {
    const start = beat * beatSec;
    const bar = Math.floor(beat / beatsPerBar);
    const inBar = beat % beatsPerBar;
    const root = roots[bar % roots.length];

    // A short high click on every beat for timing reference.
    addTone(data, sampleRate, start, 0.045, inBar === 0 ? 1800 : 1300, 0.22, "click");

    if (inBar === 0 || inBar === 2) {
      addTone(data, sampleRate, start, 0.18, 65, 0.55, "kick");
      addTone(data, sampleRate, start, 0.42, root, 0.20, "bass");
    } else {
      addNoise(data, sampleRate, start, 0.035, 0.05);
      addTone(data, sampleRate, start, 0.24, root * 1.5, 0.09, "bass");
    }
  }

  normalize(data, 0.8);
  return buffer;
}

/**
 * Charts without a real audio file may carry a "music" score. Each part is a
 * list of [startBeat, durationBeats, noteName] events rendered with a tiny
 * oscillator synth, so the chart and its soundtrack stay in the same JSON.
 *
 * A chart with neither audio nor music falls back to the metronome demo track.
 */
export function createChartTrack(context, chart) {
  const music = chart?.music;
  if (!music || !Array.isArray(music.parts) || music.parts.length === 0) {
    return createDemoTrack(context, {
      bpm: chart?.bpm ?? 120,
      beatsPerBar: chart?.beats_per_bar ?? 4,
      durationMs: chart?.duration_ms ?? 64000,
    });
  }

  const bpm = Number(music.bpm ?? chart.bpm ?? 120);
  const durationMs = Math.max(1000, Number(chart.duration_ms) || 60000);
  const beatSec = 60 / Math.max(1, bpm);
  const sampleRate = context.sampleRate;
  const length = Math.max(1, Math.floor((durationMs / 1000) * sampleRate));
  const buffer = context.createBuffer(1, length, sampleRate);
  const data = buffer.getChannelData(0);

  for (const part of music.parts) {
    const timbre = TIMBRES[part.timbre] ? part.timbre : "pluck";
    const gain = clamp(Number(part.gain ?? 0.2), 0, 1);

    for (const event of Array.isArray(part.notes) ? part.notes : []) {
      if (!Array.isArray(event) || event.length < 3) continue;

      const startBeat = Number(event[0]);
      const durationBeats = Number(event[1]);
      const frequency = noteFrequency(event[2]);
      if (!Number.isFinite(startBeat) || !Number.isFinite(durationBeats) || !frequency) continue;
      if (durationBeats <= 0) continue;

      addVoice(
        data,
        sampleRate,
        startBeat * beatSec,
        durationBeats * beatSec,
        frequency,
        gain,
        TIMBRES[timbre],
      );
    }
  }

  softLowPass(data, sampleRate, 4600);
  normalize(data, 0.82);
  return buffer;
}

const TIMBRES = {
  bass: {
    attack: 90,
    decay: 1.15,
    harmonicDecay: 0.8,
    release: 0.08,
    highCutoff: 1200,
    harmonics: [[1, 1], [2, 0.18], [3, 0.05]],
  },
  pluck: {
    attack: 220,
    decay: 3.6,
    harmonicDecay: 1.2,
    release: 0.05,
    highCutoff: 3800,
    harmonics: [[1, 1], [2, 0.25], [3, 0.09], [4, 0.03]],
  },
  bell: {
    attack: 180,
    decay: 1.45,
    harmonicDecay: 1.1,
    release: 0.06,
    highCutoff: 2800,
    inharmonicity: 0.0001,
    harmonics: [[1, 1], [2, 0.22], [3, 0.07], [4, 0.02]],
  },
  piano: {
    attack: 90,
    decay: 1.1,
    harmonicDecay: 0.9,
    release: 0.12,
    highCutoff: 3000,
    inharmonicity: 0.00012,
    detune: 0.0005,
    subOctave: 0.16,
    harmonics: [[1, 1], [2, 0.34], [3, 0.14], [4, 0.04]],
  },
  pad: {
    attack: 9,
    decay: 0,
    release: 0.35,
    sustained: true,
    highCutoff: 2200,
    harmonics: [[1, 0.9], [2, 0.1], [3, 0.04]],
  },
};

const NOTE_SEMITONES = { C: 0, D: 2, E: 4, F: 5, G: 7, A: 9, B: 11 };

function noteFrequency(name) {
  if (typeof name !== "string") return 0;
  const match = /^([A-Ga-g])([#b]?)(-?\d+)$/.exec(name.trim());
  if (!match) return 0;

  const base = NOTE_SEMITONES[match[1].toUpperCase()];
  const accidental = match[2] === "#" ? 1 : match[2] === "b" ? -1 : 0;
  const octave = Number(match[3]);
  const midi = (octave + 1) * 12 + base + accidental;
  return 440 * 2 ** ((midi - 69) / 12);
}

function addVoice(data, sampleRate, startSec, durationSec, frequency, gain, timbre) {
  const start = Math.floor(startSec * sampleRate);
  const length = Math.min(
    Math.floor(durationSec * sampleRate),
    Math.max(0, data.length - start),
  );
  if (length <= 0) return;

  const releaseSamples = Math.max(1, Math.floor(timbre.release * sampleRate));
  // High piano notes are pulled back so D#7 rings instead of biting.
  const registerGain = frequency > 900 ? Math.sqrt(900 / frequency) : 1;
  const cutoff = timbre.highCutoff ?? 6000;
  const inharmonicity = timbre.inharmonicity ?? 0;

  const partials = timbre.harmonics.map(([harmonic, amplitude]) => {
    const partialFreq = frequency * harmonic * (1 + inharmonicity * harmonic * harmonic);
    const omega = Math.PI * 2 * partialFreq;
    const rolloff = 1 / Math.sqrt(1 + (partialFreq / cutoff) ** 4);
    const decay = timbre.sustained
      ? 0
      : timbre.decay + (timbre.harmonicDecay ?? 0) * (harmonic - 1);
    return {
      omega,
      detuneOmega: harmonic === 1 && timbre.detune ? omega * (1 + timbre.detune) : 0,
      amplitude: amplitude * rolloff,
      decay,
    };
  });

  // A quiet octave-below resonance gives the high piano notes a rounder
  // "body" instead of a thin high beep.
  if (timbre.subOctave && frequency > 1500) {
    partials.push({
      omega: Math.PI * frequency,
      detuneOmega: 0,
      amplitude: timbre.subOctave,
      decay: timbre.sustained ? 0 : timbre.decay * 0.85,
    });
  }

  const attackRate = frequency > 1500 ? timbre.attack * 0.7 : timbre.attack;
  for (let i = 0; i < length; i += 1) {
    const t = i / sampleRate;
    const attack = 1 - Math.exp(-t * attackRate);
    const release = Math.min(1, (length - i) / releaseSamples);

    let sample = 0;
    for (const partial of partials) {
      const envelope = partial.decay ? Math.exp(-t * partial.decay) : 1;
      const primary = Math.sin(partial.omega * t);
      const beating = partial.detuneOmega ? Math.sin(partial.detuneOmega * t) * 0.32 : 0;
      sample += (primary + beating) * partial.amplitude * envelope;
    }

    data[start + i] += sample * attack * release * registerGain * gain;
  }
}

function softLowPass(data, sampleRate, cutoffHz) {
  const dt = 1 / sampleRate;
  const rc = 1 / (Math.PI * 2 * cutoffHz);
  const alpha = dt / (rc + dt);
  let previous = 0;
  for (let i = 0; i < data.length; i += 1) {
    previous += alpha * (data[i] - previous);
    data[i] = previous;
  }
}

function clamp(value, min, max) {
  if (!Number.isFinite(value)) return min;
  return Math.min(max, Math.max(min, value));
}

function addTone(data, sampleRate, startSec, durationSec, frequency, amplitude, kind) {
  const start = Math.floor(startSec * sampleRate);
  const length = Math.floor(durationSec * sampleRate);
  const twoPi = Math.PI * 2;

  for (let i = 0; i < length; i += 1) {
    const index = start + i;
    if (index >= data.length) break;

    const t = i / sampleRate;
    let envelope;
    if (kind === "kick") envelope = Math.exp(-t * 24);
    else if (kind === "bass") envelope = Math.exp(-t * 5) * (1 - Math.exp(-t * 120));
    else envelope = Math.exp(-t * 75);

    data[index] += Math.sin(twoPi * frequency * t) * amplitude * envelope;
  }
}

function addNoise(data, sampleRate, startSec, durationSec, amplitude) {
  const start = Math.floor(startSec * sampleRate);
  const length = Math.floor(durationSec * sampleRate);

  for (let i = 0; i < length; i += 1) {
    const index = start + i;
    if (index >= data.length) break;

    const t = i / sampleRate;
    data[index] += (Math.random() * 2 - 1) * amplitude * Math.exp(-t * 90);
  }
}

function normalize(data, targetPeak) {
  let peak = 0;
  for (let i = 0; i < data.length; i += 1) {
    const value = Math.abs(data[i]);
    if (value > peak) peak = value;
  }
  if (!peak) return;

  const gain = targetPeak / peak;
  for (let i = 0; i < data.length; i += 1) data[i] *= gain;
}
