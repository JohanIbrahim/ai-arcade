// What an in-world text surface says (Decision 129). Pages build this from PUBLIC game state; the scene's
// TextSurface (scene/surface.ts) draws it on a thing in the room. No three.js here, so pages stay light.
export type SurfaceTone = 'paper' | 'chalk' | 'screen' | 'cork' | 'card' | 'board'
export interface SurfaceLine { text: string, size?: number, color?: string, bold?: boolean, center?: boolean, gap?: number }
export interface SurfaceContent {
  title?: string
  lines?: (string | SurfaceLine)[]
  footer?: string
  page?: number
  /** A row of big stars (the kitchen judge's board): `lit` of `total`. */
  stars?: { lit: number, total: number }
  /** A big centred number or word under the title (a countdown, a score). */
  big?: { text: string, color?: string }
  /** Top-right corner tag (strikes, round). */
  tag?: { text: string, color?: string }
  /** Fraction of the height kept free at the bottom for the HTML controls aligned there (0..0.6). */
  reserve?: number
}

/** The plain text of a surface, for the screen-reader mirror (never a second visible panel). */
export function surfaceText(content: SurfaceContent | null | undefined): string[] {
  if (!content) return []
  const out: string[] = []
  if (content.title) out.push(content.title)
  if (content.tag) out.push(content.tag.text)
  if (content.big) out.push(content.big.text)
  if (content.stars) out.push(`${content.stars.lit} of ${content.stars.total} stars`)
  for (const line of content.lines ?? []) out.push(typeof line === 'string' ? line : line.text)
  if (content.footer) out.push(content.footer)
  return out.filter(Boolean)
}

/** Colours that read well on every surface tone. */
export const INK = { good: '#2f9e5b', bad: '#d8443a', warn: '#c77d00', goodLight: '#7ee2a2', badLight: '#ff8a80', gold: '#ffd166' }
