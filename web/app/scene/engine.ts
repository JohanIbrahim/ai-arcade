// The shared 3D engine for every game scene (client only: imported lazily by GameScene.client.vue).
//
// It owns one WebGL renderer, one camera with bounded orbit, one animation scheduler and the picking. It knows
// nothing about games: a scene module builds objects, marks some of them pickable, and receives the player's
// intentions back. It never makes a network request; the game controllers do that.
//
// Rendering is on demand: a frame is drawn when something changed (resize, camera move, state update,
// highlight) or while a short animation runs. Nothing is drawn while the tab is hidden.
import * as THREE from 'three'
import { OrbitControls } from 'three/addons/controls/OrbitControls.js'
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js'
import { QUALITY, drawingPixelRatio, type Quality } from '../utils/graphics'

export interface PickData { kind: string, id: string, label: string, disabled?: boolean }
export type EngineStatus = 'ready' | 'failed'

export interface EngineOptions {
  quality: Quality
  reducedMotion: boolean
  // wideAspect: the narrowest aspect at which the whole scene still fits at `fov` (default WIDE_ASPECT).
  camera: { position: [number, number, number], target: [number, number, number], fov?: number, wideAspect?: number,
    minDistance: number, maxDistance: number, minPolar: number, maxPolar: number, azimuthRange: number }
  background: number
  onPick: (pick: PickData) => void
  onHover?: (pick: PickData | null) => void
  onFailure: (reason: string) => void
  /** Called after every drawn frame (camera move, animation, resize): overlays re-anchor themselves. */
  onRender?: () => void
}

/** A pickable thing as the page sees it on screen: for anchored overlays and keyboard hotspots. */
export interface ScreenSpot { pick: PickData, x: number, y: number, visible: boolean }

export class GraphicsUnavailable extends Error {}

const shadowBox = new THREE.Box3()
const shadowSize = new THREE.Vector3()
/** Flat things (floors, rugs, papers) and props under 0.3 units cast no shadow anyone can see. */
function castsUsefulShadow(mesh: THREE.Object3D) {
  shadowBox.setFromObject(mesh).getSize(shadowSize)
  return Math.max(shadowSize.x, shadowSize.y, shadowSize.z) >= 0.3 && shadowSize.y >= 0.06
}

/** Everything a scene creates goes through track() so dispose() can free it, once, at the end. */
export class Tracker {
  private items = new Set<{ dispose: () => void }>()
  track<T extends { dispose: () => void }>(item: T): T {
    this.items.add(item)
    return item
  }
  dispose() {
    for (const item of this.items) {
      try { item.dispose() } catch { /* already gone */ }
    }
    this.items.clear()
  }
  get size() { return this.items.size }
}

const CLICK_SLOP_PX = 6
const WIDE_ASPECT = 1.5
const MAX_FOV = 95 // vertical; on a portrait phone (aspect ~0.6) that is only ~60 degrees across, so no fish-eye
const CLICK_MAX_MS = 700

export class SceneEngine {
  readonly scene = new THREE.Scene()
  readonly camera: THREE.PerspectiveCamera
  readonly renderer: THREE.WebGLRenderer
  readonly controls: OrbitControls
  readonly tracker = new Tracker()
  readonly pickables: THREE.Object3D[] = []
  /** In-world text surfaces by id (scene/surface.ts), filled by the scene; GameScene feeds them the page's text. */
  readonly surfaces = new Map<string, { mesh: THREE.Mesh, width: number, height: number, pages: number,
    set: (content: any) => number }>()
  reducedMotion: boolean
  private quality: Quality
  private frame = 0
  private disposed = false
  private animations = new Map<string, (dt: number) => boolean>()
  private last = 0
  private observer: ResizeObserver
  private raycaster = new THREE.Raycaster()
  private pointer = new THREE.Vector2()
  private down: { x: number, y: number, t: number, id: number } | null = null
  private hovered: PickData | null = null
  private removers: (() => void)[] = []
  stats = { frames: 0 }

