// Fridge Wars scene: an original low-poly kitchen line, left to right: fridge/pantry -> ingredient tray ->
// preparation counter -> stove -> plating -> judging station.
//
// Built from public data only: the player's ingredient list (local form state) and the job the service returns
// (status, stage, attempt). Picks become intentions for the page: toggle a pantry item, remove a tray item, or
// focus a station's HTML controls. Nothing here sends a request. Steam, chopping and the bell are looks only:
// they never decide safety, score, retries or completion, and there is no percentage progress.
import * as THREE from 'three'
import type { SceneEngine } from './engine'
import type { SceneModule } from './types'
import { PANTRY } from '../utils/pantry'

export interface KitchenFocus { items: string[], editable: boolean, hover?: string }

const STATION_X = { fridge: -6.2, tray: -3.5, prep: -1.0, stove: 1.6, plating: 4.1, judging: 6.5 }
type Station = keyof typeof STATION_X
const STATION_LABEL: Record<Station, string> = { fridge: 'Fridge and pantry', tray: 'Ingredient tray',
  prep: 'Pantry inspector (preparation counter)', stove: 'Chef (stove)', plating: 'Plating', judging: 'Critic (judging table)' }
const WARM = 0xffb36b

function build(engine: SceneEngine, state: any, focus: KitchenFocus) {
  const t = <T extends { dispose: () => void }>(x: T) => engine.tracker.track(x)
  const shadows = engine.renderer.shadowMap.enabled
  const mats = new Map<number, THREE.MeshStandardMaterial>()
  const mat = (color: number, extra: THREE.MeshStandardMaterialParameters = {}) => {
    if (Object.keys(extra).length) return t(new THREE.MeshStandardMaterial({ color, roughness: 0.7, ...extra }))
    if (!mats.has(color)) mats.set(color, t(new THREE.MeshStandardMaterial({ color, roughness: 0.7 })))
    return mats.get(color)!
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
  const root = new THREE.Group()
  engine.scene.add(root)

  // ---- warm light ----
  engine.scene.add(new THREE.HemisphereLight(0xfff1dd, 0x3a2a22, 0.8))
  const sun = new THREE.DirectionalLight(0xffe2b8, 1.4)
  sun.position.set(4, 11, 8)
  sun.castShadow = shadows
  sun.shadow.mapSize.set(1024, 1024)
  Object.assign(sun.shadow.camera, { left: -10, right: 10, top: 6, bottom: -6, near: 1, far: 40 })
  sun.shadow.bias = -0.0005
  engine.scene.add(sun)

  // ---- room: tiled floor, back wall, a long counter ----
  root.add(box(17, 0.3, 6, 0x9a7a5a, 0, -0.15, 0.4))
  for (let i = 0; i < 17; i += 1) {
    if (i % 2) root.add(box(1, 0.01, 6, 0x8a6c4e, -8 + i, 0.005, 0.4))
  }
  root.add(box(17, 4, 0.3, 0xf3e3c4, 0, 2, -2.6))
  root.add(box(17, 0.6, 0.05, 0x7fb6a6, 0, 1.6, -2.44)) // tile band on the wall
  const counterTop = 0xe9dcc6
  root.add(box(11.6, 0.95, 1.6, 0x8fb8ad, 0.95, 0.475, -1.4), box(11.8, 0.1, 1.75, counterTop, 0.95, 1.0, -1.4))

  // ---- stations ----
  const stationGlow = new Map<Station, THREE.PointLight>()
  const stationRing = new Map<Station, THREE.Mesh>()
  const ringMat = mat(WARM, { emissive: WARM, emissiveIntensity: 0.9, transparent: true, opacity: 0.85 })
  function station(name: Station, x: number, pickable: THREE.Object3D | null) {
    const glow = new THREE.PointLight(WARM, 0, 3.5, 1.8)
    glow.position.set(x, 2.4, -0.6)
    root.add(glow)
    stationGlow.set(name, glow)
    const ring = mesh(new THREE.TorusGeometry(0.9, 0.05, 6, 32), ringMat, x, 0.04, 0.6)
    ring.rotation.x = Math.PI / 2
    ring.castShadow = false
    ring.visible = false
    root.add(ring)
    stationRing.set(name, ring)
    if (pickable) engine.makePickable(pickable, { kind: 'station', id: name, label: STATION_LABEL[name] })
  }

  // Fridge with open door and three pantry shelves.
  const fridge = new THREE.Group()
  const shell = 0xf4f1ea
  fridge.add(box(1.9, 2.9, 0.1, shell, 0, 1.45, -0.65), box(0.1, 2.9, 1.4, shell, -0.9, 1.45, 0),
    box(0.1, 2.9, 1.4, shell, 0.9, 1.45, 0), box(1.9, 0.12, 1.4, shell, 0, 2.9, 0), box(1.9, 0.2, 1.4, shell, 0, 0.1, 0),
    box(1.7, 2.6, 0.04, 0x9fc3cf, 0, 1.45, -0.58)) // an open fridge: walls only, cool inside wall
  // The door stands open to the left, edge-on to the camera, so the shelves stay in view.
  const door = box(1.3, 2.7, 0.08, 0xf4f1ea, -1.62, 1.45, 0.95)
  door.rotation.y = 1.45
  fridge.add(door)
  fridge.position.set(STATION_X.fridge, 0, -1.6)
  root.add(fridge)
  const shelfY = [0.55, 1.35, 2.15]
  for (const y of shelfY) fridge.add(box(1.6, 0.05, 1.1, 0xcfe3ea, 0, y, 0.15))
  const fridgeLight = new THREE.PointLight(0xdff4ff, 0.9, 2.4, 1.8)
  fridgeLight.position.set(0, 2.5, 0.8)
  fridge.add(fridgeLight)
  station('fridge', STATION_X.fridge, null)

  // ---- ingredient props ----
  function prop(name: string): THREE.Group {
    const g = new THREE.Group()
    const add = (m: THREE.Mesh) => { g.add(m); return m }
    switch (name) {
      case 'tomato': add(mesh(new THREE.SphereGeometry(0.17, 14, 10), mat(0xd9402b), 0, 0.17)); add(box(0.08, 0.04, 0.08, 0x3f8a3a, 0, 0.34)); break
      case 'egg': { const e = add(mesh(new THREE.SphereGeometry(0.12, 14, 10), mat(0xf6ecd8), 0, 0.15)); e.scale.y = 1.3; break }
      case 'cheese': { const c = add(mesh(new THREE.CylinderGeometry(0.22, 0.22, 0.16, 3, 1, false, 0, Math.PI * 0.6), mat(0xf2c443), 0, 0.08)); c.rotation.y = 0.4; break }
      case 'chicken': add(mesh(new THREE.SphereGeometry(0.15, 12, 8), mat(0xe8b08a), 0, 0.15)); { const b = add(mesh(new THREE.CylinderGeometry(0.035, 0.045, 0.22, 8), mat(0xf4e7d6), 0.16, 0.13)); b.rotation.z = 1.2 } break
      case 'garlic': add(mesh(new THREE.SphereGeometry(0.12, 10, 8), mat(0xf1ead9), 0, 0.12)); add(mesh(new THREE.ConeGeometry(0.04, 0.1, 6), mat(0xe2d6bd), 0, 0.27)); break
      case 'lemon': { const l = add(mesh(new THREE.SphereGeometry(0.14, 14, 10), mat(0xf4dc3a), 0, 0.14)); l.scale.x = 1.35; break }
      case 'onion': add(mesh(new THREE.SphereGeometry(0.15, 12, 10), mat(0x9a5a7a), 0, 0.15)); add(mesh(new THREE.ConeGeometry(0.05, 0.12, 6), mat(0xb58a6a), 0, 0.33)); break
      case 'carrot': { const c = add(mesh(new THREE.ConeGeometry(0.08, 0.42, 8), mat(0xec8a2c), 0, 0.09)); c.rotation.z = Math.PI / 2; add(box(0.06, 0.08, 0.06, 0x4f9a3a, 0.24, 0.09)); break }
      case 'potato': { const p = add(mesh(new THREE.SphereGeometry(0.15, 10, 8), mat(0xb98b55), 0, 0.12)); p.scale.set(1.3, 0.8, 1); break }
      case 'mushroom': add(mesh(new THREE.CylinderGeometry(0.05, 0.06, 0.14, 8), mat(0xf1e6d2), 0, 0.07)); add(mesh(new THREE.SphereGeometry(0.14, 12, 8, 0, Math.PI * 2, 0, Math.PI / 2), mat(0x9a6b4a), 0, 0.14)); break
      case 'rice': add(mesh(new THREE.CylinderGeometry(0.15, 0.17, 0.32, 10), mat(0xefe6cf), 0, 0.16)); add(box(0.2, 0.04, 0.2, 0xc9a65f, 0, 0.33)); break
      case 'pasta': add(box(0.26, 0.34, 0.1, 0x2f6fb0, 0, 0.17)); add(box(0.2, 0.12, 0.02, 0xf4d58a, 0, 0.2, 0.06)); break
      default: {
        // A labelled jar for any typed ingredient: the label is drawn from the player's own text.
        add(mesh(new THREE.CylinderGeometry(0.14, 0.14, 0.3, 14), mat(0xbfe0e8, { transparent: true, opacity: 0.75 }), 0, 0.15))
        add(mesh(new THREE.CylinderGeometry(0.15, 0.15, 0.06, 14), mat(0x8a6a45), 0, 0.33))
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
  const pantryRing = mat(0x6fd3a8, { emissive: 0x6fd3a8, emissiveIntensity: 0.8 })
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
  tray.add(box(2.2, 0.08, 1.2, 0xb8865a, 0, 1.09, 0), box(2.3, 0.14, 0.06, 0x9a6b44, 0, 1.15, 0.6), box(2.3, 0.14, 0.06, 0x9a6b44, 0, 1.15, -0.6))
  tray.position.set(STATION_X.tray, 0, -1.3)
  root.add(tray)
  station('tray', STATION_X.tray, tray)
  let trayItems: THREE.Group[] = []
  let trayKey = ''
  function fillTray(items: string[], editable: boolean) {
    const key = items.join('|') + (editable ? '+' : '-')
    if (key === trayKey) return
    trayKey = key
    for (const g of trayItems) {
      engine.removePickable(g)
      tray.remove(g)
      g.traverse((o: any) => o.geometry?.dispose()) // shared materials stay; the tracker frees the rest at the end
    }
    trayItems = items.slice(0, 12).map((name, index) => {
      const g = prop(name)
      g.position.set(-0.8 + (index % 4) * 0.53, 1.13, -0.35 + Math.floor(index / 4) * 0.35)
      g.scale.setScalar(0.85)
      tray.add(g)
      engine.makePickable(g, { kind: 'tray', id: name, label: `On the tray: ${name}`, disabled: !editable })
      return g
    })
  }

  // Preparation counter: chopping board and knife (the pantry inspector's station).
  const prep = new THREE.Group()
  prep.add(box(1.4, 0.06, 0.9, 0xd9b07a, 0, 1.08, 0))
  const knife = box(0.6, 0.02, 0.08, 0xc9ced2, 0.25, 1.13, 0.25)
  knife.rotation.y = 0.5
  prep.add(knife, box(0.22, 0.05, 0.1, 0x3a2a22, -0.12, 1.13, 0.42))
  const magnifier = new THREE.Group()
  magnifier.add(mesh(new THREE.TorusGeometry(0.16, 0.03, 8, 24), mat(0x7a5a3a), 0, 0, 0),
    mesh(new THREE.CylinderGeometry(0.025, 0.025, 0.3, 6), mat(0x7a5a3a), 0, -0.3, 0))
  magnifier.position.set(-0.3, 1.6, 0)
  prep.add(magnifier)
  prep.position.set(STATION_X.prep, 0, -1.3)
  root.add(prep)
  station('prep', STATION_X.prep, prep)

  // Stove with a pot and steam.
  const stove = new THREE.Group()
  stove.add(box(1.8, 0.08, 1.2, 0x2f3236, 0, 1.08, 0))
  for (const [bx, bz] of [[-0.45, -0.25], [0.45, -0.25], [-0.45, 0.3], [0.45, 0.3]] as const) {
    const burner = mesh(new THREE.CylinderGeometry(0.2, 0.2, 0.03, 16), mat(0x1a1b1d), bx, 1.13, bz)
    stove.add(burner)
  }
  const flame = mesh(new THREE.CylinderGeometry(0.19, 0.19, 0.02, 16), mat(0xff7a2a, { emissive: 0xff5a1a, emissiveIntensity: 1.5 }), -0.45, 1.15, 0.3)
  flame.visible = false
  stove.add(flame)
  stove.add(mesh(new THREE.CylinderGeometry(0.32, 0.28, 0.42, 18), mat(0xb44a3a), -0.45, 1.36, 0.3))
  const steam: THREE.Mesh[] = []
  const steamMat = mat(0xffffff, { transparent: true, opacity: 0.45, roughness: 1 })
  for (let i = 0; i < 3; i += 1) {
    const puff = mesh(new THREE.SphereGeometry(0.12 + i * 0.03, 10, 8), steamMat, -0.45 + (i - 1) * 0.08, 1.7 + i * 0.25, 0.3)
    puff.castShadow = false
    puff.visible = false
    stove.add(puff)
    steam.push(puff)
  }
  stove.position.set(STATION_X.stove, 0, -1.3)
  root.add(stove)
  station('stove', STATION_X.stove, stove)

  // Plating: a plate with a cloche; the dish appears only when the service says it was served.
  const plating = new THREE.Group()
  plating.add(mesh(new THREE.CylinderGeometry(0.5, 0.42, 0.05, 24), mat(0xfaf7f0), 0, 1.09, 0))
  const dish = new THREE.Group()
  dish.add(mesh(new THREE.SphereGeometry(0.28, 14, 10, 0, Math.PI * 2, 0, Math.PI / 2), mat(0xc9803a), 0, 1.11, 0),
    mesh(new THREE.SphereGeometry(0.07, 8, 6), mat(0x4f9a3a), 0.1, 1.35, 0.05))
  dish.visible = false
  plating.add(dish)
  const refusedSign = new THREE.Group()
  const cross = mat(0xc0392b, { emissive: 0x8a1f14, emissiveIntensity: 0.4 })
  const barA = box(0.7, 0.1, 0.1, cross, 0, 1.3, 0)
  barA.rotation.z = 0.785
  const barB = box(0.7, 0.1, 0.1, cross, 0, 1.3, 0)
  barB.rotation.z = -0.785
  refusedSign.add(barA, barB)
  refusedSign.visible = false
  plating.add(refusedSign)
  const cloche = mesh(new THREE.SphereGeometry(0.45, 18, 10, 0, Math.PI * 2, 0, Math.PI / 2), mat(0xd6dade, { metalness: 0.6, roughness: 0.3 }), 0, 1.1, 0)
  plating.add(cloche)
  plating.position.set(STATION_X.plating, 0, -1.3)
  root.add(plating)
  station('plating', STATION_X.plating, plating)

  // Judging table: a small round table, a bell and a score card stand (the score itself is in HTML).
  const judging = new THREE.Group()
  judging.add(mesh(new THREE.CylinderGeometry(0.8, 0.8, 0.08, 24), mat(0x7a4a3a), 0, 1.0, 0.2),
    mesh(new THREE.CylinderGeometry(0.1, 0.16, 1.0, 10), mat(0x5a3428), 0, 0.5, 0.2))
  const bell = new THREE.Group()
  bell.add(mesh(new THREE.SphereGeometry(0.2, 14, 8, 0, Math.PI * 2, 0, Math.PI / 2), mat(0xd9b040, { metalness: 0.7, roughness: 0.3 }), 0, 0, 0),
    mesh(new THREE.SphereGeometry(0.04, 8, 6), mat(0xd9b040), 0, 0.22, 0))
  bell.position.set(-0.3, 1.04, 0.3)
  judging.add(bell, box(0.4, 0.3, 0.04, 0xfaf3e0, 0.3, 1.2, 0.1))
  judging.position.set(STATION_X.judging, 0, -1.3)
  root.add(judging)
  station('judging', STATION_X.judging, judging)

  // ---- reacting to the real job ----
  function activeStation(job: any): Station | '' {
    if (!job) return ''
    if (['served', 'refused', 'failed'].includes(job.status)) return job.status === 'failed' ? '' : 'plating'
    if (job.stage === 'inspecting' || job.stage === 'queued') return 'prep'
    if (job.stage === 'cooking') return 'stove'
    if (job.stage === 'judging') return 'judging'
    return ''
  }

  let effectsOn: Station | '' = ''
  let clock = 0
  function effects(dt: number) {
    clock += dt
    if (effectsOn === 'stove') steam.forEach((puff, i) => {
      const k = (clock * 0.6 + i / 3) % 1
      puff.position.y = 1.65 + k * 0.9
      ;(puff.material as THREE.MeshStandardMaterial).opacity = 0.5 * (1 - k)
    })
    if (effectsOn === 'judging') bell.rotation.z = Math.sin(clock * 6) * 0.15
    if (effectsOn === 'prep') magnifier.position.x = -0.3 + Math.sin(clock * 2) * 0.25
    return effectsOn === 'stove' || effectsOn === 'judging' || effectsOn === 'prep'
  }

  function update(job: any, nextFocus: KitchenFocus = { items: [], editable: true }) {
    const items = nextFocus.items ?? []
    const editable = !!nextFocus.editable && !job
    for (const [name, g] of pantryProps) {
      g.userData.chosen.visible = items.includes(name)
      g.userData.pick.disabled = !editable
      g.scale.setScalar(nextFocus.hover === `pantry:${name}` && editable ? 1.15 : 1)
    }
    fillTray(job?.request?.ingredients ?? items, editable)

    const now = activeStation(job)
    for (const [name, glow] of stationGlow) {
      glow.intensity = name === now ? 6 : 0
      stationRing.get(name)!.visible = name === now || nextFocus.hover === `station:${name}`
    }
    const cooking = job?.stage === 'cooking' && !['served', 'refused', 'failed'].includes(job?.status)
    flame.visible = cooking
    steam.forEach(p => { p.visible = cooking })
    const served = job?.status === 'served'
    dish.visible = served
    cloche.visible = !served && job?.status !== 'refused'
    refusedSign.visible = job?.status === 'refused'
    bell.rotation.z = 0
    magnifier.position.x = -0.3

    const wanted = ['stove', 'judging', 'prep'].includes(now) ? now : ''
    if (wanted !== effectsOn) {
      effectsOn = wanted
      if (wanted && !engine.reducedMotion) engine.animate('kitchen-effects', effects)
      else if (wanted === 'stove') steam.forEach((p, i) => { p.position.y = 1.7 + i * 0.25 }) // still steam
    }
    if (now) engine.lookToward(new THREE.Vector3(STATION_X[now as Station], 1, -1.3), 0.25)
  }
  update(state, focus)

  return { update, dispose() { effectsOn = '' } }
}

const scene: SceneModule<any, KitchenFocus> = {
  background: 0x2a2220,
  camera: { position: [0.2, 8.2, 10.6], target: [0.2, 0.9, -1.0], fov: 40, wideAspect: 1.75, minDistance: 6, maxDistance: 18,
    minPolar: 0.5, maxPolar: 1.3, azimuthRange: 0.7 },
  create: build,
}
export default scene
