// Graphics preferences and drawing-buffer caps (app/utils/graphics.ts).
import { describe, expect, test } from 'vitest'
import { DEFAULT_PREFS, QUALITY, drawingPixelRatio, parsePrefs, wantsReducedMotion } from '../../app/utils/graphics'

describe('parsePrefs', () => {
  test('missing or broken saved settings give the defaults', () => {
    expect(parsePrefs(null)).toEqual(DEFAULT_PREFS)
    expect(parsePrefs('not json')).toEqual(DEFAULT_PREFS)
    expect(parsePrefs('42')).toEqual(DEFAULT_PREFS)
  })
  test('valid values are kept and unknown ones replaced', () => {
    expect(parsePrefs(JSON.stringify({ view: 'classic', quality: 'ultra', motion: 'reduce', sound: true, extra: 1 })))
      .toEqual({ quality: DEFAULT_PREFS.quality, motion: 'reduce', sound: true, volume: DEFAULT_PREFS.volume, fullscreen: false }) // old 'view' is dropped
  })
  test('windowed by default; fullscreen only when explicitly saved as true', () => {
    expect(DEFAULT_PREFS.fullscreen).toBe(false)
    expect(parsePrefs(JSON.stringify({ fullscreen: 'yes' })).fullscreen).toBe(false)
    expect(parsePrefs(JSON.stringify({ fullscreen: true })).fullscreen).toBe(true)
  })
  test('sound keeps a saved on/off choice, else the default; volume stays within 0..1', () => {
    expect(parsePrefs(JSON.stringify({ sound: false })).sound).toBe(false)
    expect(parsePrefs(JSON.stringify({ sound: 'yes' })).sound).toBe(DEFAULT_PREFS.sound)
    expect(parsePrefs(JSON.stringify({ volume: 0.3 })).volume).toBe(0.3)
    expect(parsePrefs(JSON.stringify({ volume: 7 })).volume).toBe(DEFAULT_PREFS.volume)
  })
})

describe('reduced motion', () => {
  test('follows the system on auto, the player otherwise', () => {
    expect(wantsReducedMotion('auto', true)).toBe(true)
    expect(wantsReducedMotion('auto', false)).toBe(false)
    expect(wantsReducedMotion('full', true)).toBe(false)
    expect(wantsReducedMotion('reduce', false)).toBe(true)
  })
})

describe('drawingPixelRatio', () => {
  test('never above the quality cap or the screen', () => {
    expect(drawingPixelRatio('low', 3, 800, 600)).toBe(1)
    expect(drawingPixelRatio('medium', 3, 800, 600)).toBe(1.5)
    expect(drawingPixelRatio('high', 3, 800, 600)).toBe(2)
    expect(drawingPixelRatio('high', 1.25, 800, 600)).toBe(1.25)
  })
  test('a huge canvas is held under the pixel ceiling', () => {
    const ratio = drawingPixelRatio('high', 2, 3840, 2160)
    expect(3840 * 2160 * ratio * ratio).toBeLessThanOrEqual(QUALITY.high.maxPixels * 1.01)
  })
})
