// Midnight Mansion scene: an original low-poly cutaway of Ravensworth Manor.
//
// Built ONLY from the public game state (rooms, suspects, status). It never sees the solution, and nothing here
// hints at one: every suspect is drawn with the same care and in the same kind of place, furniture is chosen
// from the room's public name only, and an evidence marker appears in a room only after the public state says
// that room was searched. Picks become intentions for the page ({kind: 'suspect' | 'room' | 'files', id}); the
// page decides what to send, and only when the player presses an explicit button.
import * as THREE from 'three'
import type { SceneEngine } from './engine'
import type { SceneModule } from './types'
import { Walker, solidsOf } from './walker'
import { environment, surfaces, worldUV, type Pattern } from './textures'
import { addSurface } from './surface'

/** Local selection from the page. hover is 'kind:id' of the object under the mouse (from the engine). */
export interface MysteryFocus { suspect?: string, room?: string, desk?: boolean, pending?: string, hover?: string,
  /** Local selection of the notebook or the evidence board (highlight only). */
  prop?: 'notebook' | 'board' | ''
  /** The suspect whose reply is streaming in now: a talking gesture while words arrive. */
  talking?: string
  /** A one-shot reaction the page asks for after a NEW server verdict (keyed, so it never replays). */
  reaction?: { key: string, kind: 'won' | 'lost', accused?: string } | null
  /** The detective's flashlight (F): a local look only. */
  flashlight?: boolean
  /** The escape after the third strike (keyed, plays once): the lights die and lightning cracks. */
  escape?: { key: string } | null
  /** Text for the in-world surfaces (notebook, board), drawn by GameScene. */
  surfaces?: Record<string, unknown> }

// Four room plots around a central hall (x, z of the room's centre). The front edge (+z) is open: a cutaway.
const ROOM_SPOTS: [number, number][] = [[-4.4, -2.9], [4.4, -2.9], [-4.4, 2.6], [4.4, 2.6]]
const ROOM_W = 5.4
const ROOM_D = 4.2
const WALL_H = 1.7
const GOLD = 0xf5b942

type Theme = 'study' | 'conservatory' | 'library' | 'cellar' | 'parlour'
// A warm Victorian palette: oiled wood floors, patterned wallpaper tones above dark wainscoting.
const FLOORS: Record<Theme, number> = { study: 0x6b4428, conservatory: 0x7d806a, library: 0x5a3626, cellar: 0x5a534b, parlour: 0x6a4434 }
const WALLS: Record<Theme, number> = { study: 0x7c3f34, conservatory: 0x9fb59a, library: 0x3f5f4a, cellar: 0x6e655b, parlour: 0x6e4f72 }
const PANEL = 0x4a2e1d
const TRIM = 0xc89a52
const MOONLIGHT = 0x7f97d8

/** Furniture is picked from the public room name only. */
function themeOf(name: string): Theme {
  const n = name.toLowerCase()
  if (n.includes('study') || n.includes('office')) return 'study'
  if (n.includes('conservatory') || n.includes('garden') || n.includes('green')) return 'conservatory'
  if (n.includes('library') || n.includes('book')) return 'library'
  if (n.includes('cellar') || n.includes('wine') || n.includes('basement')) return 'cellar'
  return 'parlour'
}

// Costumes vary by position in the public suspect list only (never by anything secret), so every suspect is a
// distinct, recognisable silhouette: hat, outfit and a hand prop.
interface Costume {
  coat: number, accent: number, skin: number, hair: number, dress: boolean, height: number, trim: number
  hat: 'bun' | 'top' | 'wide' | 'cap' | 'bowler' | 'maid'
  prop: 'fan' | 'cane' | 'pearls' | 'lantern' | 'watch' | 'tray'
}
const COSTUMES: Costume[] = [
  { coat: 0x9c2f3a, accent: 0xeed8b8, skin: 0xf0d2b6, hair: 0x5a3220, dress: true, height: 0.97, trim: 0xd9b45a, hat: 'bun', prop: 'fan' },
  { coat: 0x233a5e, accent: 0xf1ede4, skin: 0xd8a983, hair: 0x2a221c, dress: false, height: 1.07, trim: 0xd9b45a, hat: 'top', prop: 'cane' },
  { coat: 0x5b3a7a, accent: 0xf3efe6, skin: 0xf2dcc6, hair: 0x1f1a18, dress: true, height: 1.0, trim: 0xc9a3e6, hat: 'wide', prop: 'pearls' },
  { coat: 0x3d6142, accent: 0xefe7d2, skin: 0xc28f66, hair: 0x6b4a2e, dress: false, height: 1.02, trim: 0x8a6a3a, hat: 'cap', prop: 'lantern' },
  { coat: 0xa67c32, accent: 0xf1ede4, skin: 0xe6bf9a, hair: 0x7a7066, dress: false, height: 1.04, trim: 0x5a3a1e, hat: 'bowler', prop: 'watch' },
  { coat: 0x23212b, accent: 0xf7f4ee, skin: 0xd4a27c, hair: 0x3a2a20, dress: true, height: 0.95, trim: 0xf7f4ee, hat: 'maid', prop: 'tray' },
]

