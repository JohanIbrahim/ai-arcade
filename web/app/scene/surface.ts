// In-world text surfaces (Decision 129): gameplay text lives ON things in the scene (the Mansion notebook and
// evidence board, the kitchen chalkboard, recipe card and star board, the quiz screens and podiums) instead of
// floating bubbles, modals or toasts.
//
// One TextSurface is one plane with a canvas texture. The page decides WHAT it says (public state only); the
// surface only draws it: large, wrapped, high-contrast text with a title, optional big lines, a row of stars and a
// footer. Text that does not fit is split into pages (`page` picks one; `pages` says how many there are). The canvas
// is redrawn only when the content changes, its texture is freed with the scene (engine tracker), and the plane is
// unlit (MeshBasicMaterial, no tone mapping), so it stays readable in dim rooms and at low graphics quality.
import * as THREE from 'three'
import type { SceneEngine } from './engine'

import type { SurfaceContent, SurfaceLine, SurfaceTone } from '~/utils/surfaces'

export type { SurfaceContent, SurfaceTone }

interface Palette { bg: string, fg: string, title: string, muted: string, rule: string, font: string }
const PALETTES: Record<SurfaceTone, Palette> = {
  paper: { bg: '#f6efdc', fg: '#1d1712', title: '#6b1d14', muted: '#4c4136', rule: '#b9a88a', font: 'Georgia, "Times New Roman", serif' },
  card: { bg: '#fffaf0', fg: '#1b1f24', title: '#b23a2e', muted: '#3f4750', rule: '#d8cfc0', font: 'system-ui, sans-serif' },
  chalk: { bg: '#1f3a2e', fg: '#f7f7ef', title: '#ffe28a', muted: '#d6e6d6', rule: '#5d7d6c', font: '"Comic Sans MS", "Segoe Print", system-ui, sans-serif' },
  screen: { bg: '#0d1a44', fg: '#fff8e6', title: '#ffc23d', muted: '#d7def5', rule: '#3a4f96', font: 'system-ui, sans-serif' },
  cork: { bg: '#2b1b12', fg: '#fbf3e2', title: '#ffcf70', muted: '#e9dcc4', rule: '#6a4a33', font: 'Georgia, "Times New Roman", serif' },
  board: { bg: '#141826', fg: '#ffffff', title: '#ffd166', muted: '#cdd3e6', rule: '#39425e', font: 'system-ui, sans-serif' },
}

export interface SurfaceOptions { width: number, height: number, tone: SurfaceTone, quality: 'low' | 'medium' | 'high',
  /** Base text size as a fraction of the canvas height (default 1/15). */
  scale?: number }

const PIXELS: Record<SurfaceOptions['quality'], number> = { low: 640, medium: 896, high: 1152 }

export class TextSurface {
  readonly mesh: THREE.Mesh
  readonly width: number
  readonly height: number
  /** Pages the last content needed (the page shows "Page x of y"; the controls page through them). */
  pages = 1
  private canvas: HTMLCanvasElement
  private ctx: CanvasRenderingContext2D
  private texture: THREE.CanvasTexture
  private palette: Palette
  private key = ''
  private scale: number

  constructor(engine: SceneEngine, options: SurfaceOptions) {
    this.width = options.width
    this.height = options.height
    this.palette = PALETTES[options.tone]
    this.scale = options.scale ?? 1 / 15
    const px = PIXELS[options.quality]
    this.canvas = document.createElement('canvas')
    this.canvas.width = options.width >= options.height ? px : Math.round(px * options.width / options.height)
    this.canvas.height = Math.round(this.canvas.width * options.height / options.width)
    this.ctx = this.canvas.getContext('2d')!
    this.texture = engine.tracker.track(new THREE.CanvasTexture(this.canvas))
    this.texture.colorSpace = THREE.SRGBColorSpace
    this.texture.anisotropy = Math.min(8, engine.renderer.capabilities.getMaxAnisotropy())
    const material = engine.tracker.track(new THREE.MeshBasicMaterial({ map: this.texture, toneMapped: false }))
    this.mesh = new THREE.Mesh(engine.tracker.track(new THREE.PlaneGeometry(options.width, options.height)), material)
    this.mesh.castShadow = false
    this.mesh.receiveShadow = false
    this.mesh.userData.surface = this
  }

  /** Draw new content (no-op if nothing changed). Returns the number of pages. */
  set(content: SurfaceContent | null | undefined) {
    const next = JSON.stringify(content ?? {})
    if (next === this.key) return this.pages
    this.key = next
    this.draw(content ?? {})
    this.texture.needsUpdate = true
    return this.pages
  }

