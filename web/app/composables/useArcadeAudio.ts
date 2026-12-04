// Sound for every game, implemented once. All effects are ORIGINAL and made on the fly with the Web Audio API
// (oscillators and filtered noise), so nothing is downloaded, licensed or paid for, and the bundle carries no audio
// files. The audio context is created only after the player's first click or key press (browsers block sound
// before that) and is closed when the last game page leaves. Mute and volume are the saved settings
// (prefs.sound, prefs.volume).
//
// Rules: a sound is a reaction to a NEW event the page saw happen live (see utils/fx.ts); it never decides
// anything and never triggers a request. If the browser refuses to play, the game simply stays silent.
export type Cue = 'click' | 'whoosh' | 'pop' | 'ding' | 'bell' | 'sizzle' | 'cheer' | 'groan' | 'gunshot' | 'fanfare'
  | 'tick' | 'buzz' | 'drumroll' | 'door' | 'step' | 'nope'

let context: AudioContext | null = null
let master: GainNode | null = null
let unlocked = false
let users = 0
let noiseBuffer: AudioBuffer | null = null
const live = new Set<AudioScheduledSourceNode>()

function unlock() {
  unlocked = true
  try {
    if (!context) {
      const Ctor = window.AudioContext || (window as any).webkitAudioContext
      if (!Ctor) return
      context = new Ctor()
      master = context.createGain()
      master.connect(context.destination)
    }
    if (context.state === 'suspended') context.resume().catch(() => {})
  } catch { context = null }
}

function noise(ctx: AudioContext) {
  if (!noiseBuffer) {
    noiseBuffer = ctx.createBuffer(1, ctx.sampleRate * 2, ctx.sampleRate)
    const data = noiseBuffer.getChannelData(0)
    for (let i = 0; i < data.length; i += 1) data[i] = Math.random() * 2 - 1
  }
  return noiseBuffer
}

function track(node: AudioScheduledSourceNode) {
  live.add(node)
  node.onended = () => live.delete(node)
  return node
}

/** One tone with an attack/decay envelope. */
function tone(ctx: AudioContext, out: AudioNode, freq: number, start: number, length: number, type: OscillatorType = 'sine', level = 0.3, slideTo?: number) {
  const osc = ctx.createOscillator()
  const gain = ctx.createGain()
  osc.type = type
  osc.frequency.setValueAtTime(freq, start)
  if (slideTo) osc.frequency.exponentialRampToValueAtTime(slideTo, start + length)
  gain.gain.setValueAtTime(0.0001, start)
  gain.gain.exponentialRampToValueAtTime(level, start + 0.015)
  gain.gain.exponentialRampToValueAtTime(0.0001, start + length)
  osc.connect(gain).connect(out)
  track(osc).start(start)
  osc.stop(start + length + 0.05)
}

/** A burst of filtered noise (claps, crowd, shot, steam). */
function hiss(ctx: AudioContext, out: AudioNode, start: number, length: number, filter: BiquadFilterType, freq: number, level = 0.3, attack = 0.01, q = 0.8) {
  const src = ctx.createBufferSource()
  src.buffer = noise(ctx)
  const f = ctx.createBiquadFilter()
  f.type = filter
  f.frequency.value = freq
  f.Q.value = q
  const gain = ctx.createGain()
  gain.gain.setValueAtTime(0.0001, start)
  gain.gain.exponentialRampToValueAtTime(level, start + attack)
  gain.gain.exponentialRampToValueAtTime(0.0001, start + length)
  src.connect(f).connect(gain).connect(out)
  track(src).start(start, Math.random())
  src.stop(start + length + 0.05)
}