  constructor(private canvas: HTMLCanvasElement, private container: HTMLElement, private options: EngineOptions) {
    this.quality = options.quality
    this.reducedMotion = options.reducedMotion
    const preset = QUALITY[this.quality]
    if (!canvas.getContext('webgl2')) throw new GraphicsUnavailable('This browser or device has no WebGL 2.')
    try {
      this.renderer = new THREE.WebGLRenderer({ canvas, antialias: preset.antialias, powerPreference: 'high-performance' })
    } catch {
      throw new GraphicsUnavailable('The 3D renderer could not start on this device.')
    }
    this.renderer.outputColorSpace = THREE.SRGBColorSpace
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping
    this.renderer.shadowMap.enabled = preset.shadows
    this.renderer.shadowMap.type = THREE.PCFSoftShadowMap
    this.renderer.shadowMap.autoUpdate = false // see requestRender
    this.scene.background = new THREE.Color(options.background)

    const view = options.camera
    this.camera = new THREE.PerspectiveCamera(view.fov ?? 45, 1, 0.1, 200)
    this.camera.position.set(...view.position)
    this.controls = new OrbitControls(this.camera, canvas)
    this.controls.target.set(...view.target)
    this.controls.enablePan = false
    this.controls.enableDamping = false
    this.controls.minDistance = view.minDistance
    this.controls.maxDistance = view.maxDistance
    this.controls.minPolarAngle = view.minPolar
    this.controls.maxPolarAngle = view.maxPolar
    const azimuth = Math.atan2(view.position[0] - view.target[0], view.position[2] - view.target[2])
    this.controls.minAzimuthAngle = azimuth - view.azimuthRange
    this.controls.maxAzimuthAngle = azimuth + view.azimuthRange
    this.controls.update()
    this.controls.saveState()
    this.homeLimits = { minPolar: view.minPolar, maxPolar: view.maxPolar, minAz: this.controls.minAzimuthAngle,
      maxAz: this.controls.maxAzimuthAngle }
    this.controls.addEventListener('change', this.requestCameraRender)
    // The player grabbing the camera interrupts any flight at once (and safely: the view stays where it is).
    this.controls.addEventListener('start', () => { this.animations.delete('camera') })
    this.homeMinDistance = view.minDistance

    this.observer = new ResizeObserver(() => this.resize())
    this.observer.observe(container)
    this.listen(canvas, 'webglcontextlost', (event: Event) => {
      event.preventDefault()
      this.options.onFailure('The graphics context was lost (the GPU was reset or reclaimed).')
    })
    this.listen(canvas, 'pointerdown', this.onPointerDown)
    this.listen(canvas, 'pointerup', this.onPointerUp)
    this.listen(canvas, 'pointermove', this.onPointerMove)
    this.listen(canvas, 'pointerleave', () => this.setHover(null))
    this.listen(document, 'visibilitychange', () => {
      if (document.hidden) this.cancelFrame()
      else this.requestRender()
    })
    this.resize()
  }

  private listen(target: EventTarget, type: string, handler: (event: any) => void) {
    target.addEventListener(type, handler)
    this.removers.push(() => target.removeEventListener(type, handler))
  }

  // ---- sizing ------------------------------------------------------------------------------------------------
  resize() {
    if (this.disposed) return
    const width = Math.max(1, this.container.clientWidth)
    const height = Math.max(1, this.container.clientHeight)
    this.renderer.setPixelRatio(drawingPixelRatio(this.quality, window.devicePixelRatio, width, height))
    this.renderer.setSize(width, height, false)
    this.camera.aspect = width / height
    // On narrow (portrait) canvases keep the same horizontal view by widening the vertical angle, so a phone
    // sees the whole scene instead of a cropped middle. Capped so it never turns into a fish-eye.
    const base = this.options.camera.fov ?? 45
    const fit = this.options.camera.wideAspect ?? WIDE_ASPECT
    const wide = this.camera.aspect < fit
      ? 2 * Math.atan(Math.tan((base * Math.PI) / 360) * (fit / this.camera.aspect)) * (180 / Math.PI) : base
    this.camera.fov = Math.min(MAX_FOV, wide)
    this.camera.updateProjectionMatrix()
    this.requestRender()
  }

