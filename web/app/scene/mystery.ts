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

/** Local selection from the page. hover is 'kind:id' of the object under the mouse (from the engine). */
export interface MysteryFocus { suspect?: string, room?: string, desk?: boolean, pending?: string, hover?: string }

// Four room plots around a central hall (x, z of the room's centre). The front edge (+z) is open: a cutaway.
const ROOM_SPOTS: [number, number][] = [[-4.4, -2.9], [4.4, -2.9], [-4.4, 2.6], [4.4, 2.6]]
const ROOM_W = 5.4
const ROOM_D = 4.2
const WALL_H = 1.7
const GOLD = 0xf5b942

type Theme = 'study' | 'conservatory' | 'library' | 'cellar' | 'parlour'
const FLOORS: Record<Theme, number> = { study: 0x5a3d2b, conservatory: 0x5f6f5a, library: 0x4a2f2a, cellar: 0x45434a, parlour: 0x4a3f52 }
const WALLS: Record<Theme, number> = { study: 0x6e5a4c, conservatory: 0x8fa39a, library: 0x5b4a44, cellar: 0x5a5660, parlour: 0x5e5468 }

/** Furniture is picked from the public room name only. */
function themeOf(name: string): Theme {
  const n = name.toLowerCase()
  if (n.includes('study') || n.includes('office')) return 'study'
  if (n.includes('conservatory') || n.includes('garden') || n.includes('green')) return 'conservatory'
  if (n.includes('library') || n.includes('book')) return 'library'
  if (n.includes('cellar') || n.includes('wine') || n.includes('basement')) return 'cellar'
  return 'parlour'
}