const CUES: Record<Cue, (ctx: AudioContext, out: AudioNode, t: number) => void> = {
  click: (c, o, t) => tone(c, o, 660, t, 0.06, 'triangle', 0.15),
  pop: (c, o, t) => tone(c, o, 420, t, 0.12, 'sine', 0.25, 880),
  whoosh: (c, o, t) => hiss(c, o, t, 0.35, 'bandpass', 900, 0.18, 0.12, 0.6),
  door: (c, o, t) => { tone(c, o, 140, t, 0.25, 'triangle', 0.2, 90); hiss(c, o, t, 0.3, 'lowpass', 600, 0.12, 0.05) },
  ding: (c, o, t) => { tone(c, o, 1320, t, 0.6, 'sine', 0.25); tone(c, o, 1980, t, 0.4, 'sine', 0.08) },
  bell: (c, o, t) => { for (const [f, l] of [[880, 0.25], [1760, 0.1], [2640, 0.05]] as const) tone(c, o, f, t, 1.2, 'sine', l) },
  // A soft footstep: a short, low, slightly varied thud (quiet on purpose; it repeats while walking).
  step: (c, o, t) => hiss(c, o, t, 0.07, 'lowpass', 380 + Math.random() * 160, 0.07, 0.004, 0.9),
  // "Not now": a gentle low double blip for a blocked interaction.
  nope: (c, o, t) => { tone(c, o, 300, t, 0.07, 'triangle', 0.1); tone(c, o, 240, t + 0.09, 0.09, 'triangle', 0.1) },
  tick: (c, o, t) => tone(c, o, 1800, t, 0.03, 'square', 0.06),
  buzz: (c, o, t) => tone(c, o, 140, t, 0.45, 'sawtooth', 0.15, 110),
  sizzle: (c, o, t) => hiss(c, o, t, 1.2, 'highpass', 4000, 0.08, 0.2),
  drumroll: (c, o, t) => { for (let i = 0; i < 18; i += 1) hiss(c, o, t + i * 0.06, 0.08, 'bandpass', 220, 0.12 + i * 0.01, 0.005, 1.2) },
  gunshot: (c, o, t) => { hiss(c, o, t, 0.6, 'lowpass', 1800, 0.9, 0.002, 0.5); tone(c, o, 90, t, 0.4, 'sine', 0.5, 40) },
  groan: (c, o, t) => { tone(c, o, 330, t, 0.45, 'triangle', 0.18, 300); tone(c, o, 300, t + 0.45, 0.45, 'triangle', 0.18, 270); tone(c, o, 260, t + 0.9, 0.9, 'triangle', 0.2, 190); hiss(c, o, t, 1.6, 'bandpass', 500, 0.05, 0.3) },
  cheer: (c, o, t) => {
    hiss(c, o, t, 2.2, 'bandpass', 1600, 0.22, 0.25, 0.5) // the crowd
    for (let i = 0; i < 26; i += 1) hiss(c, o, t + 0.1 + Math.random() * 1.8, 0.05, 'highpass', 1500, 0.15 + Math.random() * 0.1, 0.002) // claps
    tone(c, o, 523, t, 0.15, 'triangle', 0.12); tone(c, o, 659, t + 0.12, 0.15, 'triangle', 0.12); tone(c, o, 784, t + 0.24, 0.35, 'triangle', 0.14)
  },
  fanfare: (c, o, t) => {
    const notes = [523, 659, 784, 1047, 784, 1047]
    notes.forEach((f, i) => tone(c, o, f, t + i * 0.14, i === notes.length - 1 ? 0.8 : 0.16, 'sawtooth', 0.09))
    notes.forEach((f, i) => tone(c, o, f / 2, t + i * 0.14, 0.2, 'triangle', 0.08))
  },
}

export function useArcadeAudio() {
  const { prefs } = useGraphics()

  if (import.meta.client) {
    onMounted(() => {
      users += 1
      if (users === 1) {
        window.addEventListener('pointerdown', unlock, { capture: true })
        window.addEventListener('keydown', unlock, { capture: true })
      }
    })
    onBeforeUnmount(() => {
      users -= 1
      if (users > 0) return
      window.removeEventListener('pointerdown', unlock, { capture: true })
      window.removeEventListener('keydown', unlock, { capture: true })
      stopAll()
      context?.close().catch(() => {})
      context = null
      master = null
      noiseBuffer = null
      unlocked = false
    })
  }

  /** Play a cue now (silently does nothing when muted, before the first gesture, or if the browser refuses). */
  function play(cue: Cue) {
    if (!import.meta.client || !prefs.value.sound || !unlocked || !context || !master) return
    try {
      if (context.state === 'suspended') context.resume().catch(() => {})
      master.gain.value = Math.max(0, Math.min(1, prefs.value.volume))
      CUES[cue](context, master, context.currentTime + 0.01)
    } catch { /* blocked or unsupported: stay silent */ }
  }

  function stopAll() {
    for (const node of live) { try { node.stop() } catch { /* already stopped */ } }
    live.clear()
  }

  watch(() => prefs.value.sound, (on) => { if (!on) stopAll() })
  return { play, stopAll, supported: import.meta.client && !!(globalThis as any).AudioContext }
}