  private draw(content: SurfaceContent) {
    const { ctx, canvas, palette: p } = this
    const W = canvas.width
    const H = canvas.height
    const base = Math.round(H * this.scale)
    const pad = Math.round(base * 0.9)
    ctx.fillStyle = p.bg
    ctx.fillRect(0, 0, W, H)
    ctx.strokeStyle = p.rule
    ctx.lineWidth = Math.max(2, base * 0.12)
    ctx.strokeRect(ctx.lineWidth / 2, ctx.lineWidth / 2, W - ctx.lineWidth, H - ctx.lineWidth)
    ctx.textBaseline = 'top'
    let y = pad * 0.8
    if (content.tag) {
      ctx.font = `bold ${Math.round(base * 0.95)}px ${p.font}`
      ctx.textAlign = 'right'
      ctx.fillStyle = content.tag.color ?? p.title
      ctx.fillText(content.tag.text, W - pad, y, W * 0.45)
    }
    if (content.title) {
      ctx.font = `bold ${Math.round(base * 1.35)}px ${p.font}`
      ctx.textAlign = 'left'
      ctx.fillStyle = p.title
      ctx.fillText(content.title, pad, y, content.tag ? W * 0.5 : W - 2 * pad)
      y += base * 1.75
      ctx.fillStyle = p.rule
      ctx.fillRect(pad, y, W - 2 * pad, Math.max(2, base * 0.08))
      y += base * 0.55
    }
    if (content.big) {
      // Short words (a countdown, a score) are huge; a long headline is smaller so it never crowds out the lines.
      const bigSize = content.big.text.length > 9 ? 2.1 : 3.2
      ctx.font = `bold ${Math.round(base * bigSize)}px ${p.font}`
      ctx.textAlign = 'center'
      ctx.fillStyle = content.big.color ?? p.fg
      ctx.fillText(content.big.text, W / 2, y, W - 2 * pad)
      y += base * (bigSize + 0.4)
    }
    if (content.stars) {
      const total = Math.max(1, content.stars.total)
      const size = Math.min((W - 2 * pad) / total, base * 2.2)
      ctx.font = `${Math.round(size)}px ${p.font}`
      ctx.textAlign = 'center'
      for (let i = 0; i < total; i += 1) {
        ctx.fillStyle = i < content.stars.lit ? '#ffd23f' : 'rgba(255,255,255,0.18)'
        ctx.fillText('★', pad + size * (i + 0.5) + ((W - 2 * pad) - size * total) / 2, y)
      }
      y += size * 1.15
    }
    // Lay the lines out into pages below whatever the header used.
    const footerSpace = base * 1.6
    // The bottom band kept free for the HTML controls aligned there while inspecting (content.reserve).
    const reserve = Math.max(0, Math.min(0.6, content.reserve ?? 0)) * H
    if (reserve) {
      ctx.fillStyle = p.rule
      ctx.globalAlpha = 0.35
      ctx.fillRect(ctx.lineWidth, H - reserve, W - 2 * ctx.lineWidth, reserve - ctx.lineWidth)
      ctx.globalAlpha = 1
    }
    const top = y
    const bottom = H - reserve - pad * 0.6 - footerSpace
    const rows: { text: string, size: number, color: string, bold: boolean, center: boolean, page: number, y: number }[] = []
    let page = 0
    let cursor = top
    for (const raw of content.lines ?? []) {
      const line: SurfaceLine = typeof raw === 'string' ? { text: raw } : raw
      const size = Math.round(base * (line.size ?? 1))
      ctx.font = `${line.bold ? 'bold ' : ''}${size}px ${p.font}`
      const wrapped = wrap(ctx, line.text, W - 2 * pad)
      cursor += (line.gap ?? 0.25) * base
      for (const text of wrapped) {
        if (cursor + size * 1.2 > bottom && cursor > top) { page += 1; cursor = top }
        rows.push({ text, size, color: line.color ?? p.fg, bold: !!line.bold, center: !!line.center, page, y: cursor })
        cursor += size * 1.28
      }
    }
    this.pages = page + 1
    const shown = Math.max(0, Math.min(this.pages - 1, content.page ?? 0))
    for (const row of rows) {
      if (row.page !== shown) continue
      ctx.font = `${row.bold ? 'bold ' : ''}${row.size}px ${p.font}`
      ctx.textAlign = row.center ? 'center' : 'left'
      ctx.fillStyle = row.color
      ctx.fillText(row.text, row.center ? W / 2 : pad, row.y)
    }
    const footer = [content.footer, this.pages > 1 ? `Page ${shown + 1} of ${this.pages}` : ''].filter(Boolean).join('   ·   ')
    if (footer) {
      ctx.font = `${Math.round(base * 0.82)}px ${p.font}`
      ctx.textAlign = 'center'
      ctx.fillStyle = p.muted
      ctx.fillText(footer, W / 2, H - reserve - pad * 0.6 - base, W - 2 * pad)
    }
  }
}

function wrap(ctx: CanvasRenderingContext2D, text: string, width: number) {
  const out: string[] = []
  for (const paragraph of String(text ?? '').split('\n')) {
    let current = ''
    for (const word of paragraph.split(/\s+/).filter(Boolean)) {
      const next = current ? `${current} ${word}` : word
      if (ctx.measureText(next).width > width && current) {
        out.push(current)
        current = word
      } else current = next
    }
    out.push(current)
  }
  return out
}

/** Make a surface and register it under `id`, so GameScene paints the page's text on it (focus.surfaces[id]). */
export function addSurface(engine: SceneEngine, id: string, options: Omit<SurfaceOptions, 'quality'> & { quality?: SurfaceOptions['quality'] }) {
  const surface = new TextSurface(engine, { quality: engine.qualityLevel, ...options })
  engine.surfaces.set(id, surface)
  return surface
}