  setQuality(quality: Quality) {
    this.quality = quality
    const preset = QUALITY[quality]
    if (this.renderer.shadowMap.enabled !== preset.shadows) {
      this.renderer.shadowMap.enabled = preset.shadows
      this.scene.traverse((object: any) => { if (object.material) object.material.needsUpdate = true })
    }
    this.scene.traverse((object: any) => {
      if (object.isLight && object.shadow && preset.shadowMapSize) {
        object.shadow.mapSize.set(preset.shadowMapSize, preset.shadowMapSize)
        object.shadow.map?.dispose()
        object.shadow.map = null
      }
    })
    this.resize()
  }

  resetCamera() {
    this.animations.delete('camera')
    this.restoreLimits()
    this.controls.minDistance = this.homeMinDistance
    this.controls.reset()
    this.requestRender()
  }

  private homeMinDistance: number
  /**
   * Fly the camera to a close view (position and look-at point), e.g. into the fridge. A new flight, Reset camera or
   * the player dragging cancels it safely mid-way; reduced motion jumps straight there. Purely local.
   */
  flyTo(position: THREE.Vector3, target: THREE.Vector3, duration = 0.7) {
    if (this.disposed) return
    const fromPos = this.camera.position.clone()
    const fromTarget = this.controls.target.clone()
    this.controls.minDistance = Math.min(this.homeMinDistance, position.distanceTo(target) - 0.05)
    let time = 0
    this.animate('camera', (dt) => {
      time = Math.min(duration, time + dt)
      const k = time / duration
      const eased = k < 0.5 ? 2 * k * k : 1 - (-2 * k + 2) ** 2 / 2
      this.camera.position.lerpVectors(fromPos, position, eased)
      this.controls.target.lerpVectors(fromTarget, target, eased)
      this.controls.update()
      if (time >= duration && this.restoreAfterFlight) { this.restoreAfterFlight = false; this.restoreLimits() }
      return time < duration
    })
  }

  private restoreAfterFlight = false

  /** Fly back to a view saved before a close-up (the walking view), with the normal zoom limit restored. */
  flyBack(position: THREE.Vector3, target: THREE.Vector3, duration = 0.6) {
    this.restoreAfterFlight = this.inspecting
    this.flyTo(position, target, duration)
    this.controls.minDistance = Math.min(this.homeMinDistance, position.distanceTo(target))
  }

  /** Fly back to the starting view (the same safety rules as flyTo). */
  flyHome(duration = 0.6) {
    const goal = this.controls.position0.clone()
    const target = this.controls.target0.clone()
    this.restoreAfterFlight = this.inspecting
    this.flyTo(goal, target, duration)
    this.controls.minDistance = this.homeMinDistance
  }

  /** World point -> CSS pixels inside the stage. `visible` is false behind the camera. */
  project(point: THREE.Vector3) {
    const v = point.clone().project(this.camera)
    const width = this.container.clientWidth
    const height = this.container.clientHeight
    return { x: (v.x + 1) / 2 * width, y: (1 - v.y) / 2 * height, visible: v.z < 1 && v.z > -1 }
  }

  /**
   * The on-screen box (CSS pixels inside the stage) of a flat surface mesh (a PlaneGeometry of width x height):
   * its four corners projected. `visible` is false when any corner is behind the camera or the box is off-stage.
   * Pages align real HTML inputs to it while the player inspects that surface (Decision 129).
   */
  rectOf(mesh: THREE.Object3D, width: number, height: number) {
    mesh.updateWorldMatrix(true, false)
    let left = Infinity; let top = Infinity; let right = -Infinity; let bottom = -Infinity
    let visible = this.visibleInScene(mesh)
    for (const [sx, sy] of [[-1, -1], [1, -1], [1, 1], [-1, 1]] as const) {
      const corner = new THREE.Vector3(sx * width / 2, sy * height / 2, 0).applyMatrix4(mesh.matrixWorld)
      const at = this.project(corner)
      if (!at.visible) visible = false
      left = Math.min(left, at.x); right = Math.max(right, at.x)
      top = Math.min(top, at.y); bottom = Math.max(bottom, at.y)
    }
    const W = this.container.clientWidth
    const H = this.container.clientHeight
    if (right < 0 || bottom < 0 || left > W || top > H) visible = false
    return { left, top, width: right - left, height: bottom - top, visible }
  }

