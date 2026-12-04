// Surface textures for the realism pass, drawn at runtime on canvases (ORIGINAL, procedural: nothing is downloaded,
// licensed or bundled). Each is a light, mostly neutral pattern (grain, joints, grout, brushing, weave) that the
// material's colour tints, so one texture serves many colours. Seeded, so every visit looks the same.
//
// Box UVs run 0..1 on every face whatever its size, which would stretch a pattern over a long wall. worldUV()
// rewrites them from the vertex positions (box mapping), so `scale` texture repeats per world unit everywhere.
import * as THREE from 'three'
import type { SceneEngine } from './engine'

export type Pattern = 'planks' | 'parquet' | 'stone' | 'wallpaper' | 'panel' | 'tiles' | 'subway' | 'steel' | 'marble'
  | 'fabric' | 'gloss'

function rng(seed: number) {
  let s = seed >>> 0
  return () => {
    s = (s * 1664525 + 1013904223) >>> 0
    return s / 4294967296
  }
}

type Draw = (ctx: CanvasRenderingContext2D, size: number, random: () => number) => void
const shade = (v: number, a = 1) => `rgba(${v},${v},${v},${a})`

const DRAW: Record<Pattern, Draw> = {
  // Floor boards: staggered planks, a little tone variation each, fine grain lines and dark joints.
  planks: (c, n, r) => {
    const rows = 6
    const h = n / rows
    for (let row = 0; row < rows; row += 1) {
      let x = -r() * n * 0.5
      while (x < n) {
        const len = n * (0.45 + r() * 0.5)
        c.fillStyle = shade(205 + Math.round(r() * 45))
        c.fillRect(x, row * h, len, h)
        for (let g = 0; g < 7; g += 1) {
          c.strokeStyle = shade(150 + Math.round(r() * 40), 0.35)
          c.lineWidth = 1 + r()
          const y = row * h + r() * h
          c.beginPath(); c.moveTo(x, y)
          c.bezierCurveTo(x + len * 0.3, y + (r() - 0.5) * 6, x + len * 0.7, y + (r() - 0.5) * 6, x + len, y + (r() - 0.5) * 4)
          c.stroke()
        }
        c.fillStyle = shade(70, 0.9)
        c.fillRect(x, row * h, 2, h)
        x += len
      }
      c.fillStyle = shade(60, 0.9)
      c.fillRect(0, row * h, n, 2)
    }
  },
  // Herringbone-like parquet: small blocks alternating direction.
  parquet: (c, n, r) => {
    const s = n / 8
    for (let i = 0; i < 8; i += 1) {
      for (let j = 0; j < 8; j += 1) {
        c.fillStyle = shade(195 + Math.round(r() * 55))
        c.fillRect(i * s, j * s, s, s)
        c.strokeStyle = shade(140, 0.3)
        for (let k = 1; k < 4; k += 1) {
          c.beginPath()
          if ((i + j) % 2) { c.moveTo(i * s + (k * s) / 4, j * s); c.lineTo(i * s + (k * s) / 4, j * s + s) }
          else { c.moveTo(i * s, j * s + (k * s) / 4); c.lineTo(i * s + s, j * s + (k * s) / 4) }
          c.stroke()
        }
        c.strokeStyle = shade(60, 0.85)
        c.lineWidth = 2
        c.strokeRect(i * s, j * s, s, s)
      }
    }
  },
  // Flagstones: irregular blocks, mottled, with deep joints.
  stone: (c, n, r) => {
    c.fillStyle = shade(120)
    c.fillRect(0, 0, n, n)
    const rows = 4
    const h = n / rows
    for (let row = 0; row < rows; row += 1) {
      let x = row % 2 ? -h * 0.6 : 0
      while (x < n) {
        const w = h * (0.9 + r() * 0.9)
        c.fillStyle = shade(170 + Math.round(r() * 60))
        c.fillRect(x + 3, row * h + 3, w - 6, h - 6)
        for (let k = 0; k < 40; k += 1) {
          c.fillStyle = shade(Math.round(120 + r() * 120), 0.25)
          c.fillRect(x + r() * w, row * h + r() * h, 2 + r() * 5, 2 + r() * 5)
        }
        x += w
      }
    }
  },
  // Victorian wallpaper: vertical stripes and a repeating diamond motif.
  wallpaper: (c, n, r) => {
    c.fillStyle = shade(225)
    c.fillRect(0, 0, n, n)
    const cols = 8
    const w = n / cols
    for (let i = 0; i < cols; i += 1) {
      c.fillStyle = shade(i % 2 ? 205 : 235)
      c.fillRect(i * w, 0, w, n)
      for (let j = 0; j < 6; j += 1) {
        const cx = i * w + w / 2
        const cy = (j + (i % 2) * 0.5) * (n / 6)
        c.fillStyle = shade(175, 0.7)
        c.beginPath(); c.moveTo(cx, cy - 12); c.lineTo(cx + 7, cy); c.lineTo(cx, cy + 12); c.lineTo(cx - 7, cy); c.closePath(); c.fill()
      }
    }
    for (let k = 0; k < 400; k += 1) { c.fillStyle = shade(Math.round(180 + r() * 60), 0.08); c.fillRect(r() * n, r() * n, 3, 3) }
  },
  // Raised wood panelling (wainscoting): framed panels with a bevel.
  panel: (c, n, r) => {
    DRAW.planks(c, n, r)
    const s = n / 2
    for (let i = 0; i < 2; i += 1) {
      for (let j = 0; j < 2; j += 1) {
        c.strokeStyle = shade(60, 0.8); c.lineWidth = 6
        c.strokeRect(i * s + 14, j * s + 14, s - 28, s - 28)
        c.strokeStyle = shade(255, 0.35); c.lineWidth = 3
        c.strokeRect(i * s + 19, j * s + 19, s - 38, s - 38)
      }
    }
  },
  // Square floor tiles with grout (the colour comes from the material; alternate tiles slightly darker).
  tiles: (c, n, r) => {
    const k = 4
    const s = n / k
    c.fillStyle = shade(150)
    c.fillRect(0, 0, n, n)
    for (let i = 0; i < k; i += 1) {
      for (let j = 0; j < k; j += 1) {
        c.fillStyle = shade((i + j) % 2 ? 196 : 250 - Math.round(r() * 8))
        c.fillRect(i * s + 3, j * s + 3, s - 6, s - 6)
        const g = c.createLinearGradient(i * s, j * s, i * s + s, j * s + s)
        g.addColorStop(0, 'rgba(255,255,255,0.18)'); g.addColorStop(1, 'rgba(0,0,0,0.06)')
        c.fillStyle = g
        c.fillRect(i * s + 3, j * s + 3, s - 6, s - 6)
      }
    }
  },
  // Glazed subway tiles for the backsplash.
  subway: (c, n, r) => {
    c.fillStyle = shade(175)
    c.fillRect(0, 0, n, n)
    const rows = 8
    const h = n / rows
    const w = h * 2
    for (let row = 0; row < rows; row += 1) {
      for (let x = row % 2 ? -w / 2 : 0; x < n; x += w) {
        c.fillStyle = shade(238 + Math.round(r() * 14))
        c.fillRect(x + 2, row * h + 2, w - 4, h - 4)
        c.fillStyle = 'rgba(255,255,255,0.35)'
        c.fillRect(x + 4, row * h + 4, w - 8, 3)
      }
    }
  },
  // Brushed stainless steel: fine horizontal streaks.
  steel: (c, n, r) => {
    c.fillStyle = shade(215)
    c.fillRect(0, 0, n, n)
    for (let k = 0; k < 900; k += 1) {
      c.fillStyle = shade(Math.round(170 + r() * 85), 0.25)
      c.fillRect(r() * n, r() * n, 20 + r() * 140, 1)
    }
  },
  // Pale marble with soft veins (counter tops).
  marble: (c, n, r) => {
    c.fillStyle = shade(242)
    c.fillRect(0, 0, n, n)
    for (let v = 0; v < 9; v += 1) {
      c.strokeStyle = shade(Math.round(170 + r() * 40), 0.35)
      c.lineWidth = 1 + r() * 2.5
      let x = r() * n
      let y = 0
      c.beginPath(); c.moveTo(x, y)
      while (y < n) { x += (r() - 0.5) * 40; y += 20 + r() * 30; c.lineTo(x, y) }
      c.stroke()
    }
  },
  // Woven fabric / rug pile.
  fabric: (c, n, r) => {
    c.fillStyle = shade(215)
    c.fillRect(0, 0, n, n)
    for (let i = 0; i < n; i += 4) {
      c.fillStyle = shade(195 + Math.round(r() * 30), 0.5)
      c.fillRect(i, 0, 2, n)
      c.fillRect(0, i, n, 2)
    }
    c.strokeStyle = shade(150, 0.5); c.lineWidth = 10
    c.strokeRect(18, 18, n - 36, n - 36)
  },
  // Polished studio floor: faint panel seams.
  gloss: (c, n, r) => {
    c.fillStyle = shade(230)
    c.fillRect(0, 0, n, n)
    c.strokeStyle = shade(170, 0.6); c.lineWidth = 2
    c.strokeRect(1, 1, n - 2, n - 2)
    for (let k = 0; k < 200; k += 1) { c.fillStyle = shade(Math.round(200 + r() * 55), 0.1); c.fillRect(r() * n, r() * n, 6, 6) }
  },
}

