// Graphics preferences: how much graphics work, motion, sound and fullscreen. Not sensitive; kept in localStorage.
// Pure functions here so they can be tested without a browser; useGraphics() wires them to the page.
export type Quality = 'low' | 'medium' | 'high'
export type Motion = 'auto' | 'reduce' | 'full'

/** fullscreen is the player's saved wish, not the actual mode: a browser only allows fullscreen from a click. */
export interface GraphicsPrefs { quality: Quality, motion: Motion, sound: boolean, volume: number, fullscreen: boolean }

export const GRAPHICS_KEY = 'arcade.graphics'
// Every game is played in 3D (there is no Classic view since the redesign). Windowed by default.
export const DEFAULT_PREFS: GraphicsPrefs = { quality: 'medium', motion: 'auto', sound: true, volume: 0.6, fullscreen: false }

export interface QualityPreset { pixelRatio: number, maxPixels: number, antialias: boolean, shadows: boolean,
  shadowMapSize: number }

// Drawing-buffer caps (docs/3D_UPGRADE_PLAN.md section 4): pixel ratio 1 / 1.5 / 2 and a pixel-count ceiling.
export const QUALITY: Record<Quality, QualityPreset> = {
  low: { pixelRatio: 1, maxPixels: 1280 * 800, antialias: false, shadows: false, shadowMapSize: 0 },
  medium: { pixelRatio: 1.5, maxPixels: 1920 * 1200, antialias: true, shadows: true, shadowMapSize: 1024 },
  high: { pixelRatio: 2, maxPixels: 2560 * 1600, antialias: true, shadows: true, shadowMapSize: 2048 },
}

const pick = <T extends string>(value: unknown, allowed: readonly T[], fallback: T): T =>
  (allowed as readonly unknown[]).includes(value) ? value as T : fallback

/** Saved text -> valid preferences. Anything unknown or damaged falls back to the defaults. */
export function parsePrefs(raw: string | null | undefined): GraphicsPrefs {
  let data: any = {}
  try { data = raw ? JSON.parse(raw) : {} } catch { data = {} }
  if (!data || typeof data !== 'object') data = {}
  return {
    quality: pick(data.quality, ['low', 'medium', 'high'] as const, DEFAULT_PREFS.quality),
    motion: pick(data.motion, ['auto', 'reduce', 'full'] as const, DEFAULT_PREFS.motion),
    sound: typeof data.sound === 'boolean' ? data.sound : DEFAULT_PREFS.sound,
    volume: typeof data.volume === 'number' && data.volume >= 0 && data.volume <= 1 ? data.volume : DEFAULT_PREFS.volume,
    fullscreen: data.fullscreen === true,
  }
}

/** Reduced motion: the player's choice, or the system setting when the choice is 'auto'. */
export function wantsReducedMotion(motion: Motion, systemPrefersReduced: boolean): boolean {
  return motion === 'reduce' || (motion === 'auto' && systemPrefersReduced)
}

/** The pixel ratio to draw at: the preset's cap, the screen's ratio, and the pixel ceiling, whichever is lowest. */
export function drawingPixelRatio(quality: Quality, devicePixelRatio: number, width: number, height: number): number {
  const preset = QUALITY[quality]
  let ratio = Math.min(preset.pixelRatio, Math.max(devicePixelRatio || 1, 0.5))
  const area = Math.max(1, width) * Math.max(1, height)
  if (area * ratio * ratio > preset.maxPixels) ratio = Math.sqrt(preset.maxPixels / area)
  return Math.max(0.5, Math.round(ratio * 100) / 100)
}