  /**
   * Fly the camera square in front of a flat surface so it fills about `fill` of the view (the inspection view).
   * Interruptible like any flight; reduced motion jumps there.
   */
  inspect(mesh: THREE.Object3D, width: number, height: number, fill = 0.82) {
    mesh.updateWorldMatrix(true, false)
    const centre = new THREE.Vector3().setFromMatrixPosition(mesh.matrixWorld)
    const normal = new THREE.Vector3(0, 0, 1).transformDirection(mesh.matrixWorld).normalize()
    const half = THREE.MathUtils.degToRad(this.camera.fov / 2)
    const byHeight = (height / 2) / Math.tan(half) / fill
    const byWidth = (width / 2) / (Math.tan(half) * Math.max(0.3, this.camera.aspect)) / fill
    const distance = Math.max(byHeight, byWidth, 0.6)
    // A head-on view may lie outside the orbit limits of the overview: open them while inspecting.
    this.controls.minPolarAngle = 0.05
    this.controls.maxPolarAngle = Math.PI * 0.75
    this.controls.minAzimuthAngle = -Infinity
    this.controls.maxAzimuthAngle = Infinity
    this.inspecting = true
    this.restoreAfterFlight = false
    this.flyTo(centre.clone().addScaledVector(normal, distance), centre, 0.6)
  }

  private inspecting = false
  private homeLimits: { minPolar: number, maxPolar: number, minAz: number, maxAz: number } | null = null
  /** Back to the overview's orbit limits (after an inspection). */
  restoreLimits() {
    if (!this.inspecting || !this.homeLimits) return
    this.inspecting = false
    Object.assign(this.controls, { minPolarAngle: this.homeLimits.minPolar, maxPolarAngle: this.homeLimits.maxPolar,
      minAzimuthAngle: this.homeLimits.minAz, maxAzimuthAngle: this.homeLimits.maxAz })
  }

  private spotBox = new THREE.Box3()
  /** The top centre of a pickable thing, in world space (for speech bubbles and anchored cards). */
  anchorOf(kind: string, id: string, lift = 0.15): THREE.Vector3 | null {
    const object = this.pickables.find(o => o.userData.pick?.kind === kind && o.userData.pick?.id === id)
    if (!object || !object.visible) return null
    this.spotBox.setFromObject(object)
    if (this.spotBox.isEmpty()) return object.getWorldPosition(new THREE.Vector3())
    const centre = this.spotBox.getCenter(new THREE.Vector3())
    centre.y = this.spotBox.max.y + lift
    return centre
  }

  /** Every visible pickable as a screen spot: the page draws focusable hotspots there for keyboard players. */
  spots(): ScreenSpot[] {
    const out: ScreenSpot[] = []
    for (const object of this.pickables) {
      const pick = object.userData.pick as PickData | undefined
      if (!pick || !this.visibleInScene(object)) continue
      this.spotBox.setFromObject(object)
      const centre = this.spotBox.isEmpty() ? object.getWorldPosition(new THREE.Vector3()) : this.spotBox.getCenter(new THREE.Vector3())
      const at = this.project(centre)
      out.push({ pick, x: at.x, y: at.y, visible: at.visible })
    }
    return out
  }

  visibleInScene(object: THREE.Object3D) {
    for (let o: THREE.Object3D | null = object; o; o = o.parent) if (!o.visible) return false
    return true
  }

  /**
   * Ease the view a little toward a point of interest (or back to the start with null): the target and the camera
   * move together, so the angle and zoom the player chose stay the same. Purely local. With reduced motion the
   * camera does not move at all (the selection outline is enough).
   */
  lookToward(point: THREE.Vector3 | null, weight = 0.35) {
    if (this.reducedMotion || this.disposed) return
    const home = this.controls.target0
    const goal = point ? home.clone().lerp(point, weight) : home.clone()
    const from = this.controls.target.clone()
    if (from.distanceTo(goal) < 0.01) return
    let time = 0
    const DURATION = 0.45
    this.animate('camera', (dt) => {
      time = Math.min(DURATION, time + dt)
      const k = time / DURATION
      const eased = k < 0.5 ? 2 * k * k : 1 - (-2 * k + 2) ** 2 / 2
      const next = from.clone().lerp(goal, eased)
      this.camera.position.add(next.clone().sub(this.controls.target))
      this.controls.target.copy(next)
      this.controls.update()
      return time < DURATION
    })
  }

