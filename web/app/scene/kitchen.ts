// Fridge Wars scene: a bright, original toy kitchen seen from a three-quarter overhead camera. Left to right:
// fridge/pantry -> ingredient tray -> preparation counter (inspector) -> stove (chef) -> plating -> judging (critic).
//
// Built from public data only: the player's ingredient list (local form state) and the job the service returns
// (status, stage, attempt). Picks become intentions for the page: toggle a pantry item, remove a tray item, or
// focus a station's HTML controls. Nothing here sends a request. Steam, stirring, nodding and the bell are looks
// only and follow the job's real stage: they never decide safety, score, retries or completion, and there is no
// percentage progress.
import * as THREE from 'three'
import type { SceneEngine } from './engine'
import type { SceneModule } from './types'
import { PANTRY } from '../utils/pantry'
import { Walker, solidsOf } from './walker'
import { environment, surfaces, worldUV } from './textures'
import { addSurface } from './surface'

export interface KitchenFocus { items: string[], editable: boolean, hover?: string,
  /** The player opened the fridge (local look: the door swings open and the food can be picked). */
  fridgeOpen?: boolean
  /** Something is in the basket and no order is running: the preparation counter invites a click. */
  ready?: boolean
  /** Text for the in-world surfaces (chalkboard, recipe card, star board), drawn by GameScene (Decision 129). */
  surfaces?: Record<string, unknown> }

// Symmetric around x = 0: the counter runs from the tray to plating, tall fridge left, critic's corner right.
const STATION_X = { fridge: -6.0, tray: -3.6, prep: -1.2, stove: 1.2, plating: 3.6, judging: 6.0 }
type Station = keyof typeof STATION_X
const STATION_LABEL: Record<Station, string> = { fridge: 'Fridge and pantry', tray: 'Basket',
  prep: 'Preparation counter: send the order', stove: 'Chef (stove)', plating: 'Plating', judging: 'Critic (judging table)' }
const WARM = 0xffa94d
const COUNTER_Z = -1.2
const WALL_Z = -3.4
const TOP = 1.05 // counter surface height

interface ChefLook { coat: number, apron: number, skin: number, hat: 'toque' | 'cap' | 'beret', accent: number, prop?: 'spoon' | 'pad' }

