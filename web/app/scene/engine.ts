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
}

export class GraphicsUnavailable extends Error {}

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
const MAX_FOV = 80
const CLICK_MAX_MS = 700

export class SceneEngine {
  readonly scene = new THREE.Scene()
  readonly camera: THREE.PerspectiveCamera
  readonly renderer: THREE.WebGLRenderer
  readonly controls: OrbitControls
  readonly tracker = new Tracker()
  readonly pickables: THREE.Object3D[] = []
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
    this.controls.addEventListener('change', this.requestCameraRender)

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
    this.controls.reset()
    this.requestRender()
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

  /**
   * Shadow budget: flat things (floors, rugs, papers) and small props add a draw call each to the shadow pass but
   * cast no shadow anyone can see, so only walls, furniture and figures keep casting. Called once after a scene
   * is built; objects added later keep their own setting.
   */
  trimShadowCasters(minSize = 0.3, minHeight = 0.06) {
    const box = new THREE.Box3()
    const size = new THREE.Vector3()
    let trimmed = 0
    this.scene.updateMatrixWorld(true)
    this.scene.traverse((object: any) => {
      if (!object.isMesh || !object.castShadow) return
      box.setFromObject(object).getSize(size)
      if (Math.max(size.x, size.y, size.z) < minSize || size.y < minHeight) {
        object.castShadow = false
        trimmed += 1
      }
    })
    return trimmed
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