  // ---- the scheduler: one loop, on demand ----------------------------------------------------------------------
  // The lights never move, so a camera move cannot change a shadow: the shadow map is redrawn only after the
  // scene itself changed (requestRender) or while an animation runs, not while the player orbits or zooms.
  private shadowsDirty = true
  requestRender = () => {
    this.shadowsDirty = true
    this.requestCameraRender()
  }

  private requestCameraRender = () => {
    if (this.disposed || this.frame || (typeof document !== 'undefined' && document.hidden)) return
    this.frame = requestAnimationFrame(this.tick)
  }

  private cancelFrame() {
    if (this.frame) cancelAnimationFrame(this.frame)
    this.frame = 0
  }

  /** Run step(dt) each frame until it returns false. Reduced motion runs it once with a huge dt (jump to end). */
  animate(key: string, step: (dt: number) => boolean) {
    if (this.reducedMotion) {
      step(1e6)
      this.requestRender()
      return
    }
    this.animations.set(key, step)
    this.requestRender()
  }

  /**
   * Run step(dt) every frame until it returns false, EVEN with reduced motion. Only for things the player drives
   * frame by frame (walking): animate() would run them once with a huge dt, which is why walking could never work
   * on top of it. dt is the scheduler's (at most 0.1 s; a returning tab restarts at 1/60 s).
   */
  loop(key: string, step: (dt: number) => boolean) {
    if (this.disposed) return
    this.animations.set(key, step)
    this.requestRender()
  }

  /** Stop a camera flight where it is (the player started walking): the follow camera takes over from here. */
  cancelFlight() {
    this.animations.delete('camera')
  }

  /** Stop one running animation (its object keeps the pose it reached). */
  stopAnimation(key: string) {
    this.animations.delete(key)
    this.requestRender()
  }

  private tick = (now: number) => {
    this.frame = 0
    if (this.disposed) return
    const dt = this.last ? Math.min(0.1, (now - this.last) / 1000) : 1 / 60
    this.last = now
    for (const [key, step] of this.animations) {
      if (!step(dt)) this.animations.delete(key)
    }
    if (this.shadowsDirty || this.animations.size) {
      this.renderer.shadowMap.needsUpdate = true
      this.shadowsDirty = false
    }
    this.renderer.render(this.scene, this.camera)
    this.stats.frames += 1
    try { this.options.onRender?.() } catch { /* an overlay must never stop the loop */ }
    if (this.animations.size) this.requestRender()
    else this.last = 0
  }

  // ---- picking -----------------------------------------------------------------------------------------------
  makePickable(object: THREE.Object3D, data: PickData) {
    object.userData.pick = data
    if (!this.pickables.includes(object)) this.pickables.push(object)
  }

  removePickable(object: THREE.Object3D) {
    const index = this.pickables.indexOf(object)
    if (index >= 0) this.pickables.splice(index, 1)
  }

  private pickAt(clientX: number, clientY: number): PickData | null {
    const box = this.canvas.getBoundingClientRect()
    if (!box.width || !box.height) return null
    this.pointer.set(((clientX - box.left) / box.width) * 2 - 1, -((clientY - box.top) / box.height) * 2 + 1)
    this.raycaster.setFromCamera(this.pointer, this.camera)
    for (const hit of this.raycaster.intersectObjects(this.pickables, true)) {
      let object: THREE.Object3D | null = hit.object
      while (object && !object.userData.pick) object = object.parent
      if (object?.visible && object.userData.pick) return object.userData.pick as PickData
    }
    return null
  }

  private onPointerDown = (event: PointerEvent) => {
    this.down = { x: event.clientX, y: event.clientY, t: performance.now(), id: event.pointerId }
  }

  private onPointerUp = (event: PointerEvent) => {
    const down = this.down
    this.down = null
    if (!down || down.id !== event.pointerId || event.button > 0) return
    const moved = Math.hypot(event.clientX - down.x, event.clientY - down.y)
    if (moved > CLICK_SLOP_PX || performance.now() - down.t > CLICK_MAX_MS) return // that was a camera drag
    const pick = this.pickAt(event.clientX, event.clientY)
    if (pick && !pick.disabled) this.options.onPick(pick)
  }