function build(engine: SceneEngine, state: any, focus: KitchenFocus) {
  const t = <T extends { dispose: () => void }>(x: T) => engine.tracker.track(x)
  const shadows = engine.renderer.shadowMap.enabled
  const mats = new Map<string, THREE.MeshStandardMaterial>()
  const mat = (color: number, extra: THREE.MeshStandardMaterialParameters = {}) => {
    const key = `${color}:${JSON.stringify(extra)}`
    if (!mats.has(key) || extra.transparent) {
      const material = t(new THREE.MeshStandardMaterial({ color, roughness: 0.6, ...extra }))
      if (extra.transparent) return material // transparent ones fade on their own
      mats.set(key, material)
    }
    return mats.get(key)!
  }
  const mesh = (geometry: THREE.BufferGeometry, material: THREE.Material, x = 0, y = 0, z = 0) => {
    const m = new THREE.Mesh(t(geometry), material)
    m.position.set(x, y, z)
    m.castShadow = shadows
    m.receiveShadow = shadows
    return m
  }
  const box = (w: number, h: number, d: number, color: number | THREE.Material, x = 0, y = 0, z = 0) =>
    mesh(new THREE.BoxGeometry(w, h, d), typeof color === 'number' ? mat(color) : color, x, y, z)
  const ball = (r: number, color: number, x = 0, y = 0, z = 0, segments = 14) =>
    mesh(new THREE.SphereGeometry(r, segments, Math.max(6, Math.round(segments * 0.7))), mat(color), x, y, z)
  // Realism pass: tiled floor, glazed backsplash, marble worktop, brushed steel appliances under soft image-based
  // light (procedural textures, scene/textures.ts).
  const { surface } = surfaces(engine, engine.qualityLevel)
  const tbox = (w: number, h: number, d: number, material: THREE.Material, x = 0, y = 0, z = 0, perUnit = 0.7) => {
    const m = box(w, h, d, material, x, y, z)
    worldUV(m.geometry, perUnit)
    return m
  }
  const steel = surface('steel', 0xe2e6ea, 0.32, 0.75)
  void environment(engine, 0.55)
  const solids: THREE.Box3[] = [] // what the chef bumps into (collected before merging)

  const root = new THREE.Group()
  engine.scene.add(root)

  // ---- bright, even light: sky fill, a soft sun with shadows, and one warm glow that follows the active station --
  engine.scene.add(new THREE.HemisphereLight(0xffffff, 0xffe2c4, 0.85))
  const sun = new THREE.DirectionalLight(0xfff4e0, 1.7)
  sun.position.set(3, 13, 8)
  sun.castShadow = shadows
  sun.shadow.mapSize.set(1024, 1024)
  Object.assign(sun.shadow.camera, { left: -10, right: 10, top: 8, bottom: -8, near: 1, far: 40 })
  sun.shadow.bias = -0.0005
  engine.scene.add(sun)
  const glow = new THREE.PointLight(WARM, 0, 4, 1.6)
  root.add(glow)

  // ---- room: checker floor, two-tone wall, a long teal counter, cabinets, shelves, hood ----
  const room = new THREE.Group()
  root.add(room)
  room.add(tbox(18, 0.3, 6.6, surface('tiles', 0xf7e6d6, 0.35), 0, -0.15, -0.1, 0.5)) // glazed floor tiles, 0.5 m
  room.add(box(18, 4.4, 0.3, 0xfff3dc, 0, 2.2, WALL_Z - 0.15))
  room.add(tbox(18, 1.1, 0.05, surface('subway', 0xbfe8de, 0.25), 0, 1.6, WALL_Z + 0.03, 0.9)) // tiled backsplash band
  room.add(box(18, 0.08, 0.08, 0xffffff, 0, 2.17, WALL_Z + 0.06))
  // Counter: cabinets with doors and knobs, a white top with a rounded front edge.
  const counterW = 9.8
  room.add(box(counterW, 0.95, 1.5, 0x5fc2ae, 0, 0.475, COUNTER_Z))
  room.add(tbox(counterW + 0.1, 0.1, 1.62, surface('marble', 0xffffff, 0.3), 0, TOP - 0.05, COUNTER_Z, 0.5))
  const edge = mesh(new THREE.CylinderGeometry(0.05, 0.05, counterW + 0.1, 10), mat(0xfdf9f1), 0, TOP - 0.05, COUNTER_Z + 0.81)
  edge.rotation.z = Math.PI / 2
  room.add(edge)
  room.add(box(counterW, 0.1, 1.4, 0x3f9c8b, 0, 0.05, COUNTER_Z + 0.06)) // kick plate
  for (let i = 0; i < 8; i += 1) {
    const x = -counterW / 2 + 0.62 + i * 1.22
    if (Math.abs(x - STATION_X.stove) < 0.7) continue // the oven front goes here
    room.add(box(1.08, 0.7, 0.04, 0x7fd3c1, x, 0.52, COUNTER_Z + 0.76), ball(0.05, 0xffd166, x + 0.38, 0.7, COUNTER_Z + 0.8, 8))
  }
  // Wall cabinets over the tray and plating, open pantry shelves over the prep counter, a hood over the stove.
  for (const x of [STATION_X.tray, STATION_X.plating]) {
    room.add(box(2.1, 0.95, 0.55, 0xffb59a, x, 3.25, WALL_Z + 0.3))
    room.add(box(0.98, 0.8, 0.04, 0xffc9b3, x - 0.52, 3.25, WALL_Z + 0.59), box(0.98, 0.8, 0.04, 0xffc9b3, x + 0.52, 3.25, WALL_Z + 0.59))
    room.add(ball(0.045, 0xffd166, x - 0.12, 3.05, WALL_Z + 0.62, 8), ball(0.045, 0xffd166, x + 0.12, 3.05, WALL_Z + 0.62, 8))
  }
  // The chalkboard over the preparation counter: the round's theme, the countdown, the basket and what happens next.
  room.add(box(2.42, 1.5, 0.08, 0x8a5a3a, STATION_X.prep, 3.05, WALL_Z + 0.06), box(2.3, 0.07, 0.16, 0x8a5a3a, STATION_X.prep, 2.28, WALL_Z + 0.12))
  const chalkboard = addSurface(engine, 'chalkboard', { width: 2.24, height: 1.36, tone: 'chalk', scale: 1 / 13 })
  chalkboard.mesh.position.set(STATION_X.prep, 3.05, WALL_Z + 0.11)
  root.add(chalkboard.mesh)
  engine.makePickable(chalkboard.mesh, { kind: 'chalkboard', id: 'chalkboard', label: "Chalkboard: tonight's theme and the timer" })
  // The judge's star board above the critic's dresser: the score is revealed there, star by star.
  room.add(box(2.06, 1.26, 0.08, 0x3a2a4a, STATION_X.judging, 3.4, WALL_Z + 0.06))
  const starBoard = addSurface(engine, 'stars', { width: 1.94, height: 1.14, tone: 'board', scale: 1 / 13 })
  starBoard.mesh.position.set(STATION_X.judging, 3.4, WALL_Z + 0.11)
  root.add(starBoard.mesh)
  engine.makePickable(starBoard.mesh, { kind: 'stars', id: 'stars', label: "Star board: the judge's score" })
  const hood = mesh(new THREE.CylinderGeometry(0.45, 1.0, 0.7, 4, 1), steel, STATION_X.stove, 3.05, WALL_Z + 0.55)
  hood.rotation.y = Math.PI / 4
  hood.scale.z = 0.6
  room.add(hood, tbox(0.5, 1.0, 0.35, steel, STATION_X.stove, 3.9, WALL_Z + 0.2))
  // A ticket rail over plating and a round clock in the middle of the wall.
  room.add(box(1.6, 0.05, 0.05, 0xd4a64a, STATION_X.plating, 2.45, WALL_Z + 0.06))
  for (let k = 0; k < 3; k += 1) room.add(box(0.28, 0.36, 0.02, 0xffffff, STATION_X.plating - 0.5 + k * 0.5, 2.27, WALL_Z + 0.08))
  const wallClock = mesh(new THREE.CylinderGeometry(0.3, 0.3, 0.06, 24), mat(0xffffff), 0.1, 4.05, WALL_Z + 0.05)
  wallClock.rotation.x = Math.PI / 2
  const rim = mesh(new THREE.TorusGeometry(0.31, 0.04, 8, 24), mat(0xff8a5c), 0.1, 4.05, WALL_Z + 0.08)
  room.add(wallClock, rim, box(0.03, 0.2, 0.02, 0x333333, 0.1, 4.12, WALL_Z + 0.1), box(0.14, 0.03, 0.02, 0x333333, 0.16, 4.05, WALL_Z + 0.1))
  // The critic's corner: a tall dresser with plates, balancing the fridge at the other end.
  room.add(box(1.9, 2.6, 0.6, 0xffb59a, STATION_X.judging, 1.3, WALL_Z + 0.32), box(1.75, 1.2, 0.04, 0xfff3dc, STATION_X.judging, 1.95, WALL_Z + 0.63))
  for (let k = 0; k < 3; k += 1) {
    const plate = mesh(new THREE.CylinderGeometry(0.22, 0.22, 0.03, 18), mat(0x6ec6ff), STATION_X.judging - 0.5 + k * 0.5, 1.95, WALL_Z + 0.67)
    plate.rotation.x = Math.PI / 2
    room.add(plate)
  }
  solidsOf(room, solids)
  engine.mergeStatic(room)

  // ---- stations ----
  const stationRing = new Map<Station, THREE.Mesh>()
  const ringMat = mat(WARM, { emissive: WARM, emissiveIntensity: 0.9 })
  function station(name: Station, pickable: THREE.Object3D | null) {
    const ring = mesh(new THREE.TorusGeometry(0.95, 0.05, 6, 32), ringMat, STATION_X[name], 0.04, 0.35)
    ring.rotation.x = Math.PI / 2
    ring.castShadow = false
    ring.visible = false
    root.add(ring)
    stationRing.set(name, ring)
    if (pickable) engine.makePickable(pickable, { kind: 'station', id: name, label: STATION_LABEL[name] })
  }

  // Rounded toy chefs. Heads and the working arm are their own merged pieces, so they can nod and stir.
  function chef(look: ChefLook) {
    const figure = new THREE.Group()
    figure.add(mesh(new THREE.CylinderGeometry(0.1, 0.11, 0.7, 10), mat(0x40466a), -0.14, 0.35, 0),
      mesh(new THREE.CylinderGeometry(0.1, 0.11, 0.7, 10), mat(0x40466a), 0.14, 0.35, 0),
      mesh(new THREE.CapsuleGeometry(0.36, 0.5, 4, 14), mat(look.coat), 0, 1.15, 0),
      box(0.5, 0.62, 0.05, look.apron, 0, 1.02, 0.33),
      ball(0.045, look.accent, 0, 1.45, 0.35, 8), ball(0.045, look.accent, 0, 1.6, 0.33, 8))
    const still = mesh(new THREE.CapsuleGeometry(0.1, 0.42, 4, 8), mat(look.coat), -0.43, 1.28, 0.05)
    still.rotation.z = 0.35
    figure.add(still, ball(0.1, look.skin, -0.52, 1.0, 0.08, 10))
    const arm = new THREE.Group()
    arm.position.set(0.4, 1.58, 0.05)
    const sleeve = mesh(new THREE.CapsuleGeometry(0.1, 0.42, 4, 8), mat(look.coat), 0, -0.28, 0)
    arm.add(sleeve, ball(0.1, look.skin, 0, -0.56, 0, 10))
    if (look.prop === 'spoon') arm.add(mesh(new THREE.CylinderGeometry(0.025, 0.025, 0.6, 6), mat(0xc98b5a), 0, -0.75, 0.05))
    if (look.prop === 'pad') arm.add(box(0.26, 0.04, 0.34, 0xffffff, 0, -0.6, 0.08))
    arm.rotation.x = -0.5
    const head = new THREE.Group()
    head.position.set(0, 1.82, 0)
    head.add(ball(0.32, look.skin, 0, 0.3, 0, 18), ball(0.045, 0x2b2b3a, -0.11, 0.35, 0.28, 8), ball(0.045, 0x2b2b3a, 0.11, 0.35, 0.28, 8),
      ball(0.055, 0xff9a8a, -0.19, 0.23, 0.25, 8), ball(0.055, 0xff9a8a, 0.19, 0.23, 0.25, 8), ball(0.05, 0xf0a07a, 0, 0.28, 0.32, 8))
    if (look.hat === 'toque') {
      head.add(mesh(new THREE.CylinderGeometry(0.24, 0.26, 0.3, 14), mat(0xffffff), 0, 0.66, 0),
        ball(0.21, 0xffffff, 0, 0.88, 0), ball(0.17, 0xffffff, -0.15, 0.83, 0), ball(0.17, 0xffffff, 0.15, 0.83, 0))
    } else if (look.hat === 'cap') {
      head.add(mesh(new THREE.SphereGeometry(0.33, 16, 8, 0, Math.PI * 2, 0, Math.PI / 2), mat(look.accent), 0, 0.42, 0),
        box(0.36, 0.03, 0.26, look.accent, 0, 0.44, 0.3))
    } else {
      const beret = ball(0.32, look.accent, 0.04, 0.58, 0)
      beret.scale.y = 0.38
      beret.rotation.z = -0.25
      head.add(beret, ball(0.04, look.accent, 0.06, 0.7, 0, 8))
    }
    figure.add(arm, head)
    engine.mergeStatic(head)
    engine.mergeStatic(arm)
    engine.mergeStatic(figure, [head, arm])
    return { figure, head, arm }
  }

  // Fridge with open door; the pantry items sit on its shelves.
  const fridge = new THREE.Group()
  const shell = steel
  fridge.add(tbox(1.9, 2.9, 0.1, shell, 0, 1.45, -0.65), tbox(0.1, 2.9, 1.4, shell, -0.9, 1.45, 0),
    tbox(0.1, 2.9, 1.4, shell, 0.9, 1.45, 0), tbox(1.9, 0.12, 1.4, shell, 0, 2.9, 0), tbox(1.9, 0.2, 1.4, shell, 0, 0.1, 0),
    box(1.7, 2.6, 0.04, 0xe9f7fb, 0, 1.45, -0.58))
  const shelfY = [0.55, 1.35, 2.15]
  for (const y of shelfY) fridge.add(box(1.6, 0.05, 1.1, 0xd4eef5, 0, y, 0.15))
  // The door hangs on a hinge at the front-left edge: closed it covers the shelves, open it swings out.
  const hinge = new THREE.Group()
  hinge.position.set(-0.95, 1.45, 0.74)
  hinge.add(tbox(1.9, 2.8, 0.1, shell, 0.95, 0, 0), box(0.07, 0.9, 0.08, mat(0x30343a, { metalness: 0.6, roughness: 0.3 }), 1.72, 0.2, 0.08),
    box(0.42, 0.3, 0.02, 0xffd166, 0.7, 0.75, 0.06), box(0.3, 0.36, 0.02, 0xff8a5c, 1.2, 0.55, 0.06),
    mesh(new THREE.CircleGeometry(0.06, 12), mat(0xff6f61), 0.75, 0.95, 0.075))
  fridge.add(hinge)
  fridge.position.set(STATION_X.fridge, 0, -2.1)
  root.add(fridge)
  solidsOf(fridge, solids)
  engine.mergeStatic(fridge, [hinge])
  engine.mergeStatic(hinge)
  engine.makePickable(fridge, { kind: 'fridge', id: 'fridge', label: 'Fridge: open it and pick food' })
  const DOOR_OPEN = -1.95
  let doorOpen = false
  const fridgeLight = new THREE.PointLight(0xeaf8ff, 0.9, 2.4, 1.8)
  fridgeLight.position.set(0, 2.5, 0.8)
  fridge.add(fridgeLight)
  station('fridge', null)

  // ---- ingredient props ----
  function prop(name: string): THREE.Group {
    const g = new THREE.Group()
    const add = (m: THREE.Mesh) => { g.add(m); return m }
    switch (name) {
      case 'tomato': add(mesh(new THREE.SphereGeometry(0.17, 18, 14), mat(0xd8321e, { roughness: 0.28 }), 0, 0.17)); add(box(0.08, 0.04, 0.08, 0x3f8a3a, 0, 0.34)); break
      case 'egg': { const e = add(mesh(new THREE.SphereGeometry(0.12, 14, 10), mat(0xfbf1de), 0, 0.15)); e.scale.y = 1.3; break }
      case 'cheese': { const c = add(mesh(new THREE.CylinderGeometry(0.22, 0.22, 0.16, 3, 1, false, 0, Math.PI * 0.6), mat(0xffcf3f), 0, 0.08)); c.rotation.y = 0.4; break }
      case 'chicken': add(mesh(new THREE.SphereGeometry(0.15, 12, 8), mat(0xf0b48a), 0, 0.15)); { const b = add(mesh(new THREE.CylinderGeometry(0.035, 0.045, 0.22, 8), mat(0xf8ecdc), 0.16, 0.13)); b.rotation.z = 1.2 } break
      case 'garlic': add(mesh(new THREE.SphereGeometry(0.12, 10, 8), mat(0xf6efe0), 0, 0.12)); add(mesh(new THREE.ConeGeometry(0.04, 0.1, 6), mat(0xe2d6bd), 0, 0.27)); break
      case 'lemon': { const l = add(mesh(new THREE.SphereGeometry(0.14, 16, 12), mat(0xf2d22a, { roughness: 0.45 }), 0, 0.14)); l.scale.x = 1.35; break }
      case 'onion': add(mesh(new THREE.SphereGeometry(0.15, 16, 12), mat(0x9a4a72, { roughness: 0.4 }), 0, 0.15)); add(mesh(new THREE.ConeGeometry(0.05, 0.12, 6), mat(0xc0946a), 0, 0.33)); break
      case 'carrot': { const c = add(mesh(new THREE.ConeGeometry(0.08, 0.42, 8), mat(0xff8f2c), 0, 0.09)); c.rotation.z = Math.PI / 2; add(box(0.06, 0.08, 0.06, 0x4f9a3a, 0.24, 0.09)); break }
      case 'potato': { const p = add(mesh(new THREE.SphereGeometry(0.15, 10, 8), mat(0xc4935a), 0, 0.12)); p.scale.set(1.3, 0.8, 1); break }
      case 'mushroom': add(mesh(new THREE.CylinderGeometry(0.05, 0.06, 0.14, 8), mat(0xf5ead6), 0, 0.07)); add(mesh(new THREE.SphereGeometry(0.14, 12, 8, 0, Math.PI * 2, 0, Math.PI / 2), mat(0xa8714a), 0, 0.14)); break
      case 'rice': add(mesh(new THREE.CylinderGeometry(0.15, 0.17, 0.32, 10), mat(0xf4ecd6), 0, 0.16)); add(box(0.2, 0.04, 0.2, 0xd4ad5f, 0, 0.33)); break
      case 'pasta': add(box(0.26, 0.34, 0.1, 0x3a7fd0, 0, 0.17)); add(box(0.2, 0.12, 0.02, 0xffdd8a, 0, 0.2, 0.06)); break
      default: {
        // A labelled jar for any typed ingredient: the label is drawn from the player's own text.
        add(mesh(new THREE.CylinderGeometry(0.14, 0.14, 0.3, 14), mat(0xbfe0e8, { transparent: true, opacity: 0.75 }), 0, 0.15))
        add(mesh(new THREE.CylinderGeometry(0.15, 0.15, 0.06, 14), mat(0xff8a5c), 0, 0.33))
        const canvas = document.createElement('canvas')
        canvas.width = 256
        canvas.height = 96
        const ctx = canvas.getContext('2d')!
        ctx.fillStyle = '#fff7e6'
        ctx.fillRect(0, 0, 256, 96)
        ctx.fillStyle = '#3a2a22'
        ctx.font = 'bold 40px sans-serif'
        ctx.textAlign = 'center'
        ctx.textBaseline = 'middle'
        ctx.fillText(name.length > 11 ? name.slice(0, 10) + '…' : name, 128, 50, 240)
        const texture = t(new THREE.CanvasTexture(canvas))
        texture.colorSpace = THREE.SRGBColorSpace
        const label = mesh(new THREE.PlaneGeometry(0.34, 0.13), mat(0xffffff, { map: texture, roughness: 1 }), 0, 0.15, 0.145)
        label.castShadow = false
        add(label)
      }
    }
    return g
  }

  // Pantry items on the fridge shelves: click to add to (or take back from) the ingredient list.
  const pantryProps = new Map<string, THREE.Group>()
  const pantryRing = mat(0x37c98b, { emissive: 0x37c98b, emissiveIntensity: 0.8 })
  PANTRY.forEach((name, index) => {
    const g = prop(name)
    const row = Math.floor(index / 4)
    const col = index % 4
    g.position.set(-0.55 + col * 0.37, shelfY[2 - row]! + 0.03, 0.35)
    const chosen = mesh(new THREE.TorusGeometry(0.17, 0.025, 6, 20), pantryRing, 0, 0.02, 0)
    chosen.rotation.x = Math.PI / 2
    chosen.castShadow = false
    chosen.visible = false
    g.add(chosen)
    g.userData.chosen = chosen
    fridge.add(g)
    engine.makePickable(g, { kind: 'pantry', id: name, label: `Pantry: ${name}` })
    pantryProps.set(name, g)
  })

  // Ingredient tray on the counter: shows exactly the list in the form (known props, else labelled jars).
  const tray = new THREE.Group()
  // A wicker basket: woven sides (alternating bands), a base and a tall handle.
  const wicker = [0xc98b4a, 0xa86c34]
  tray.add(box(2.1, 0.05, 1.1, 0x9a6230, 0, TOP + 0.03, 0))
  for (let band = 0; band < 3; band += 1) {
    const y = TOP + 0.09 + band * 0.09
    const colour = wicker[band % 2]!
    tray.add(box(2.2, 0.09, 0.06, colour, 0, y, 0.57), box(2.2, 0.09, 0.06, colour, 0, y, -0.57),
      box(0.06, 0.09, 1.1, colour, -1.08, y, 0), box(0.06, 0.09, 1.1, colour, 1.08, y, 0))
  }
  const handle = mesh(new THREE.TorusGeometry(0.75, 0.04, 6, 24, Math.PI), mat(0xa86c34), 0, TOP + 0.3, 0)
  tray.add(handle)
  tray.position.set(STATION_X.tray, 0, COUNTER_Z)
  root.add(tray)
  engine.mergeStatic(tray)
  station('tray', tray)
  let trayItems: THREE.Group[] = []
  let trayKey = ''
  let trayNames: string[] = []
  function fillTray(items: string[], editable: boolean) {
    const key = items.join('|') + (editable ? '+' : '-')
    if (key === trayKey) return
    trayKey = key
    const before = trayNames
    trayNames = items.slice(0, 12)
    for (const g of trayItems) {
      engine.removePickable(g)
      tray.remove(g)
      g.traverse((o: any) => o.geometry?.dispose()) // shared materials stay; the tracker frees the rest at the end
    }
    trayItems = items.slice(0, 12).map((name, index) => {
      const g = prop(name)
      const slot = new THREE.Vector3(-0.8 + (index % 4) * 0.53, TOP + 0.07, -0.35 + Math.floor(index / 4) * 0.35)
      g.position.copy(slot)
      g.scale.setScalar(0.85)
      tray.add(g)
      engine.makePickable(g, { kind: 'tray', id: name, label: `In the basket: ${name} (click to take it out)`, disabled: !editable })
      // Newly picked food flies from its shelf into the basket (a look only; the list already changed).
      const source = pantryProps.get(name)
      if (!before.includes(name) && source && doorOpen && !engine.reducedMotion) {
        const from = tray.worldToLocal(source.getWorldPosition(new THREE.Vector3()))
        let time = 0
        g.position.copy(from)
        engine.animate(`fly-${name}`, (dt) => {
          time = Math.min(0.5, time + dt)
          const k = time / 0.5
          g.position.lerpVectors(from, slot, k)
          g.position.y += Math.sin(k * Math.PI) * 0.9
          return time < 0.5
        })
      }
      return g
    })
  }

  // Preparation counter: chopping board, knife, a few cut veggies and the inspector with a magnifier.
  const prep = new THREE.Group()
  prep.add(box(1.4, 0.06, 0.9, 0xe8bb80, 0, TOP + 0.03, 0.1))
  const knife = new THREE.Group()
  knife.add(box(0.5, 0.02, 0.09, 0xd3d8dc, 0.18, 0, 0), box(0.2, 0.05, 0.07, 0x5a3a2a, -0.17, 0, 0))
  knife.position.set(0.35, TOP + 0.08, 0.38)
  knife.rotation.y = 0.5
  prep.add(knife)
  for (let k = 0; k < 3; k += 1) prep.add(mesh(new THREE.CylinderGeometry(0.08, 0.08, 0.03, 12), mat(0xff8f2c), -0.45 + k * 0.12, TOP + 0.08, 0.0))
  const magnifier = new THREE.Group()
  magnifier.add(mesh(new THREE.TorusGeometry(0.18, 0.035, 8, 24), mat(0xc98b5a), 0, 0, 0),
    mesh(new THREE.CircleGeometry(0.17, 20), mat(0xbfe8ff, { transparent: true, opacity: 0.45 }), 0, 0, 0),
    mesh(new THREE.CylinderGeometry(0.03, 0.03, 0.32, 6), mat(0xc98b5a), 0, -0.33, 0))
  magnifier.position.set(-0.3, TOP + 0.6, 0.15)
  magnifier.rotation.x = -0.6
  prep.add(magnifier)
  prep.position.set(STATION_X.prep, 0, COUNTER_Z)
  root.add(prep)
  engine.mergeStatic(prep, [magnifier, knife])
  engine.mergeStatic(knife)
  const inspector = chef({ coat: 0x7cc6f2, apron: 0xffffff, skin: 0xf2c6a0, hat: 'cap', accent: 0x2f7fc4, prop: 'pad' })
  inspector.figure.position.set(0.2, 0, -1.05)
  prep.add(inspector.figure)
  station('prep', prep)

  // The recipe card on its little stand (Decision 129): a text surface with the basket, allergies and servings
  // while choosing, and the finished recipe after serving. Inputs are aligned under it while inspected.
  const recipe = new THREE.Group()
  recipe.add(box(0.8, 1.0, 0.03, 0xff6f61, 0, 0.52, -0.02), box(0.6, 0.06, 0.24, 0xc98b5a, 0, 0.03, -0.05))
  const recipeCard = addSurface(engine, 'recipe', { width: 0.74, height: 0.94, tone: 'card', scale: 1 / 16 })
  recipeCard.mesh.position.set(0, 0.52, 0.0)
  recipe.add(recipeCard.mesh)
  recipe.position.set(-2.25, TOP, COUNTER_Z + 0.3)
  recipe.rotation.x = -0.3
  root.add(recipe)
  engine.mergeStatic(recipe, [recipeCard.mesh])
  engine.makePickable(recipe, { kind: 'recipe', id: 'recipe', label: 'Recipe card: your basket, allergies and servings' })

  // Stove: cooktop, oven door in the counter front, pot, flame and steam.
  const stove = new THREE.Group()
  stove.add(box(1.8, 0.06, 1.2, mat(0x1c1e22, { roughness: 0.15, metalness: 0.2 }), 0, TOP + 0.03, 0), tbox(1.1, 0.62, 0.05, steel, 0, 0.55, 0.77),
    box(0.8, 0.3, 0.02, mat(0x1a1c20, { roughness: 0.1, metalness: 0.3 }), 0, 0.6, 0.8), box(0.8, 0.05, 0.06, steel, 0, 0.8, 0.82))
  for (const [bx, bz] of [[-0.45, -0.25], [0.45, -0.25], [-0.45, 0.3], [0.45, 0.3]] as const) {
    stove.add(mesh(new THREE.CylinderGeometry(0.2, 0.2, 0.03, 16), mat(0x1a1b1d), bx, TOP + 0.08, bz))
  }
  for (let k = 0; k < 4; k += 1) stove.add(ball(0.05, 0xffd166, -0.6 + k * 0.4, 0.95, 0.75, 8))
  const flame = mesh(new THREE.CylinderGeometry(0.19, 0.19, 0.02, 16), mat(0xff7a2a, { emissive: 0xff5a1a, emissiveIntensity: 1.6 }), 0.45, TOP + 0.1, -0.25)
  flame.visible = false
  const pot = new THREE.Group()
  pot.add(mesh(new THREE.CylinderGeometry(0.34, 0.3, 0.42, 24), steel, 0, 0.21, 0),
    mesh(new THREE.TorusGeometry(0.34, 0.03, 6, 24), mat(0xffffff), 0, 0.42, 0).rotateX(Math.PI / 2),
    mesh(new THREE.CylinderGeometry(0.3, 0.3, 0.02, 20), mat(0xffb347), 0, 0.38, 0))
  pot.position.set(0.45, TOP + 0.1, -0.25)
  const steam: THREE.Mesh[] = []
  for (let i = 0; i < 4; i += 1) {
    const puff = mesh(new THREE.SphereGeometry(0.13 + (i % 2) * 0.04, 10, 8), mat(0xffffff, { transparent: true, opacity: 0.5, roughness: 1 }),
      0.45 + (i - 1.5) * 0.09, TOP + 0.7 + i * 0.22, -0.25)
    puff.castShadow = false
    puff.visible = false
    stove.add(puff)
    steam.push(puff)
  }
  stove.position.set(STATION_X.stove, 0, COUNTER_Z)
  root.add(stove)
  engine.mergeStatic(stove, [flame, ...steam])
  stove.add(flame, pot)
  engine.mergeStatic(pot)
  const cook = chef({ coat: 0xffffff, apron: 0xff6f61, skin: 0xe0a882, hat: 'toque', accent: 0xff6f61, prop: 'spoon' })
  cook.figure.position.set(0.1, 0, -1.05)
  stove.add(cook.figure)
  station('stove', stove)

  // Plating: a plate with a cloche; the dish appears only when the service says it was served.
  const plating = new THREE.Group()
  plating.add(mesh(new THREE.CylinderGeometry(0.55, 0.45, 0.05, 28), mat(0xffffff), 0, TOP + 0.04, 0.1),
    mesh(new THREE.TorusGeometry(0.5, 0.03, 6, 28), mat(0x6ec6ff), 0, TOP + 0.07, 0.1).rotateX(Math.PI / 2))
  plating.position.set(STATION_X.plating, 0, COUNTER_Z)
  root.add(plating)
  engine.mergeStatic(plating)
  const dish = new THREE.Group()
  dish.add(mesh(new THREE.SphereGeometry(0.3, 16, 10, 0, Math.PI * 2, 0, Math.PI / 2), mat(0xe0903a), 0, 0, 0),
    ball(0.08, 0x5bb84a, 0.1, 0.24, 0.05, 8), ball(0.06, 0xe8452e, -0.12, 0.2, 0.08, 8), ball(0.05, 0xffe03a, 0.02, 0.26, -0.12, 8))
  dish.position.set(0, TOP + 0.06, 0.1)
  dish.visible = false
  plating.add(dish)
  engine.mergeStatic(dish)
  const refusedSign = new THREE.Group()
  const cross = mat(0xe04a3a, { emissive: 0x8a1f14, emissiveIntensity: 0.4 })
  refusedSign.add(box(0.7, 0.1, 0.1, cross, 0, 0, 0).rotateZ(0.785), box(0.7, 0.1, 0.1, cross, 0, 0, 0).rotateZ(-0.785))
  refusedSign.position.set(0, TOP + 0.3, 0.1)
  refusedSign.visible = false
  plating.add(refusedSign)
  const cloche = new THREE.Group()
  cloche.add(mesh(new THREE.SphereGeometry(0.45, 20, 10, 0, Math.PI * 2, 0, Math.PI / 2), mat(0xdfe4e8, { metalness: 0.6, roughness: 0.25 }), 0, 0, 0),
    ball(0.06, 0xd4a64a, 0, 0.48, 0, 10))
  cloche.position.set(0, TOP + 0.06, 0.1)
  plating.add(cloche)
  station('plating', plating)

  // Judging table: a round coral table, the bell and a score card stand (the score itself is in HTML), the critic.
  const judging = new THREE.Group()
  judging.add(mesh(new THREE.CylinderGeometry(0.85, 0.85, 0.08, 28), mat(0xff8a6a), 0, TOP - 0.04, 0.2),
    mesh(new THREE.CylinderGeometry(0.1, 0.16, TOP - 0.08, 10), mat(0x8a5a3a), 0, (TOP - 0.08) / 2, 0.2),
    mesh(new THREE.CylinderGeometry(0.45, 0.5, 0.06, 18), mat(0x8a5a3a), 0, 0.03, 0.2),
    box(0.4, 0.3, 0.04, 0xfff8e8, 0.32, TOP + 0.18, 0.1))
  const bell = new THREE.Group()
  bell.add(mesh(new THREE.SphereGeometry(0.2, 16, 8, 0, Math.PI * 2, 0, Math.PI / 2), mat(0xe8c050, { metalness: 0.7, roughness: 0.3 }), 0, 0, 0),
    mesh(new THREE.SphereGeometry(0.045, 8, 6), mat(0xe8c050, { metalness: 0.7, roughness: 0.3 }), 0, 0.22, 0))
  bell.position.set(-0.3, TOP, 0.35)
  judging.add(bell)
  judging.position.set(STATION_X.judging, 0, -1.1)
  root.add(judging)
  solidsOf(judging, solids)
  engine.mergeStatic(judging, [bell])
  engine.mergeStatic(bell)
  const critic = chef({ coat: 0x8a6ad8, apron: 0xb9a4f0, skin: 0xc98e6a, hat: 'beret', accent: 0x2b2b3a, prop: 'pad' })
  critic.figure.position.set(0, 0, -1.0)
  judging.add(critic.figure)
  station('judging', judging)

  // ---- the head chef: the player's own character (WASD) in a white double-breasted jacket and tall toque ----
  // Human proportions (legs about half the height) with hip and shoulder pivots for the walk cycle.
  const player = new THREE.Group()
  const playerBody = new THREE.Group()
  player.add(playerBody)
  const jacket = mat(0xf8f6f0, { roughness: 0.75 })
  const checks = surface('tiles', 0x3a3f4a, 0.85) // houndstooth-like checked trousers
  const skinTone = 0xdcae8a
  function limb(x: number, y: number, length: number, radius: number, material: THREE.Material, end: THREE.Mesh) {
    const pivot = new THREE.Group()
    pivot.position.set(x, y, 0)
    const part = mesh(new THREE.CylinderGeometry(radius, radius * 0.85, length, 10), material, 0, -length / 2, 0)
    end.position.y = -length - 0.03
    pivot.add(part, end)
    return pivot
  }
  const shoe = () => box(0.15, 0.08, 0.28, 0x1b1b1f, 0, 0, 0.05)
  const legL = limb(-0.12, 0.78, 0.72, 0.09, checks, shoe())
  const legR = limb(0.12, 0.78, 0.72, 0.09, checks, shoe())
  const armL = limb(-0.34, 1.48, 0.6, 0.075, jacket, ball(0.07, skinTone, 0, 0, 0, 10))
  const armR = limb(0.34, 1.48, 0.6, 0.075, jacket, ball(0.07, skinTone, 0, 0, 0, 10))
  const torso = mesh(new THREE.CylinderGeometry(0.3, 0.26, 0.78, 16), jacket, 0, 1.18, 0)
  playerBody.add(torso, box(0.6, 0.1, 0.3, 0xf8f6f0, 0, 1.53, 0),
    ...[1.32, 1.18, 1.04].flatMap(y => [ball(0.028, 0x2b2b3a, -0.09, y, 0.27, 8), ball(0.028, 0x2b2b3a, 0.09, y, 0.26, 8)]),
    box(0.62, 0.08, 0.36, 0x2b2b3a, 0, 0.8, 0), // belt line under the jacket
    box(0.22, 0.07, 0.06, 0xe04a3a, 0, 1.55, 0.22), // neckerchief
    mesh(new THREE.CylinderGeometry(0.07, 0.08, 0.12, 8), mat(skinTone), 0, 1.61, 0),
    ball(0.2, skinTone, 0, 1.8, 0, 18), ball(0.026, 0x2b2b3a, -0.07, 1.83, 0.18, 6), ball(0.026, 0x2b2b3a, 0.07, 1.83, 0.18, 6),
    mesh(new THREE.CylinderGeometry(0.2, 0.21, 0.08, 16), mat(0xffffff), 0, 1.96, 0),
    mesh(new THREE.CylinderGeometry(0.24, 0.19, 0.34, 16), mat(0xffffff, { roughness: 0.9 }), 0, 2.16, 0))
  playerBody.add(legL, legR, armL, armR)
  root.add(player)
  for (const part of [legL, legR, armL, armR]) engine.mergeStatic(part)
  engine.mergeStatic(playerBody, [legL, legR, armL, armR])

  // The walkable floor is in front of the counter (the crew works behind it); the fridge, the critic's table and
  // the walls are solid.
  const walker = new Walker(engine, { root: player, body: playerBody, legL, legR, armL, armR }, {
    spawn: [-2.4, 1.0], facing: Math.PI, speed: 2.6, radius: 0.3,
    bounds: { minX: -8.7, maxX: 8.7, minZ: -1.35, maxZ: 3.0 }, solids, reach: 1.25, eye: 1.2,
    kinds: { fridge: 0, recipe: 0, station: 0.12 },
  })

  // ---- reacting to the real job ----
  function activeStation(job: any): Station | '' {
    if (!job) return ''
    if (['served', 'refused', 'failed'].includes(job.status)) return job.status === 'failed' ? '' : 'plating'
    if (job.stage === 'inspecting' || job.stage === 'queued') return 'prep'
    if (job.stage === 'cooking') return 'stove'
    if (job.stage === 'judging') return 'judging'
    return ''
  }

  const rest = () => {
    cook.arm.rotation.set(-0.5, 0, 0)
    inspector.head.rotation.set(0, 0, 0)
    critic.head.rotation.set(0, 0, 0)
    bell.rotation.z = 0
    magnifier.position.x = -0.3
    knife.position.y = TOP + 0.08
    knife.rotation.z = 0
    steam.forEach((p, i) => { p.position.y = TOP + 0.7 + i * 0.22; (p.material as THREE.MeshStandardMaterial).opacity = 0.5 })
  }
  let effectsOn: Station | '' = ''
  let clock = 0
  function effects(dt: number) {
    clock += dt
    if (effectsOn === 'stove') {
      steam.forEach((puff, i) => {
        const k = (clock * 0.55 + i / steam.length) % 1
        puff.position.y = TOP + 0.6 + k * 1.1
        puff.scale.setScalar(0.8 + k * 0.7)
        ;(puff.material as THREE.MeshStandardMaterial).opacity = 0.55 * (1 - k)
      })
      cook.arm.rotation.x = -0.9 + Math.sin(clock * 5) * 0.25
      cook.arm.rotation.z = Math.cos(clock * 5) * 0.2
      knife.position.y = TOP + 0.08 + Math.abs(Math.sin(clock * 9)) * 0.14 // chopping at the counter
      knife.rotation.z = Math.abs(Math.sin(clock * 9)) * 0.35
    }
    if (effectsOn === 'judging') {
      bell.rotation.z = Math.sin(clock * 7) * 0.15
      critic.head.rotation.x = 0.12 + Math.sin(clock * 3) * 0.12
    }
    if (effectsOn === 'prep') {
      magnifier.position.x = -0.3 + Math.sin(clock * 2) * 0.3
      inspector.head.rotation.y = Math.sin(clock * 2) * 0.35
      inspector.head.rotation.x = 0.25
    }
    return effectsOn === 'stove' || effectsOn === 'judging' || effectsOn === 'prep'
  }

  let lastOutcome = ''
  function update(job: any, nextFocus: KitchenFocus = { items: [], editable: true }) {
    const items = nextFocus.items ?? []
    const editable = !!nextFocus.editable && !job
    const wantOpen = !!nextFocus.fridgeOpen && editable
    if (wantOpen !== doorOpen) {
      doorOpen = wantOpen
      const from = hinge.rotation.y
      const to = wantOpen ? DOOR_OPEN : 0
      if (wantOpen) for (const g of pantryProps.values()) g.visible = true
      let time = 0
      engine.animate('fridge-door', (dt) => {
        time = Math.min(0.5, time + dt)
        const k = time / 0.5
        hinge.rotation.y = from + (to - from) * (1 - (1 - k) ** 3)
        if (time >= 0.5 && !doorOpen) for (const g of pantryProps.values()) g.visible = false
        return time < 0.5
      })
    }
    fridge.userData.pick.disabled = !editable
    for (const [name, g] of pantryProps) {
      if (!doorOpen && hinge.rotation.y === 0) g.visible = false
      g.userData.chosen.visible = items.includes(name)
      g.userData.pick.disabled = !editable || !doorOpen
      g.scale.setScalar(nextFocus.hover === `pantry:${name}` && editable ? 1.15 : 1)
    }
    fillTray(job?.request?.ingredients ?? items, editable)

    const now = activeStation(job)
    glow.intensity = now ? 7 : 0
    if (now) glow.position.set(STATION_X[now], 2.6, -0.4)
    const invite = !job && !!nextFocus.ready ? 'prep' : ''
    for (const [name, ring] of stationRing) ring.visible = name === now || name === invite || nextFocus.hover === `station:${name}`
    const cooking = job?.stage === 'cooking' && !['served', 'refused', 'failed'].includes(job?.status)
    flame.visible = cooking
    steam.forEach(p => { p.visible = cooking })
    const served = job?.status === 'served'
    dish.visible = served
    cloche.visible = !served && job?.status !== 'refused'
    refusedSign.visible = job?.status === 'refused'

    // A short "ta-da" only when the service's answer changes to served or refused, never on a re-render.
    const outcome = served || job?.status === 'refused' ? `${job?.job_id ?? job?.id ?? ''}:${job?.status}` : ''
    if (outcome && outcome !== lastOutcome) {
      const target = served ? dish : refusedSign
      let k = 0
      target.scale.setScalar(0.01)
      engine.animate('kitchen-outcome', (dt) => {
        k = Math.min(1, k + dt / 0.45)
        target.scale.setScalar(Math.max(0.01, k * (1 + 0.3 * Math.sin(k * Math.PI)))) // grow, overshoot, settle at 1
        return k < 1
      })
    }
    lastOutcome = outcome

    const wanted = ['stove', 'judging', 'prep'].includes(now) ? now : ''
    if (wanted !== effectsOn) {
      effectsOn = wanted
      rest()
      if (wanted && !engine.reducedMotion) engine.animate('kitchen-effects', effects)
      else engine.requestRender()
    }
    // (No automatic camera move toward the active station: the player's follow camera owns the view.)
  }
  update(state, focus)

  return { update, walker, dispose() { effectsOn = '' } }
}

const scene: SceneModule<any, KitchenFocus> = {
  background: 0xffe8d0,
  camera: { position: [0, 9.4, 7.6], target: [0, 1.7, -1.7], fov: 40, wideAspect: 2.05, minDistance: 6, maxDistance: 18,
    minPolar: 0.45, maxPolar: 1.2, azimuthRange: 0.7 },
  create: build,
}
export default scene