/** Rewrite a geometry's UVs from its positions (box mapping), so the texture repeats `perUnit` times per unit. */
export function worldUV(geometry: THREE.BufferGeometry, perUnit: number) {
  const pos = geometry.attributes.position!
  const normal = geometry.attributes.normal
  if (!normal) return geometry
  const uv = new Float32Array(pos.count * 2)
  for (let i = 0; i < pos.count; i += 1) {
    const nx = Math.abs(normal.getX(i)); const ny = Math.abs(normal.getY(i)); const nz = Math.abs(normal.getZ(i))
    const x = pos.getX(i); const y = pos.getY(i); const z = pos.getZ(i)
    const [u, v] = ny >= nx && ny >= nz ? [x, z] : nx >= nz ? [z, y] : [x, y]
    uv[i * 2] = u * perUnit
    uv[i * 2 + 1] = v * perUnit
  }
  geometry.setAttribute('uv', new THREE.BufferAttribute(uv, 2))
  return geometry
}

/** Textured PBR materials for one scene, cached per pattern+colour and freed with the scene (engine tracker). */
export function surfaces(engine: SceneEngine, quality: 'low' | 'medium' | 'high') {
  const size = quality === 'low' ? 256 : 512
  const textures = new Map<Pattern, THREE.CanvasTexture>()
  const materials = new Map<string, THREE.MeshStandardMaterial>()
  const seeds: Record<Pattern, number> = { planks: 11, parquet: 23, stone: 37, wallpaper: 41, panel: 53, tiles: 67,
    subway: 71, steel: 83, marble: 97, fabric: 101, gloss: 113 }

  function texture(pattern: Pattern) {
    if (!textures.has(pattern)) {
      const canvas = document.createElement('canvas')
      canvas.width = canvas.height = size
      const ctx = canvas.getContext('2d')!
      ctx.save()
      ctx.scale(size / 512, size / 512) // patterns are drawn at 512 and scaled down on Low
      DRAW[pattern](ctx, 512, rng(seeds[pattern]))
      ctx.restore()
      const tex = engine.tracker.track(new THREE.CanvasTexture(canvas))
      tex.colorSpace = THREE.SRGBColorSpace
      tex.wrapS = tex.wrapT = THREE.RepeatWrapping
      tex.anisotropy = quality === 'high' ? 8 : quality === 'medium' ? 4 : 1
      textures.set(pattern, tex)
    }
    return textures.get(pattern)!
  }

  /** A tinted, textured standard material (shared by everything with the same look). */
  function surface(pattern: Pattern, color: number, roughness: number, metalness = 0, extra: THREE.MeshStandardMaterialParameters = {}) {
    const key = `${pattern}:${color}:${roughness}:${metalness}:${JSON.stringify(extra)}`
    if (!materials.has(key)) {
      materials.set(key, engine.tracker.track(new THREE.MeshStandardMaterial({ map: texture(pattern), color, roughness, metalness, ...extra })))
    }
    return materials.get(key)!
  }
  return { surface }
}

/**
 * Soft image-based lighting for physically based materials: a neutral room environment, pre-filtered once, so
 * metal, glaze and varnish show believable reflections. `intensity` stays low so the scene's own lights lead.
 */
export async function environment(engine: SceneEngine, intensity: number) {
  const { RoomEnvironment } = await import('three/addons/environments/RoomEnvironment.js')
  if (engine.isDisposed) return
  const pmrem = new THREE.PMREMGenerator(engine.renderer)
  const room = new RoomEnvironment()
  const target = pmrem.fromScene(room, 0.04)
  room.dispose()
  pmrem.dispose()
  engine.tracker.track(target)
  engine.scene.environment = target.texture
  engine.scene.environmentIntensity = intensity
  engine.requestRender()
}