  private onPointerMove = (event: PointerEvent) => {
    if (event.pointerType !== 'mouse' || this.down) return
    this.setHover(this.pickAt(event.clientX, event.clientY))
  }

  private setHover(pick: PickData | null) {
    const same = pick?.kind === this.hovered?.kind && pick?.id === this.hovered?.id
    if (same) return
    this.hovered = pick
    this.canvas.style.cursor = pick ? (pick.disabled ? 'not-allowed' : 'pointer') : 'grab'
    this.options.onHover?.(pick)
  }

  // ---- the end -----------------------------------------------------------------------------------------------
  dispose() {
    if (this.disposed) return
    this.disposed = true
    this.cancelFrame()
    this.animations.clear()
    this.observer.disconnect()
    for (const remove of this.removers) remove()
    this.removers = []
    this.controls.removeEventListener('change', this.requestCameraRender)
    this.controls.dispose()
    this.pickables.length = 0
    this.scene.traverse((object: any) => {
      if (object.isLight && object.shadow?.map) object.shadow.map.dispose()
    })
    this.tracker.dispose()
    this.scene.clear()
    this.renderer.dispose()
    this.renderer.forceContextLoss()
  }

  get isDisposed() { return this.disposed }

  /** The current quality level (scenes size their textures by it). */
  get qualityLevel() { return this.quality }

  /**
   * Shadow budget: flat things (floors, rugs, papers) and small props add a draw call each to the shadow pass but
   * cast no shadow anyone can see, so only walls, furniture and figures keep casting. Called once after a scene
   * is built; objects added later keep their own setting.
   */
  trimShadowCasters() {
    let trimmed = 0
    this.scene.updateMatrixWorld(true)
    this.scene.traverse((object: any) => {
      if (object.isMesh && object.castShadow && !castsUsefulShadow(object)) {
        object.castShadow = false
        trimmed += 1
      }
    })
    return trimmed
  }

  private vertexMaterials = new Map<string, THREE.MeshStandardMaterial>()
  private vertexColourMaterial(roughness: number, metalness: number) {
    const key = `${roughness}:${metalness}`
    if (!this.vertexMaterials.has(key)) {
      this.vertexMaterials.set(key, this.tracker.track(new THREE.MeshStandardMaterial({ vertexColors: true, roughness, metalness })))
    }
    return this.vertexMaterials.get(key)!
  }

  /**
   * Draw-call budget for detailed props: every plain mesh under `group` (not in `keep`, not animated, not
   * instanced) is baked into one mesh per material, so a figure or a furnished room costs a handful of draw calls
   * instead of dozens. Picking still works: the merged meshes stay children of `group`, whose pick data the
   * raycast finds by walking up. Call it once, after the group is built and positioned.
   */
  mergeStatic(group: THREE.Object3D, keep: THREE.Object3D[] = []) {
    group.updateMatrixWorld(true)
    const inverse = new THREE.Matrix4().copy(group.matrixWorld).invert()
    const skip = new Set(keep)
    const buckets = new Map<string, { material: THREE.Material, cast: boolean, receive: boolean,
      parts: THREE.BufferGeometry[], meshes: THREE.Mesh[] }>()
    const walk = (node: THREE.Object3D) => {
      for (const child of [...node.children] as any[]) {
        if (skip.has(child)) continue
        if (child.isMesh && !child.isInstancedMesh && !Array.isArray(child.material) && !child.children.length
          && !child.userData.live && !child.userData.pick) {
          const cast = child.castShadow && castsUsefulShadow(child)
          const material = child.material as THREE.MeshStandardMaterial
          // Plain coloured materials (no glow, map or transparency) share one vertex-coloured material, so a whole
          // group of differently coloured parts becomes a single draw call.
          const plain = material.isMeshStandardMaterial && !material.map && !material.transparent && !material.vertexColors
            && material.emissive.getHex() === 0
          const shared = plain ? this.vertexColourMaterial(material.roughness, material.metalness) : material
          const key = `${shared.uuid}:${cast}:${child.receiveShadow}`
          if (!buckets.has(key)) buckets.set(key, { material: shared, cast, receive: child.receiveShadow, parts: [], meshes: [] })
          const geometry = child.geometry.clone()
          geometry.applyMatrix4(new THREE.Matrix4().multiplyMatrices(inverse, child.matrixWorld))
          for (const name of Object.keys(geometry.attributes)) {
            if (!['position', 'normal', 'uv'].includes(name)) geometry.deleteAttribute(name)
          }
          if (plain) {
            const count = geometry.attributes.position!.count
            const colours = new Float32Array(count * 3)
            for (let i = 0; i < count; i += 1) colours.set([material.color.r, material.color.g, material.color.b], i * 3)
            geometry.setAttribute('color', new THREE.BufferAttribute(colours, 3))
          }
          buckets.get(key)!.parts.push(geometry)
          buckets.get(key)!.meshes.push(child)
        } else if (!child.isLight) {
          walk(child)
        }
      }
    }
    walk(group)
    for (const bucket of buckets.values()) {
      if (bucket.parts.length < 2 && !(bucket.material as any).vertexColors) { bucket.parts.forEach(part => part.dispose()); continue }
      const mixed = bucket.parts.some(part => part.index) && bucket.parts.some(part => !part.index)
      const parts = mixed ? bucket.parts.map(part => part.index ? part.toNonIndexed() : part) : bucket.parts
      const merged = mergeGeometries(parts, false)
      bucket.parts.forEach(part => part.dispose())
      if (mixed) parts.forEach(part => part.dispose())
      if (!merged) continue
      const mesh = new THREE.Mesh(this.tracker.track(merged), bucket.material)
      mesh.castShadow = bucket.cast
      mesh.receiveShadow = bucket.receive
      group.add(mesh)
      for (const old of bucket.meshes) old.removeFromParent()
    }
  }

