/* Subtle synthesized UI sound effects via Web Audio API. Zero external audio files, zero CDN. */

const STORAGE_KEY = "kit-sound";
let ctx = null;

function audioContext() {
  if (typeof window === "undefined") return null;
  const Ctor = window.AudioContext || window.webkitAudioContext;
  if (!Ctor) return null;
  if (!ctx) ctx = new Ctor();
  if (ctx.state === "suspended") ctx.resume().catch(() => {});
  return ctx;
}

export function soundEnabled() {
  try {
    const saved = localStorage.getItem(STORAGE_KEY);
    if (saved === "off") return false;
    if (saved === "on") return true;
  } catch (_) { /* private mode */ }
  return true;
}

export function setSoundEnabled(on) {
  try { localStorage.setItem(STORAGE_KEY, on ? "on" : "off"); } catch (_) { /* private mode */ }
  if (on) playSound("tap", true);
}

function tone(ac, {freq, endFreq = freq, type = "sine", start = 0, duration = 0.08, gain = 0.045}) {
  const now = ac.currentTime + start;
  const osc = ac.createOscillator();
  const amp = ac.createGain();
  osc.type = type;
  osc.frequency.setValueAtTime(freq, now);
  if (endFreq !== freq) osc.frequency.exponentialRampToValueAtTime(Math.max(40, endFreq), now + duration);
  amp.gain.setValueAtTime(0.0001, now);
  amp.gain.linearRampToValueAtTime(gain, now + 0.006);
  amp.gain.exponentialRampToValueAtTime(0.0001, now + duration);
  osc.connect(amp);
  amp.connect(ac.destination);
  osc.start(now);
  osc.stop(now + duration + 0.01);
}

export function playSound(kind = "tap", force = false) {
  if (!force && !soundEnabled()) return;
  try {
    const ac = audioContext();
    if (!ac) return;
    if (kind === "tap") {
      tone(ac, {freq: 620, endFreq: 420, type: "triangle", duration: 0.024, gain: 0.028});
    } else if (kind === "success") {
      tone(ac, {freq: 523.25, type: "sine", start: 0, duration: 0.11, gain: 0.045});
      tone(ac, {freq: 659.25, type: "sine", start: 0.065, duration: 0.16, gain: 0.048});
    } else if (kind === "clockIn") {
      tone(ac, {freq: 440, endFreq: 587.33, type: "sine", start: 0, duration: 0.09, gain: 0.045});
      tone(ac, {freq: 659.25, type: "sine", start: 0.07, duration: 0.14, gain: 0.045});
    } else if (kind === "clockOut") {
      tone(ac, {freq: 587.33, endFreq: 440, type: "sine", start: 0, duration: 0.11, gain: 0.042});
      tone(ac, {freq: 392.0, type: "sine", start: 0.075, duration: 0.13, gain: 0.036});
    } else if (kind === "error") {
      tone(ac, {freq: 220, endFreq: 165, type: "triangle", start: 0, duration: 0.12, gain: 0.05});
    }
  } catch (_) { /* ignore blocked audio context */ }
}