// Suspect looks vary by position in the public list only (never by anything secret).
const COATS = [0x9c3b3b, 0x2f4f7a, 0x6d4a8c, 0x3f6b46, 0xb08a3e, 0x7a4a5e]
const SKIN = [0xe9c9a8, 0xd6a77f, 0xf0d5bb, 0xb98a63, 0xe2bd98, 0xc8966d]
const HATS = ['bun', 'top', 'none', 'cap', 'bowler', 'none'] as const
const SHAPES = ['dress', 'coat', 'dress', 'coat', 'coat', 'dress'] as const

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

  const root = new THREE.Group()
  engine.scene.add(root)
  engine.scene.fog = new THREE.Fog(0x0e0b16, 20, 38)

  // ---- light: cool moonlight through the open front, warm lamps inside each room ----
  engine.scene.add(new THREE.HemisphereLight(0x7f90d8, 0x1a1420, 0.75))
  const moon = new THREE.DirectionalLight(0xb9c8ff, 1.5)
  moon.position.set(-7, 12, 9)
  moon.castShadow = shadows
  moon.shadow.mapSize.set(1024, 1024)
  Object.assign(moon.shadow.camera, { left: -11, right: 11, top: 9, bottom: -9, near: 1, far: 40 })
  moon.shadow.bias = -0.0005
  engine.scene.add(moon)

  // ---- the house: plinth, hall floor, back wall ----
  root.add(box(16, 0.4, 12, 0x1c1824, 0, -0.2, 0))
  const hallRug = box(3.2, 0.04, 9.6, 0x5c2430, 0, 0.02, 0.2)
  hallRug.castShadow = false
  root.add(hallRug)
  root.add(box(16, WALL_H + 0.5, 0.25, 0x3a3344, 0, (WALL_H + 0.5) / 2, -5.1))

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
  interface RoomBits { floor: THREE.Mesh, ring: THREE.Group, marker: THREE.Group, lamp: THREE.PointLight }
  const roomBits = new Map<string, RoomBits>()
  const rooms: any[] = (state?.rooms ?? []).slice(0, ROOM_SPOTS.length)
  const lampColor = 0xffc27a
  rooms.forEach((room, index) => {
    const [x, z] = ROOM_SPOTS[index]!
    const theme = themeOf(room.name)
    const group = new THREE.Group()
    group.position.set(x, 0, z)
    root.add(group)

    const floor = box(ROOM_W, 0.16, ROOM_D, FLOORS[theme], 0, 0.08, 0)
    group.add(floor)
    // Cutaway walls: the far side and the outer side only, so the camera always sees in.
    const outer = x < 0 ? -1 : 1
    group.add(box(ROOM_W, WALL_H, 0.18, WALLS[theme], 0, WALL_H / 2 + 0.16, -ROOM_D / 2))
    group.add(box(0.18, WALL_H, ROOM_D, WALLS[theme], outer * ROOM_W / 2, WALL_H / 2 + 0.16, 0))
    // A low skirting on the hall side marks the doorway without hiding the room.
    group.add(box(0.14, 0.35, ROOM_D * 0.3, WALLS[theme], -outer * ROOM_W / 2, 0.33, -ROOM_D * 0.35))
    group.add(box(0.14, 0.35, ROOM_D * 0.3, WALLS[theme], -outer * ROOM_W / 2, 0.33, ROOM_D * 0.35))

    furnish(group, theme, outer)

    const lamp = new THREE.PointLight(lampColor, 9, 6.5, 1.6)
    lamp.position.set(outer * 1.6, 1.9, -1.1)
    group.add(lamp)
    const bulb = new THREE.Mesh(t(new THREE.SphereGeometry(0.11, 10, 8)), mat(lampColor, { emissive: lampColor, emissiveIntensity: 1.4 }))
    bulb.position.copy(lamp.position)
    group.add(bulb)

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

    engine.makePickable(floor, { kind: 'room', id: room.id, label: `Room: ${room.name}` })
    roomBits.set(room.id, { floor, ring, marker, lamp })
  })

  function furnish(group: THREE.Group, theme: Theme, outer: number) {
    const wood = 0x6b4a2f
    const dark = 0x3e2a1d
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
      group.add(box(1.7, 0.1, 0.8, wood, outer * 0.6, 0.85, -0.9))               // writing desk
      group.add(box(1.5, 0.7, 0.6, dark, outer * 0.6, 0.5, -0.9))
      group.add(box(0.6, 0.08, 0.6, 0x7a2e2e, outer * 0.6, 0.55, -0.1))          // chair seat
      group.add(box(0.6, 0.7, 0.1, 0x7a2e2e, outer * 0.6, 0.9, 0.18))
      group.add(box(0.5, 1.4, 1.6, dark, outer * 2.35, 0.86, 0.2))               // cabinet
      const globe = new THREE.Mesh(t(new THREE.SphereGeometry(0.26, 14, 10)), mat(0x3f6e8a))
      globe.position.set(-outer * 1.6, 1.05, -1.3)
      group.add(globe, box(0.08, 0.8, 0.08, dark, -outer * 1.6, 0.55, -1.3))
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
        group.add(box(1.5, 1.6, 0.4, dark, sx, 0.96, -1.8))                       // tall shelves on the back wall
        for (let row = 0; row < 3; row += 1) {
          group.add(box(1.3, 0.32, 0.28, spines[(s + row) % spines.length]!, sx, 0.45 + row * 0.48, -1.68))
        }
      }
      group.add(box(1.4, 0.08, 0.8, wood, -outer * 0.4, 0.75, 0.6), box(1.2, 0.6, 0.6, dark, -outer * 0.4, 0.45, 0.6))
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
      group.add(box(0.5, 1.6, 2.2, dark, outer * 2.3, 0.96, 0.1))                 // wine rack
      for (let r = 0; r < 4; r += 1) group.add(box(0.42, 0.06, 2.1, 0x2a1d14, outer * 2.25, 0.4 + r * 0.38, 0.1))
      group.add(box(0.9, 0.8, 0.9, 0x5d5a52, 1.0, 0.56, 1.0))                     // stone block
    } else {
      group.add(box(1.4, 0.5, 0.7, 0x6d4a8c, 0, 0.42, -1.2), box(1.4, 0.6, 0.15, 0x6d4a8c, 0, 0.75, -1.55))
      group.add(box(0.9, 0.06, 0.9, wood, 0, 0.6, 0.4), box(0.1, 0.45, 0.1, dark, 0, 0.36, 0.4))
    }
  }

  // ---- the hall: a tall clock at the back (midnight is in the public intro) and two wall sconces ----
  const clock = new THREE.Group()
  clock.add(box(0.6, 2.0, 0.4, 0x3e2a1d, 0, 1.0, 0), box(0.44, 0.44, 0.05, 0xe8dcc0, 0, 1.6, 0.22),
    box(0.04, 0.18, 0.02, 0x1a1414, 0, 1.68, 0.26), box(0.2, 0.4, 0.04, 0x8a7a50, 0, 0.8, 0.21))
  clock.position.set(0, 0, -4.7)
  root.add(clock)
  for (const sx of [-1.4, 1.4]) {
    const sconce = new THREE.Mesh(t(new THREE.SphereGeometry(0.09, 8, 6)), mat(lampColor, { emissive: lampColor, emissiveIntensity: 1.2 }))
    sconce.position.set(sx, 1.7, -4.9)
    root.add(sconce)
  }
  const hallLight = new THREE.PointLight(lampColor, 5, 7, 1.6)
  hallLight.position.set(0, 2.6, -2.5)
  root.add(hallLight)

  // ---- suspects: stylized figures gathered in the hall, an equal arc, facing the viewer ----
  interface FigureBits { group: THREE.Group, ring: THREE.Group }
  const figures = new Map<string, FigureBits>()
  const suspects: any[] = state?.suspects ?? []
  suspects.forEach((suspect, index) => {
    const figure = new THREE.Group()
    const coat = COATS[index % COATS.length]!
    const skin = SKIN[index % SKIN.length]!
    const shape = SHAPES[index % SHAPES.length]
    const body = shape === 'dress' ? cyl(0.2, 0.5, 1.15, coat, 12) : cyl(0.3, 0.36, 1.15, coat, 8)
    body.position.y = 0.62
    const shoulders = box(shape === 'dress' ? 0.5 : 0.7, 0.16, 0.34, coat, 0, 1.18, 0)
    const head = new THREE.Mesh(t(new THREE.SphereGeometry(0.24, 16, 12)), mat(skin))
    head.position.y = 1.48
    head.castShadow = shadows
    figure.add(body, shoulders, head)
    const hat = HATS[index % HATS.length]
    const hatColor = 0x1d1a22
    if (hat === 'top') {
      const brim = cyl(0.32, 0.32, 0.04, hatColor, 16); brim.position.y = 1.66
      const crown = cyl(0.2, 0.2, 0.36, hatColor, 16); crown.position.y = 1.86
      figure.add(brim, crown)
    } else if (hat === 'bowler') {
      const brim = cyl(0.3, 0.3, 0.04, hatColor, 16); brim.position.y = 1.65
      const dome = new THREE.Mesh(t(new THREE.SphereGeometry(0.21, 14, 8, 0, Math.PI * 2, 0, Math.PI / 2)), mat(hatColor))
      dome.position.y = 1.66
      figure.add(brim, dome)
    } else if (hat === 'cap') {
      const cap = cyl(0.25, 0.26, 0.12, 0x4a4036, 14); cap.position.y = 1.68
      figure.add(cap, box(0.24, 0.03, 0.18, 0x4a4036, 0, 1.64, 0.26))
    } else if (hat === 'bun') {
      const bun = new THREE.Mesh(t(new THREE.SphereGeometry(0.14, 12, 8)), mat(0x5a3a26))
      bun.position.set(0, 1.62, -0.14)
      figure.add(bun)
    }
    const ring = outline(0.95, 0.95)
    ring.position.y = 0.05
    figure.add(ring)
    // A plain base disc gives every figure the same footprint and a bigger, easier click target.
    const base = cyl(0.48, 0.5, 0.06, 0x2a2433, 20)
    base.position.y = 0.03
    figure.add(base)

    // Staggered down the hall (alternating sides) so no figure hides another from the default camera.
    const count = suspects.length
    const step = count > 1 ? 6.2 / (count - 1) : 0
    figure.position.set(index % 2 ? 0.75 : -0.75, 0, -3.6 + index * step)
    figure.rotation.y = index % 2 ? -0.35 : 0.35
    root.add(figure)
    engine.makePickable(figure, { kind: 'suspect', id: suspect.id, label: `Suspect: ${suspect.name}` })
    figures.set(suspect.id, { group: figure, ring })
  })

  // ---- the case-file desk at the front of the hall ----
  const desk = new THREE.Group()
  desk.add(box(2.0, 0.12, 0.95, 0x6b4a2f, 0, 0.82, 0), box(1.8, 0.76, 0.75, 0x4a3322, 0, 0.38, 0))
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
  engine.makePickable(desk, { kind: 'files', id: 'desk', label: 'Case files desk' })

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
    desk.userData.pick.disabled = locked
    first = false

    // Ease the view a little toward what was just selected (local only; none with reduced motion).
    const selection = nextFocus.room ? `room:${nextFocus.room}` : nextFocus.desk ? 'files:desk'
      : nextFocus.suspect ? `suspect:${nextFocus.suspect}` : ''
    if (selection !== lastSelection) {
      const initial = lastSelection === '' && selection.startsWith('suspect:')
      lastSelection = selection
      if (!initial) {
        const target = nextFocus.room ? roomBits.get(nextFocus.room)?.floor : nextFocus.desk ? desk
          : figures.get(nextFocus.suspect ?? '')?.group
        engine.lookToward(target ? target.getWorldPosition(new THREE.Vector3()) : null)
      }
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

  return { update, dispose() { engine.scene.fog = null } }
}

const scene: SceneModule<any, MysteryFocus> = {
  background: 0x0e0b16,
  camera: { position: [0, 9.6, 11.2], target: [0, 0.4, 0.4], fov: 42, minDistance: 8, maxDistance: 20,
    minPolar: 0.35, maxPolar: 1.15, azimuthRange: 0.9 },
  create: build,
}
export default scene