  // ---- measurement (test hook ?gfx=bench only; docs/3D_PERFORMANCE.md) --------------------------------------------
  /** Renderer counters after one render: draw calls, triangles, live GPU objects, drawing-buffer size, GPU name. */
  measure() {
    this.renderer.shadowMap.needsUpdate = true
    this.renderer.render(this.scene, this.camera)
    const withShadowPass = this.renderer.info.render.calls
    this.renderer.render(this.scene, this.camera) // what a camera move costs: no shadow pass
    const gl = this.renderer.getContext()
    const debug = gl.getExtension('WEBGL_debug_renderer_info')
    const info = this.renderer.info
    return {
      calls: info.render.calls, callsWithShadowPass: withShadowPass, triangles: info.render.triangles, geometries: info.memory.geometries,
      textures: info.memory.textures, programs: info.programs?.length ?? 0,
      buffer: [gl.drawingBufferWidth, gl.drawingBufferHeight], pixelRatio: this.renderer.getPixelRatio(),
      shadows: this.renderer.shadowMap.enabled, quality: this.quality,
      gpu: debug ? gl.getParameter(debug.UNMASKED_RENDERER_WEBGL) : 'unknown',
    }
  }

  /** Render every frame for `seconds` (the scene is otherwise on demand) and report frame-time statistics. */
  bench(seconds = 20, shadowPassEveryFrame = false): Promise<{ frames: number, medianMs: number, p95Ms: number, fps: number }> {
    return new Promise((resolve) => {
      const times: number[] = []
      let previous = 0
      const end = performance.now() + seconds * 1000
      const step = (now: number) => {
        if (this.disposed) return resolve({ frames: times.length, medianMs: 0, p95Ms: 0, fps: 0 })
        if (previous) times.push(now - previous)
        previous = now
        this.controls.update()
        if (shadowPassEveryFrame) this.renderer.shadowMap.needsUpdate = true // worst case: content animating
        this.renderer.render(this.scene, this.camera)
        if (now < end) { requestAnimationFrame(step); return }
        const sorted = [...times].sort((a, b) => a - b)
        const at = (q: number) => sorted[Math.min(sorted.length - 1, Math.floor(q * sorted.length))] ?? 0
        const round = (v: number) => Math.round(v * 100) / 100
        resolve({ frames: times.length, medianMs: round(at(0.5)), p95Ms: round(at(0.95)), fps: round(1000 / (at(0.5) || 1)) })
      }
      requestAnimationFrame(step)
    })
  }
}