function build(engine: SceneEngine, state: any, focus: MysteryFocus) {
  const t = <T extends { dispose: () => void }>(x: T) => engine.tracker.track(x)
  const mats = new Map<number, THREE.MeshStandardMaterial>()
  const mat = (color: number, extra: THREE.MeshStandardMaterialParameters = {}) => {
    if (Object.keys(extra).length) return t(new THREE.MeshStandardMaterial({ color, roughness: 0.85, ...extra }))
    if (!mats.has(color)) mats.set(color, t(new THREE.MeshStandardMaterial({ color, roughness: 0.85 })))
    return mats.get(color)!
  }
  const shadows = engine.renderer.shadowMap.enabled
  const box = (w: number, h: number, d: number, color: number | THREE.Material, x = 0, y = 0, z = 0) => {
    const mesh = new THREE.Mesh(t(new THREE.BoxGeometry(w, h, d)), typeof color === 'number' ? mat(color) : color)
    mesh.position.set(x, y, z)
    mesh.castShadow = shadows
    mesh.receiveShadow = shadows
    return mesh
  }
  const cyl = (rt: number, rb: number, h: number, color: number | THREE.Material, seg = 10) => {
    const mesh = new THREE.Mesh(t(new THREE.CylinderGeometry(rt, rb, h, seg)), typeof color === 'number' ? mat(color) : color)
    mesh.castShadow = shadows
    return mesh
  }

  // Realism pass: textured, physically based surfaces (procedural textures, scene/textures.ts) under soft
  // image-based light, so varnished wood, brass and glass catch the lamplight.
  const { surface } = surfaces(engine, engine.qualityLevel)
  const tex = (pattern: Pattern, color: number, roughness: number, metalness = 0) => surface(pattern, color, roughness, metalness)
  /** A box whose texture keeps its real size (perUnit repeats per world unit) however long the box is. */
  const tbox = (w: number, h: number, d: number, material: THREE.Material, x = 0, y = 0, z = 0, perUnit = 0.7) => {
    const mesh = box(w, h, d, material, x, y, z)
    worldUV(mesh.geometry, perUnit)
    return mesh
  }
  const brass = mat(TRIM, { roughness: 0.32, metalness: 0.75 })
  void environment(engine, 0.35)
  const solids: THREE.Box3[] = [] // what the detective bumps into (collected before merging)

  const root = new THREE.Group()
  engine.scene.add(root)
  engine.scene.fog = new THREE.Fog(0x140c10, 22, 40)
  const lampColor = 0xffc27a

  // ---- light: warm lamplight inside, a soft moonlit rim from the tall windows behind ----
  engine.scene.add(new THREE.HemisphereLight(0xffd6a6, 0x24140f, 0.6))
  const key = new THREE.DirectionalLight(0xffe0b8, 1.15)
  key.position.set(-7, 12, 9)
  key.castShadow = shadows
  key.shadow.mapSize.set(1024, 1024)
  Object.assign(key.shadow.camera, { left: -11, right: 11, top: 9, bottom: -9, near: 1, far: 40 })
  key.shadow.bias = -0.0005
  engine.scene.add(key)
  const rim = new THREE.DirectionalLight(MOONLIGHT, 0.55)
  rim.position.set(4, 8, -12)
  engine.scene.add(rim)

  // ---- the house shell: plinth with a brass edge, parquet hall, tall back wall with windows and a balcony ----
  const shell = new THREE.Group()
  root.add(shell)
  shell.add(tbox(16.2, 0.4, 12.2, tex('stone', 0x8c8072, 0.85), 0, -0.2, 0, 0.45), box(16.3, 0.06, 12.3, brass, 0, -0.02, 0))
  shell.add(tbox(3.4, 0.05, 10, tex('parquet', 0x9a6a40, 0.5), 0, 0.03, 0.2, 0.9))
  const rugBorder = tbox(3.0, 0.03, 9.4, tex('fabric', 0xc49a48, 0.95), 0, 0.06, 0.2, 1.2)
  const hallRug = tbox(2.7, 0.04, 9.1, tex('fabric', 0x8a2a36, 0.95), 0, 0.07, 0.2, 1.4)
  rugBorder.castShadow = false
  hallRug.castShadow = false
  shell.add(rugBorder, hallRug)
  const BACK_H = 3.5
  shell.add(tbox(16.2, BACK_H, 0.25, tex('wallpaper', 0x6e4040, 0.9), 0, BACK_H / 2, -5.15, 0.6), // wallpaper
    tbox(16.2, 0.9, 0.3, tex('panel', 0x6a4430, 0.55), 0, 0.45, -5.12, 1.0), box(16.2, 0.06, 0.34, brass, 0, 0.92, -5.1),
    box(16.2, 0.12, 0.34, brass, 0, BACK_H, -5.1))
  const pane = mat(MOONLIGHT, { emissive: MOONLIGHT, emissiveIntensity: 0.55, roughness: 0.3 })
  for (const wx of [-5.4, 0, 5.4]) {                                          // tall arched windows above the gallery
    shell.add(box(1.2, 1.0, 0.08, 0x2f1d12, wx, 2.95, -5.0), box(1.0, 0.85, 0.06, pane, wx, 2.95, -4.97),
      box(0.05, 0.85, 0.08, 0x2f1d12, wx, 2.95, -4.94), box(1.0, 0.05, 0.08, 0x2f1d12, wx, 2.95, -4.94))
    const arch = new THREE.Mesh(t(new THREE.CircleGeometry(0.5, 16, 0, Math.PI)), pane)
    arch.position.set(wx, 3.45, -4.96)
    shell.add(arch)
  }
  // The gallery balcony: a shallow walkway along the back wall with a rail on turned balusters.
  shell.add(box(16.2, 0.12, 0.55, 0x5a3820, 0, 2.3, -4.8), box(16.2, 0.16, 0.06, TRIM, 0, 2.22, -4.52),
    box(16.2, 0.07, 0.1, 0x5a3820, 0, 2.78, -4.55))
  for (const bx of [-6.5, -2.2, 2.2, 6.5]) shell.add(box(0.12, 0.35, 0.4, PANEL, bx, 2.06, -4.85))
  const balusters = new THREE.InstancedMesh(t(new THREE.CylinderGeometry(0.03, 0.04, 0.46, 6)), mat(0xd6b06a, { roughness: 0.5 }), 54)
  const place = new THREE.Matrix4()
  for (let i = 0; i < 54; i += 1) balusters.setMatrixAt(i, place.makeTranslation(-7.95 + i * 0.3, 2.53, -4.55))
  shell.add(balusters)

  // A gold outline drawn as four thin bars: used for the selected room, suspect base and desk.
  const goldMat = mat(GOLD, { emissive: GOLD, emissiveIntensity: 0.7, roughness: 0.4 })
  const hoverMat = mat(0xdcd6ff, { emissive: 0xdcd6ff, emissiveIntensity: 0.35, roughness: 0.6, transparent: true, opacity: 0.7 })
  /** One look for every interactable: selected = solid gold, hovered = pale outline, otherwise none. */
  function setOutline(group: THREE.Group, mode: 'off' | 'hover' | 'selected') {
    group.visible = mode !== 'off'
    const material = mode === 'hover' ? hoverMat : goldMat
    for (const child of group.children) (child as THREE.Mesh).material = material
  }
  function outline(w: number, d: number) {
    const group = new THREE.Group()
    const bar = 0.09
    group.add(box(w, 0.06, bar, goldMat, 0, 0, -d / 2), box(w, 0.06, bar, goldMat, 0, 0, d / 2),
      box(bar, 0.06, d, goldMat, -w / 2, 0, 0), box(bar, 0.06, d, goldMat, w / 2, 0, 0))
    group.traverse(o => { o.castShadow = false })
    group.visible = false
    return group
  }

  // ---- rooms ----
  interface RoomBits { floor: THREE.Mesh, ring: THREE.Group, marker: THREE.Group, lamp: THREE.PointLight, glint: THREE.Mesh }
  const roomBits = new Map<string, RoomBits>()
  const rooms: any[] = (state?.rooms ?? []).slice(0, ROOM_SPOTS.length)
  rooms.forEach((room, index) => {
    const [x, z] = ROOM_SPOTS[index]!
    const theme = themeOf(room.name)
    const group = new THREE.Group()
    group.position.set(x, 0, z)
    root.add(group)

    const floor = tbox(ROOM_W, 0.16, ROOM_D, theme === 'cellar' ? tex('stone', 0x9a9082, 0.9) : tex('planks', FLOORS[theme], 0.55), 0, 0.08, 0, 0.6)
    group.add(floor)
    // Cutaway walls: the far side and the outer side only, so the camera always sees in. Each wall is
    // wallpaper above dark wood wainscoting, with a chair rail and a crown moulding.
    const outer = x < 0 ? -1 : 1
    const top = WALL_H + 0.16
    const paper = theme === 'cellar' ? tex('stone', WALLS[theme], 0.92) : tex('wallpaper', WALLS[theme], 0.9)
    const wainscot = tex('panel', 0x6a4430, 0.55)
    group.add(tbox(ROOM_W, WALL_H, 0.18, paper, 0, WALL_H / 2 + 0.16, -ROOM_D / 2, 0.6),
      tbox(ROOM_W, 0.72, 0.22, wainscot, 0, 0.52, -ROOM_D / 2, 1.0), box(ROOM_W, 0.05, 0.26, brass, 0, 0.9, -ROOM_D / 2),
      box(ROOM_W + 0.1, 0.09, 0.28, brass, 0, top, -ROOM_D / 2))
    group.add(tbox(0.18, WALL_H, ROOM_D, paper, outer * ROOM_W / 2, WALL_H / 2 + 0.16, 0, 0.6),
      tbox(0.22, 0.72, ROOM_D, wainscot, outer * ROOM_W / 2, 0.52, 0, 1.0), box(0.26, 0.05, ROOM_D, brass, outer * ROOM_W / 2, 0.9, 0),
      box(0.28, 0.09, ROOM_D + 0.1, brass, outer * ROOM_W / 2, top, 0))
    // A moonlit window in the outer wall.
    const wx = outer * (ROOM_W / 2 - 0.1)
    group.add(box(0.06, 0.82, 1.1, 0x2f1d12, wx, 1.32, 0.55), box(0.05, 0.7, 0.95, pane, wx - outer * 0.02, 1.32, 0.55),
      box(0.07, 0.04, 0.95, 0x2f1d12, wx - outer * 0.03, 1.32, 0.55))
    // A low skirting on the hall side marks the doorway without hiding the room.
    group.add(box(0.14, 0.35, ROOM_D * 0.3, PANEL, -outer * ROOM_W / 2, 0.33, -ROOM_D * 0.35))
    group.add(box(0.14, 0.35, ROOM_D * 0.3, PANEL, -outer * ROOM_W / 2, 0.33, ROOM_D * 0.35))

    furnish(group, theme, outer)

    // A standing lamp with a glowing shade is the room's warm light.
    const lamp = new THREE.PointLight(lampColor, 10, 7, 1.5)
    lamp.position.set(outer * 1.6, 1.75, -1.1)
    group.add(lamp)
    const shade = cyl(0.14, 0.27, 0.28, mat(0xffd08a, { emissive: 0xffb860, emissiveIntensity: 0.9 }), 14)
    shade.position.set(outer * 1.6, 1.72, -1.1)
    const pole = cyl(0.025, 0.025, 1.5, 0x8a6a3a, 6)
    pole.position.set(outer * 1.6, 0.92, -1.1)
    const foot = cyl(0.16, 0.19, 0.05, 0x8a6a3a, 12)
    foot.position.set(outer * 1.6, 0.19, -1.1)
    group.add(shade, pole, foot)

    const ring = outline(ROOM_W + 0.15, ROOM_D + 0.15)
    ring.position.y = 0.2
    group.add(ring)

    // Evidence marker: shown only once the public state says this room has been searched. It marks "searched
    // here", not what was found: the notebook (HTML) shows the actual clue text from the server.
    const marker = new THREE.Group()
    const card = box(0.42, 0.03, 0.3, mat(0xf2e6c8, { emissive: 0x6b5a2a, emissiveIntensity: 0.3 }), 0, 0.2, 0)
    const pin = new THREE.Mesh(t(new THREE.OctahedronGeometry(0.16)), mat(GOLD, { emissive: GOLD, emissiveIntensity: 0.9 }))
    pin.position.y = 0.75
    marker.add(card, pin)
    marker.position.set(-outer * 0.9, 0, 0.9)
    marker.visible = false
    group.add(marker)

    // A faint glint where something may be hidden: shown only for an UNSEARCHED room the detective can reach
    // (every room has one in the same spot, so it says nothing about the solution).
    const glint = new THREE.Mesh(t(new THREE.OctahedronGeometry(0.11)), mat(0xfff0c0, { emissive: 0xffe08a,
      emissiveIntensity: 1.6, transparent: true, opacity: 0.75 }))
    glint.position.set(-outer * 0.9, 0.55, 0.9)
    glint.visible = false
    glint.userData.live = true
    group.add(glint)

    engine.makePickable(floor, { kind: 'room', id: room.id, label: `Room: ${room.name}` })
    // A revealed clue marker selects its room, like the floor: the notebook shows what was found there.
    engine.makePickable(marker, { kind: 'room', id: room.id, label: `Clue found in the ${room.name}` })
    solidsOf(group, solids)
    engine.mergeStatic(group, [floor, ring, marker, glint])
    roomBits.set(room.id, { floor, ring, marker, lamp, glint })
  })

  function furnish(group: THREE.Group, theme: Theme, outer: number) {
    const wood = tex('planks', 0x8a5c38, 0.45)
    const dark = tex('planks', 0x5a3a26, 0.5)
    // A framed painting on every back wall: decoration only, the same in every room.
    group.add(box(1.0, 0.7, 0.04, 0x8a6a35, -outer * 1.4, 1.25, -ROOM_D / 2 + 0.12),
      box(0.86, 0.56, 0.05, 0x2f3f5a, -outer * 1.4, 1.25, -ROOM_D / 2 + 0.14))
    if (theme === 'study') {
      group.add(box(1.3, 1.0, 0.35, 0x6a6460, outer * 1.9, 0.66, -ROOM_D / 2 + 0.28),  // fireplace
        box(0.7, 0.5, 0.1, 0x1a1414, outer * 1.9, 0.45, -ROOM_D / 2 + 0.42),
        box(1.5, 0.08, 0.45, 0x4e4844, outer * 1.9, 1.2, -ROOM_D / 2 + 0.3))
      const embers = new THREE.PointLight(0xff7a3a, 2.5, 2.5, 2)
      embers.position.set(outer * 1.9, 0.5, -ROOM_D / 2 + 0.7)
      group.add(embers)
      group.add(tbox(1.7, 0.1, 0.8, wood, outer * 0.6, 0.85, -0.9, 1.5))               // writing desk
      group.add(tbox(1.5, 0.7, 0.6, dark, outer * 0.6, 0.5, -0.9, 1.5))
      group.add(box(0.6, 0.08, 0.6, 0x7a2e2e, outer * 0.6, 0.55, -0.1))          // chair seat
      group.add(box(0.6, 0.7, 0.1, 0x7a2e2e, outer * 0.6, 0.9, 0.18))
      group.add(tbox(0.5, 1.4, 1.6, dark, outer * 2.35, 0.86, 0.2, 1.5))               // cabinet
      const globe = new THREE.Mesh(t(new THREE.SphereGeometry(0.26, 14, 10)), mat(0x3f6e8a))
      globe.position.set(-outer * 1.6, 1.05, -1.3)
      group.add(globe, tbox(0.08, 0.8, 0.08, dark, -outer * 1.6, 0.55, -1.3, 1.5))
    } else if (theme === 'conservatory') {
      const glass = mat(0x9fd3d8, { transparent: true, opacity: 0.25, roughness: 0.1 })
      group.add(box(2.6, 1.3, 0.05, glass, 0, 1.2, -1.95))
      for (const [px, pz, s] of [[-1.7, -1.2, 1], [1.8, -1.1, 1.2], [-0.4, 1.1, 0.8], [outer * 2.1, 1.2, 1.1]] as const) {
        const pot = cyl(0.25 * s, 0.18 * s, 0.4 * s, 0x9a5a3a)
        pot.position.set(px, 0.36 * s, pz)
        const leaves = new THREE.Mesh(t(new THREE.IcosahedronGeometry(0.45 * s, 0)), mat(0x4f8a4a))
        leaves.position.set(px, 0.85 * s + 0.2, pz)
        leaves.castShadow = shadows
        group.add(pot, leaves)
      }
      group.add(box(1.6, 0.08, 0.5, 0xd8d2c0, 0.4, 0.5, 0.1), box(0.08, 0.35, 0.45, 0xd8d2c0, -0.3, 0.3, 0.1),
        box(0.08, 0.35, 0.45, 0xd8d2c0, 1.1, 0.3, 0.1))                          // garden bench
    } else if (theme === 'library') {
      const spines = [0x7a2e2e, 0x2f4f7a, 0x3f6b46, 0xb08a3e, 0x5a3d6b]
      for (let s = 0; s < 3; s += 1) {
        const sx = -1.8 + s * 1.8
        group.add(tbox(1.5, 1.6, 0.4, dark, sx, 0.96, -1.8, 1.5))                       // tall shelves on the back wall
        for (let row = 0; row < 3; row += 1) {
          group.add(box(1.3, 0.32, 0.28, spines[(s + row) % spines.length]!, sx, 0.45 + row * 0.48, -1.68))
        }
      }
      group.add(tbox(1.4, 0.08, 0.8, wood, -outer * 0.4, 0.75, 0.6, 1.5), tbox(1.2, 0.6, 0.6, dark, -outer * 0.4, 0.45, 0.6, 1.5))
      const ladder = box(0.5, 1.8, 0.06, 0x8a6a45, outer * 2.0, 1.05, -1.45)
      ladder.rotation.x = -0.25
      group.add(ladder)
    } else if (theme === 'cellar') {
      for (const [px, pz] of [[-1.8, -1.3], [-0.9, -1.3], [0, -1.3], [-1.35, -1.3]] as const) {
        const barrel = cyl(0.36, 0.36, 0.8, 0x6b4a2f, 12)
        barrel.rotation.z = Math.PI / 2
        barrel.position.set(px === -1.35 ? -1.35 : px, px === -1.35 ? 1.0 : 0.52, pz)
        group.add(barrel)
      }
      group.add(tbox(0.5, 1.6, 2.2, dark, outer * 2.3, 0.96, 0.1, 1.5))                 // wine rack
      for (let r = 0; r < 4; r += 1) group.add(box(0.42, 0.06, 2.1, 0x2a1d14, outer * 2.25, 0.4 + r * 0.38, 0.1))
      group.add(box(0.9, 0.8, 0.9, 0x5d5a52, 1.0, 0.56, 1.0))                     // stone block
    } else {
      group.add(box(1.4, 0.5, 0.7, 0x6d4a8c, 0, 0.42, -1.2), box(1.4, 0.6, 0.15, 0x6d4a8c, 0, 0.75, -1.55))
      group.add(tbox(0.9, 0.06, 0.9, wood, 0, 0.6, 0.4, 1.5), tbox(0.1, 0.45, 0.1, dark, 0, 0.36, 0.4, 1.5))
    }
  }

  // ---- the hall: a tall clock at the back (midnight is in the public intro) and two wall sconces ----
  const clock = new THREE.Group()
  clock.add(box(0.6, 2.0, 0.4, 0x3e2a1d, 0, 1.0, 0), box(0.44, 0.44, 0.05, 0xe8dcc0, 0, 1.6, 0.22),
    box(0.04, 0.18, 0.02, 0x1a1414, 0, 1.68, 0.26), box(0.2, 0.4, 0.04, 0x8a7a50, 0, 0.8, 0.21))
  clock.position.set(0, 0, -4.7)
  shell.add(clock)
  for (const sx of [-1.4, 1.4]) {
    const sconce = new THREE.Mesh(t(new THREE.SphereGeometry(0.09, 8, 6)), mat(lampColor, { emissive: lampColor, emissiveIntensity: 1.2 }))
    sconce.position.set(sx, 1.7, -4.9)
    shell.add(sconce)
  }
  solidsOf(shell, solids)
  engine.mergeStatic(shell)
  const hallLight = new THREE.PointLight(lampColor, 5, 7, 1.6)
  hallLight.position.set(0, 2.6, -2.5)
  root.add(hallLight)

  // ---- suspects: costumed figures gathered in the hall, facing the viewer ----
  const sphere = (r: number, color: number | THREE.Material, x = 0, y = 0, z = 0, ws = 14, hs = 10) => {
    const mesh = new THREE.Mesh(t(new THREE.SphereGeometry(r, ws, hs)), typeof color === 'number' ? mat(color) : color)
    mesh.position.set(x, y, z)
    mesh.castShadow = shadows
    return mesh
  }
  const at = <M extends THREE.Object3D>(mesh: M, x: number, y: number, z = 0, rx = 0, rz = 0) => {
    mesh.position.set(x, y, z)
    mesh.rotation.set(rx, 0, rz)
    return mesh
  }
  function dress(c: Costume): THREE.Object3D[] {
    const parts: THREE.Object3D[] = []
    const trousers = 0x1e1a20
    if (c.dress) {
      parts.push(at(cyl(0.22, 0.52, 0.95, c.coat, 16), 0, 0.5), at(cyl(0.53, 0.55, 0.06, c.trim, 16), 0, 0.05),
        at(cyl(0.19, 0.23, 0.5, c.coat, 14), 0, 1.15))
    } else {
      parts.push(at(cyl(0.09, 0.08, 0.62, trousers, 8), -0.12, 0.33), at(cyl(0.09, 0.08, 0.62, trousers, 8), 0.12, 0.33),
        at(box(0.14, 0.07, 0.24, 0x141014), -0.12, 0.04, 0.05), at(box(0.14, 0.07, 0.24, 0x141014), 0.12, 0.04, 0.05),
        at(cyl(0.26, 0.33, 0.82, c.coat, 12), 0, 0.98),                       // frock coat with tails
        at(box(0.17, 0.42, 0.05, c.accent, 0, 0, 0), 0, 1.13, 0.27),           // shirt front
        at(box(0.08, 0.1, 0.03, c.trim, 0, 0, 0), 0, 1.3, 0.3))                // cravat
    }
    const width = c.dress ? 0.27 : 0.33
    parts.push(at(box(c.dress ? 0.5 : 0.64, 0.14, 0.32, c.coat), 0, 1.38),
      at(cyl(0.065, 0.08, 0.62, c.coat, 8), -width, 1.08, 0, 0, -0.12), at(cyl(0.065, 0.08, 0.62, c.coat, 8), width, 1.08, 0, 0, 0.12),
      sphere(0.07, c.skin, -width - 0.04, 0.76), sphere(0.07, c.skin, width + 0.04, 0.76),
      at(cyl(0.07, 0.08, 0.12, c.skin, 8), 0, 1.5), sphere(0.2, c.skin, 0, 1.68, 0, 18, 14),
      sphere(0.028, 0x1a1414, -0.07, 1.71, 0.18, 6, 4), sphere(0.028, 0x1a1414, 0.07, 1.71, 0.18, 6, 4))
    const hair = new THREE.Mesh(t(new THREE.SphereGeometry(0.212, 16, 8, 0, Math.PI * 2, 0, Math.PI / 2.1)), mat(c.hair))
    parts.push(at(hair, 0, 1.7, -0.02, -0.25))
    const dark = 0x15121a
    if (c.hat === 'top') {
      parts.push(at(cyl(0.3, 0.3, 0.03, dark, 18), 0, 1.86), at(cyl(0.18, 0.18, 0.36, dark, 18), 0, 2.05),
        at(cyl(0.186, 0.186, 0.06, c.trim, 18), 0, 1.91))
    } else if (c.hat === 'bowler') {
      const dome = new THREE.Mesh(t(new THREE.SphereGeometry(0.19, 16, 8, 0, Math.PI * 2, 0, Math.PI / 2)), mat(dark))
      parts.push(at(cyl(0.27, 0.27, 0.03, dark, 18), 0, 1.85), at(dome, 0, 1.86),
        at(box(0.14, 0.03, 0.03, c.hair), 0, 1.6, 0.19))                       // moustache
    } else if (c.hat === 'cap') {
      parts.push(at(cyl(0.22, 0.23, 0.1, 0x4a4036, 16), 0, 1.86), at(box(0.22, 0.025, 0.16, 0x4a4036), 0, 1.83, 0.2))
    } else if (c.hat === 'wide') {
      const feather = box(0.04, 0.32, 0.02, c.trim)
      parts.push(at(cyl(0.42, 0.42, 0.025, c.coat, 20), 0, 1.86), at(cyl(0.17, 0.2, 0.15, c.coat, 16), 0, 1.94),
        at(feather, 0.17, 2.04, 0, 0, -0.5))
    } else if (c.hat === 'bun') {
      parts.push(sphere(0.12, c.hair, 0, 1.86, -0.1))
    } else {
      parts.push(at(box(0.3, 0.07, 0.15, c.accent), 0, 1.87, -0.02),
        at(box(0.38, 0.62, 0.03, c.accent), 0, 0.62, 0.4, -0.3))               // apron
    }
    const hand = width + 0.06
    if (c.prop === 'fan') parts.push(at(box(0.26, 0.17, 0.02, c.trim), hand, 0.84, 0.12, 0, 0.4))
    if (c.prop === 'cane') parts.push(at(cyl(0.025, 0.025, 0.8, 0x2a1a10, 6), hand + 0.04, 0.42, 0.08), sphere(0.05, c.trim, hand + 0.04, 0.84, 0.08))
    if (c.prop === 'pearls') {
      const pearls = new THREE.Mesh(t(new THREE.TorusGeometry(0.14, 0.022, 6, 18)), mat(0xf6f1e6, { roughness: 0.3 }))
      parts.push(at(pearls, 0, 1.44, 0.03, Math.PI / 2 - 0.2))
    }
    if (c.prop === 'lantern') {
      parts.push(at(box(0.13, 0.17, 0.13, mat(0xffc66b, { emissive: 0xffa640, emissiveIntensity: 1.1 })), hand, 0.6, 0.1),
        at(box(0.15, 0.03, 0.15, 0x2a1a10), hand, 0.7, 0.1))
    }
    if (c.prop === 'watch') parts.push(sphere(0.045, c.trim, 0.14, 1.05, 0.3, 10, 6), at(box(0.16, 0.012, 0.012, c.trim), 0.06, 1.1, 0.3))
    if (c.prop === 'tray') parts.push(at(cyl(0.18, 0.18, 0.02, 0xcfd3d8, 16), hand, 0.98, 0.16))
    return parts
  }

  interface FigureBits { group: THREE.Group, ring: THREE.Group, turn: number }
  const figures = new Map<string, FigureBits>()
  const suspects: any[] = state?.suspects ?? []
  suspects.forEach((suspect, index) => {
    const costume = COSTUMES[index % COSTUMES.length]!
    const figure = new THREE.Group()
    const body = new THREE.Group()
    body.add(...dress(costume))
    body.scale.setScalar(costume.height)
    figure.add(body)
    const ring = outline(0.95, 0.95)
    ring.position.y = 0.05
    figure.add(ring)
    // A plain base disc gives every figure the same footprint and a bigger, easier click target.
    figure.add(at(cyl(0.48, 0.5, 0.06, 0x2a1d16, 20), 0, 0.03))

    // Staggered down the hall (alternating sides) so no figure hides another from the default camera.
    const count = suspects.length
    const step = count > 1 ? 6.2 / (count - 1) : 0
    figure.position.set(index % 2 ? 0.75 : -0.75, 0, -3.6 + index * step)
    figure.rotation.y = index % 2 ? -0.35 : 0.35
    root.add(figure)
    engine.mergeStatic(figure, [ring])
    engine.makePickable(figure, { kind: 'suspect', id: suspect.id, label: `Suspect: ${suspect.name}` })
    figures.set(suspect.id, { group: figure, ring, turn: figure.rotation.y })
  })

  // ---- the case-file desk at the front of the hall ----
  const desk = new THREE.Group()
  desk.add(tbox(2.0, 0.12, 0.95, tex('planks', 0x8a5c38, 0.35), 0, 0.82, 0, 1.2), tbox(1.8, 0.76, 0.75, tex('panel', 0x5a3a26, 0.5), 0, 0.38, 0, 1.2))
  const papers = [box(0.5, 0.05, 0.36, 0xece2c6, -0.45, 0.91, 0.05), box(0.45, 0.12, 0.34, 0xd8c9a0, 0.15, 0.94, -0.1),
    box(0.4, 0.04, 0.3, 0xf2ead6, 0.6, 0.9, 0.12)]
  papers[0]!.rotation.y = 0.2
  desk.add(...papers)
  const deskLamp = new THREE.PointLight(lampColor, 4, 4, 1.8)
  deskLamp.position.set(-0.7, 1.5, 0)
  const shade = cyl(0.08, 0.2, 0.2, mat(0x2f5a3a, { emissive: 0x2f5a3a, emissiveIntensity: 0.4 }), 12)
  shade.position.set(-0.7, 1.25, -0.2)
  desk.add(deskLamp, shade, box(0.04, 0.35, 0.04, 0x8a7a50, -0.7, 1.05, -0.2))
  const deskRing = outline(2.3, 1.25)
  deskRing.position.y = 0.05
  desk.add(deskRing)
  desk.position.set(0, 0, 4.6)
  root.add(desk)
  solidsOf(desk, solids)
  engine.mergeStatic(desk, [deskRing])
  engine.makePickable(desk, { kind: 'files', id: 'desk', label: 'Case files desk: consult the files' })

  // ---- the detective's notebook, propped open on a reading stand on the desk (Decision 129) ----
  // Its right-hand page is a text surface: the interview, the evidence to present, the case files, the clues and
  // the brief all appear here (public data only). The page aligns real inputs to it while the player inspects it.
  const notebook = new THREE.Group()
  notebook.add(box(1.34, 0.96, 0.05, 0x7a2a22, 0, 0, -0.04), box(0.05, 0.98, 0.07, GOLD, -0.67, 0, -0.02),
    box(0.9, 0.06, 0.14, 0x4a3020, 0, -0.5, 0.04))
  const notebookPage = addSurface(engine, 'notebook', { width: 1.24, height: 0.88, tone: 'paper', scale: 1 / 17 })
  notebookPage.mesh.position.set(0, 0, 0.0)
  notebook.add(notebookPage.mesh)
  notebook.position.set(0.35, 1.38, 4.32)
  notebook.rotation.set(-0.32, -0.08, 0)
  root.add(notebook)
  engine.mergeStatic(notebook, [notebookPage.mesh])
  const notebookRing = outline(1.4, 0.5)
  notebookRing.position.set(0.35, 0.9, 4.3)
  root.add(notebookRing)
  engine.makePickable(notebook, { kind: 'notebook', id: 'notebook', label: 'Notebook: interviews, evidence and clues' })

  // ---- the evidence board on an easel beside the desk: strikes, the accusation and the verdict ----
  const board = new THREE.Group()
  const legWood = 0x4a3020
  board.add(at(cyl(0.035, 0.04, 2.0, legWood, 6), -0.55, 1.0, -0.02, -0.08, 0.08), at(cyl(0.035, 0.04, 2.0, legWood, 6), 0.55, 1.0, -0.02, -0.08, -0.08),
    at(cyl(0.035, 0.04, 2.0, legWood, 6), 0, 0.95, -0.35, -0.2, 0),
    box(1.66, 1.2, 0.06, 0x5a3a22, 0, 1.55, 0.08))
  const boardFace = addSurface(engine, 'board', { width: 1.54, height: 1.08, tone: 'cork', scale: 1 / 15 })
  boardFace.mesh.position.set(0, 1.55, 0.115)
  board.add(boardFace.mesh)
  board.position.set(-1.35, 0, 4.0)
  board.rotation.y = -0.15
  root.add(board)
  solidsOf(board, solids, 0.04)
  engine.mergeStatic(board, [boardFace.mesh])
  const boardRing = outline(1.6, 0.8)
  boardRing.position.set(-1.35, 0.05, 4.0)
  boardRing.rotation.y = -0.15
  root.add(boardRing)
  engine.makePickable(board, { kind: 'board', id: 'board', label: 'Evidence board: strikes and the accusation' })

  // ---- the detective: the player's own character (WASD), in a tweed Inverness coat and deerstalker ----
  // Same proportions as the suspects, but with separate legs and arms that pivot at the hip and shoulder so the
  // walk cycle swings them. Not pickable: E uses whatever is near.
  const detective = new THREE.Group()
  const detBody = new THREE.Group()
  detective.add(detBody)
  const tweed = tex('fabric', 0x8a6c4a, 0.9)
  const trousers = mat(0x2e2a28)
  const skin = 0xe8c4a2
  function limb(x: number, y: number, length: number, top: number, bottom: number, material: THREE.Material, end: THREE.Mesh) {
    const pivot = new THREE.Group()
    pivot.position.set(x, y, 0)
    const part = cyl(top, bottom, length, material, 10)
    part.position.y = -length / 2
    end.position.y = -length - 0.02
    pivot.add(part, end)
    return pivot
  }
  const legL = limb(-0.11, 0.72, 0.66, 0.085, 0.072, trousers, box(0.14, 0.08, 0.26, 0x16110f, 0, 0, 0.05))
  const legR = limb(0.11, 0.72, 0.66, 0.085, 0.072, trousers, box(0.14, 0.08, 0.26, 0x16110f, 0, 0, 0.05))
  const armL = limb(-0.31, 1.38, 0.58, 0.07, 0.065, tweed, sphere(0.065, skin))
  const armR = limb(0.31, 1.38, 0.58, 0.07, 0.065, tweed, sphere(0.065, skin))
  for (const leg of [legL, legR]) (leg.children[1] as THREE.Mesh).position.z = 0.05
  const lens = new THREE.Mesh(t(new THREE.TorusGeometry(0.07, 0.014, 6, 16)), brass)
  lens.position.set(0, -0.68, 0.07)
  armR.add(lens)
  const coat = cyl(0.25, 0.36, 0.9, tweed, 16)
  coat.position.y = 1.02
  const cape = cyl(0.3, 0.43, 0.34, tweed, 16)
  cape.position.y = 1.24
  detBody.add(coat, cape, at(box(0.15, 0.36, 0.05, 0xefe8da), 0, 1.24, 0.26), at(box(0.2, 0.08, 0.05, 0x7a2a22), 0, 1.4, 0.26),
    at(cyl(0.065, 0.075, 0.12, skin, 8), 0, 1.49), sphere(0.19, skin, 0, 1.66, 0, 18, 14),
    sphere(0.026, 0x1a1414, -0.065, 1.69, 0.17, 6, 4), sphere(0.026, 0x1a1414, 0.065, 1.69, 0.17, 6, 4),
    at(box(0.12, 0.025, 0.03, 0x5a3a26), 0, 1.6, 0.18))
  const cap = new THREE.Mesh(t(new THREE.SphereGeometry(0.205, 16, 8, 0, Math.PI * 2, 0, Math.PI / 2)), tweed)
  cap.position.y = 1.72
  detBody.add(cap, at(box(0.2, 0.025, 0.14, tweed), 0, 1.74, 0.22, 0.2), at(box(0.2, 0.025, 0.12, tweed), 0, 1.74, -0.22, -0.2))
  detBody.add(legL, legR, armL, armR)
  root.add(detective)
  for (const part of [legL, legR, armL, armR]) engine.mergeStatic(part)
  engine.mergeStatic(detBody, [legL, legR, armL, armR])
  // A soft lantern glow travels with the detective, so the hall stays readable around them.
  const lantern = new THREE.PointLight(0xffc98a, 2.2, 3.5, 1.8)
  lantern.position.set(0, 1.9, 0.4)
  detective.add(lantern)
  // The flashlight (F): always in the scene so switching it never recompiles shaders; off = intensity 0.
  const flashlight = new THREE.SpotLight(0xfff1d6, 0, 9, 0.42, 0.55, 1.4)
  flashlight.position.set(0.25, 1.35, 0.25)
  flashlight.target.position.set(0, 0.2, 4)
  detective.add(flashlight, flashlight.target)
  const FLASH = { low: 14, medium: 18, high: 22 }[engine.qualityLevel]

  // Dust motes in the lamplight: how many follows graphics quality (none on low); they drift only while the
  // flashlight is on (where they show), so the scene still renders on demand the rest of the time.
  const DUST = { low: 0, medium: 140, high: 280 }[engine.qualityLevel]
  let dust: THREE.Points | null = null
  if (DUST) {
    const positions = new Float32Array(DUST * 3)
    for (let i = 0; i < DUST; i += 1) {
      positions[i * 3] = (Math.random() - 0.5) * 14
      positions[i * 3 + 1] = 0.3 + Math.random() * 2.6
      positions[i * 3 + 2] = (Math.random() - 0.5) * 10
    }
    const geometry = t(new THREE.BufferGeometry())
    geometry.setAttribute('position', new THREE.BufferAttribute(positions, 3))
    dust = new THREE.Points(geometry, t(new THREE.PointsMaterial({ color: 0xffe6b8, size: 0.035, transparent: true,
      opacity: 0.45, depthWrite: false })))
    root.add(dust)
  }
  function dustStep(dt: number) {
    if (!dust || !flashOn) return false
    const attr = dust.geometry.getAttribute('position') as THREE.BufferAttribute
    const array = attr.array as Float32Array
    for (let i = 0; i < DUST; i += 1) {
      array[i * 3 + 1]! -= dt * 0.05
      array[i * 3]! += Math.sin((array[i * 3 + 1]! + i) * 2) * dt * 0.03
      if (array[i * 3 + 1]! < 0.2) array[i * 3 + 1] = 2.9
    }
    attr.needsUpdate = true
    return true
  }
  let flashOn = false

  // People are round obstacles; everything else comes from the built furniture and walls.
  const circles = [...figures.values()].map(bits => ({ x: bits.group.position.x, z: bits.group.position.z, r: 0.33 }))
  const walker = new Walker(engine, { root: detective, body: detBody, legL, legR, armL, armR }, {
    spawn: [0.95, 3.4], facing: Math.PI, speed: 2.7, radius: 0.28,
    bounds: { minX: -7.3, maxX: 7.3, minZ: -5.0, maxZ: 6.0 }, solids, circles, reach: 1.15, eye: 1.0,
    kinds: { suspect: 0, notebook: 0, files: 0.05, board: 0, room: 0.6 },
  })

  // ---- reactions: talking while a reply streams; cheers or dismay after a NEW verdict ----
  let talkingId = ''
  let talkTime = 0
  function rest(bits: FigureBits) {
    bits.group.rotation.set(0, bits.turn, 0)
    bits.group.position.y = 0
  }
  function talkStep(dt: number) {
    const bits = figures.get(talkingId)
    if (!bits) return false
    talkTime += dt
    bits.group.rotation.z = Math.sin(talkTime * 9) * 0.035
    bits.group.rotation.y = bits.turn + Math.sin(talkTime * 2.3) * 0.12
    bits.group.position.y = Math.abs(Math.sin(talkTime * 9)) * 0.035
    return true
  }
  let reactedKey = ''
  function react(reaction: NonNullable<MysteryFocus['reaction']>) {
    let time = 0
    const LENGTH = 1.8
    engine.animate('verdict', (dt) => {
      time = Math.min(LENGTH, time + dt)
      const k = time / LENGTH
      for (const [id, bits] of figures) {
        if (reaction.kind === 'won' && id === reaction.accused) {
          // The culprit, caught: slumps and bows the head (and stays that way).
          bits.group.rotation.x = 0.28 * Math.min(1, k * 2.5)
          bits.group.position.y = -0.06 * Math.min(1, k * 2.5)
        } else if (reaction.kind === 'won') {
          bits.group.position.y = Math.abs(Math.sin(k * Math.PI * 4)) * 0.22 * (1 - k) // relieved little hops
        } else {
          bits.group.rotation.y = bits.turn + Math.sin(k * Math.PI * 6) * 0.3 * (1 - k) // heads shaking
        }
      }
      return time < LENGTH
    })
  }

  // ---- pending pulse: a slow glow on the room whose search is running (local look, no request) ----
  let pulse = 0
  let pendingRoom = ''
  function pulseStep(dt: number) {
    const bits = roomBits.get(pendingRoom)
    if (!bits) return false
    pulse += dt
    bits.lamp.intensity = 9 + Math.sin(pulse * 5) * 5
    return true
  }

  // Evidence marker pop-in when a room becomes searched while the scene is open (not on first build).
  let first = true
  function popMarker(marker: THREE.Group, key: string) {
    let time = 0
    marker.scale.setScalar(0.01)
    engine.animate(`marker-${key}`, (dt) => {
      time = Math.min(0.6, time + dt)
      const k = time / 0.6
      marker.scale.setScalar(Math.max(0.01, 1 + Math.sin(k * Math.PI) * 0.25 * (1 - k)) * Math.min(1, k * 1.6))
      if (time >= 0.6) marker.scale.setScalar(1)
      return time < 0.6
    })
  }

  let escapedKey = ''
  const lamps = [...roomBits.values()].map(bits => bits.lamp)
  function runEscape() {
    let time = 0
    const LENGTH = 3.2
    const start = lamps.map(lamp => lamp.intensity)
    const hall = hallLight.intensity
    const keyStart = key.intensity
    engine.animate('escape', (dt) => {
      time = Math.min(LENGTH, time + dt)
      const k = time / LENGTH
      const flicker = k < 0.6 ? (Math.sin(time * 40) > 0.2 ? 1 : 0.35) : 1
      lamps.forEach((lamp, i) => { lamp.intensity = start[i]! * (1 - k) * flicker })
      hallLight.intensity = hall * (1 - k * 0.85) * flicker
      key.intensity = keyStart * (1 - k * 0.6)
      // Two lightning flashes through the moonlit windows.
      rim.intensity = (time > 0.9 && time < 1.05) || (time > 1.3 && time < 1.4) ? 4 : 0.55 + k * 0.4
      return time < LENGTH
    })
  }

  let lastSelection = ''
  function update(next: any, nextFocus: MysteryFocus = {}) {
    const locked = !next || ['won', 'lost', 'confirming'].includes(next.status)
    const mode = (key: string, selected: boolean) => selected ? 'selected' : nextFocus.hover === key ? 'hover' : 'off'
    for (const room of next?.rooms ?? []) {
      const bits = roomBits.get(room.id)
      if (!bits) continue
      setOutline(bits.ring, mode(`room:${room.id}`, nextFocus.room === room.id))
      if (room.searched && !bits.marker.visible) {
        bits.marker.visible = true
        if (!first) popMarker(bits.marker, room.id)
      } else if (!room.searched) bits.marker.visible = false
      bits.floor.userData.pick.disabled = locked
    }
    for (const [id, bits] of figures) {
      setOutline(bits.ring, mode(`suspect:${id}`, nextFocus.suspect === id))
      bits.group.userData.pick.disabled = locked
    }
    setOutline(deskRing, mode('files:desk', !!nextFocus.desk))
    setOutline(notebookRing, mode('notebook:notebook', nextFocus.prop === 'notebook'))
    setOutline(boardRing, mode('board:board', nextFocus.prop === 'board'))
    desk.userData.pick.disabled = locked
    board.userData.pick.disabled = false // the verdict and a new case live on the board
    first = false

    const talking = nextFocus.talking ?? ''
    if (talking !== talkingId) {
      const before = figures.get(talkingId)
      if (before) rest(before)
      talkingId = talking
      talkTime = 0
      if (talking && !engine.reducedMotion) engine.animate('talk', talkStep)
    }
    const reaction = nextFocus.reaction
    if (reaction && reaction.key !== reactedKey) {
      reactedKey = reaction.key
      react(reaction)
    }

    // Ease the view a little toward what was just selected (local only; none with reduced motion).
    const selection = nextFocus.room ? `room:${nextFocus.room}` : nextFocus.desk ? 'files:desk'
      : nextFocus.suspect ? `suspect:${nextFocus.suspect}` : ''
    if (selection !== lastSelection) {
      const initial = lastSelection === '' && selection.startsWith('suspect:')
      lastSelection = selection
      void initial // the page flies the camera to what was picked (GameScene.flyTo)
      // A short hop acknowledges the chosen suspect (local feedback only; skipped with reduced motion).
      const chosen = figures.get(nextFocus.suspect ?? '')
      if (chosen && selection.startsWith('suspect:') && !engine.reducedMotion) {
        let time = 0
        engine.animate('hop', (dt) => {
          time = Math.min(0.35, time + dt)
          chosen.group.position.y = Math.sin((time / 0.35) * Math.PI) * 0.18
          return time < 0.35
        })
      }
    }

    // Glints on unsearched rooms in reach (hover is what E would use, or the mouse).
    let glinting = false
    for (const room of next?.rooms ?? []) {
      const bits = roomBits.get(room.id)
      if (!bits) continue
      bits.glint.visible = !room.searched && !locked && nextFocus.hover === `room:${room.id}`
      glinting ||= bits.glint.visible
    }
    if (glinting && !engine.reducedMotion) {
      engine.animate('glint', (dt) => {
        let any = false
        for (const bits of roomBits.values()) {
          if (!bits.glint.visible) continue
          any = true
          bits.glint.rotation.y += dt * 1.8
          bits.glint.position.y = 0.55 + Math.sin(bits.glint.rotation.y * 1.5) * 0.06
        }
        return any
      })
    }

    // The flashlight.
    const wantFlash = !!nextFocus.flashlight
    if (wantFlash !== flashOn) {
      flashOn = wantFlash
      flashlight.intensity = flashOn ? FLASH : 0
      if (flashOn && dust && !engine.reducedMotion) engine.loop('dust', dustStep)
    }

    // The escape: lamps gutter out, lightning flashes twice, then the hall stays dark and cold.
    const escape = nextFocus.escape
    if (escape && escape.key !== escapedKey) {
      escapedKey = escape.key
      runEscape()
    }

    const wanted = nextFocus.pending ?? ''
    if (wanted !== pendingRoom) {
      const before = roomBits.get(pendingRoom)
      if (before) before.lamp.intensity = 9
      pendingRoom = wanted
      pulse = 0
      if (roomBits.has(pendingRoom) && !engine.reducedMotion) engine.animate('pending', pulseStep)
    }
  }
  update(state, focus)

  return { update, walker, dispose() { engine.scene.fog = null } }
}

const scene: SceneModule<any, MysteryFocus> = {
  background: 0x140c10,
  camera: { position: [0, 9.6, 11.2], target: [0, 0.4, 0.4], fov: 42, wideAspect: 1.8, minDistance: 8, maxDistance: 20,
    minPolar: 0.35, maxPolar: 1.15, azimuthRange: 0.9 },
  create: build,
}
export default scene
