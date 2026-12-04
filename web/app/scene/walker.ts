// One reusable third-person movement controller (Mansion detective, kitchen chef). Client only, purely local: it
// moves a visible character and the camera, and NEVER sends a request; interacting (E) goes through the page's
// existing pick handler, exactly like a click.
//
// - Camera-relative WASD: W walks away from the camera, A/D strafe, S comes back. Diagonals are normalised, so
//   they are never faster than straight lines; speed is units per second times dt (clamped to 50 ms per frame, so
//   a slow frame or a returning tab cannot teleport anyone).
// - Collisions: the character is a circle on the floor. It stays inside the walkable bounds and outside every
//   solid box (walls, furniture, counters) and solid circle (people). A blocked move slides along the obstacle.
// - Spawn: the requested point, or the nearest free point around it.
// - Animation: legs and arms swing with the distance walked (so speed and stride match), a small body bob, a turn
//   toward the walking direction, and a short settle back to the idle stance when the keys are released.
// - Camera: the look-at point follows the character smoothly (rigidly with reduced motion), moving the camera by the
//   same amount, so the angle and zoom the player chose stay; orbit and zoom limits still apply.
import * as THREE from 'three'
import type { PickData, SceneEngine } from './engine'

export type Direction = 'forward' | 'back' | 'left' | 'right'

/** The parts of a character the controller moves. Limbs pivot at the hip/shoulder (rotation.x). */
export interface Rig {
  root: THREE.Object3D
  body?: THREE.Object3D
  legL?: THREE.Object3D, legR?: THREE.Object3D, armL?: THREE.Object3D, armR?: THREE.Object3D
}

export interface WalkOptions {
  spawn: [number, number]
  facing?: number
  speed?: number
  radius?: number
  bounds: { minX: number, maxX: number, minZ: number, maxZ: number }
  /** Solid boxes in world space (only x/z matter). */
  solids: THREE.Box3[]
  /** Solid circles (people standing about). */
  circles?: { x: number, z: number, r: number }[]
  /** How close (edge distance) something must be for E. */
  reach?: number
  /** Which pick kinds E may use, and an extra distance per kind (so a specific thing beats the room around it). */
  kinds: Record<string, number>
  /** Height of the camera's look-at point above the floor while following. */
  eye?: number
}

const MAX_DT = 0.05
const tmpBox = new THREE.Box3()
const forward = new THREE.Vector3()
const right = new THREE.Vector3()
const move = new THREE.Vector3()
const UP = new THREE.Vector3(0, 1, 0)

export class Walker {
  readonly held = new Set<Direction>()
  near: PickData | null = null
  moving = false
  onStep?: () => void
  onNear?: (pick: PickData | null) => void
  onStart?: () => void
  private enabled = true
  private phase = 0
  private blend = 0 // 0 idle .. 1 walking (stride amplitude)
  private running = false
  private boxes = new Map<THREE.Object3D, THREE.Box3>()
  private readonly speed: number
  private readonly radius: number

  constructor(private engine: SceneEngine, readonly rig: Rig, private options: WalkOptions) {
    this.speed = options.speed ?? 2.6
    this.radius = options.radius ?? 0.3
    const [x, z] = this.freeSpotNear(options.spawn[0], options.spawn[1])
    rig.root.position.set(x, 0, z)
    rig.root.rotation.y = options.facing ?? 0
    this.updateNear()
  }

  get position() { return this.rig.root.position }

  // ---- input ---------------------------------------------------------------------------------------------------
  press(direction: Direction) {
    if (!this.enabled || this.held.has(direction)) return
    this.held.add(direction)
    this.start()
  }

  release(direction: Direction) {
    this.held.delete(direction)
  }

  /** Blur, tab hidden, a dialog opening, a scene change: stop at once (the character settles into idle). */
  releaseAll() {
    if (!this.held.size) return
    this.held.clear()
    this.start() // runs the short settle to idle
  }

  setEnabled(on: boolean) {
    if (on === this.enabled) return
    this.enabled = on
    if (!on) this.releaseAll()
    this.updateNear()
  }

  get isEnabled() { return this.enabled }

  private start() {
    if (this.running) return
    this.running = true
    this.engine.loop('walker', this.step)
  }

  // ---- the frame step ------------------------------------------------------------------------------------------
  private step = (rawDt: number): boolean => {
    const dt = Math.min(MAX_DT, Math.max(0, rawDt))
    const ix = (this.held.has('right') ? 1 : 0) - (this.held.has('left') ? 1 : 0)
    const iz = (this.held.has('forward') ? 1 : 0) - (this.held.has('back') ? 1 : 0)
    const wants = this.enabled && (ix !== 0 || iz !== 0)
    let walked = 0

    if (wants) {
      if (!this.moving) {
        this.moving = true
        this.engine.cancelFlight() // the follow camera takes over from a camera flight
        this.onStart?.()
      }
      const camera = this.engine.camera
      forward.copy(this.engine.controls.target).sub(camera.position).setY(0)
      if (forward.lengthSq() < 1e-6) forward.set(0, 0, -1)
      forward.normalize()
      right.crossVectors(forward, UP).normalize()
      move.set(0, 0, 0).addScaledVector(forward, iz).addScaledVector(right, ix)
      if (move.lengthSq() > 0) {
        move.normalize() // diagonals are not faster
        const before = this.position.clone()
        this.slide(move.x * this.speed * dt, move.z * this.speed * dt)
        walked = before.distanceTo(this.position)
        // Turn toward where we are going (the shortest way round), quickly but not instantly.
        const goal = Math.atan2(move.x, move.z)
        let diff = goal - this.rig.root.rotation.y
        diff = Math.atan2(Math.sin(diff), Math.cos(diff))
        this.rig.root.rotation.y += diff * Math.min(1, dt * 12)
      }
    } else {
      this.moving = false
    }

    // Stride: legs and arms swing with the distance walked; the swing fades in and out (idle <-> walk).
    this.blend = wants ? Math.min(1, this.blend + dt * 6) : Math.max(0, this.blend - dt * 7)
    const previous = Math.sin(this.phase)
    this.phase += walked * 4.2
    const swing = Math.sin(this.phase) * (this.engine.reducedMotion ? 0.3 : 0.6) * this.blend
    const { legL, legR, armL, armR, body } = this.rig
    if (legL) legL.rotation.x = swing
    if (legR) legR.rotation.x = -swing
    if (armL) armL.rotation.x = -swing * 0.8
    if (armR) armR.rotation.x = swing * 0.8
    if (body) body.position.y = this.engine.reducedMotion ? 0 : Math.abs(Math.sin(this.phase)) * 0.035 * this.blend
    if (walked > 0 && Math.sign(previous) !== Math.sign(Math.sin(this.phase))) this.onStep?.() // a foot lands

    if (walked > 0) {
      this.follow(dt)
      this.updateNear()
    }
    const busy = wants || this.blend > 0
    if (!busy) {
      this.running = false
      this.phase = 0
    }
    return busy
  }

  /** Move by (dx, dz), sliding along whatever blocks the way. */
  private slide(dx: number, dz: number) {
    const p = this.position
    if (!this.free(p.x, p.z)) {
      // Already touching too closely (a corner, rounding): ease out a little instead of freezing in place.
      const out = this.contactNormal(p.x, p.z)
      if (out) { p.x += out.x * 0.02; p.z += out.z * 0.02 }
    }
    if (this.free(p.x + dx, p.z + dz)) { p.x += dx; p.z += dz; return }
    if (dx && this.free(p.x + dx, p.z)) { p.x += dx; return }
    if (dz && this.free(p.x, p.z + dz)) { p.z += dz; return }
    // Round obstacles (people) and corners: slide along the surface we touch, i.e. drop the part of the move that
    // points into it. Never a jump: the result is never longer than this frame's step.
    const normal = this.contactNormal(p.x + dx, p.z + dz)
    if (normal) {
      const into = dx * normal.x + dz * normal.z
      if (into < 0) {
        const sx = dx - into * normal.x
        const sz = dz - into * normal.z
        if (this.free(p.x + sx, p.z + sz)) { p.x += sx; p.z += sz }
      }
    }
  }

  /** The direction pushing out of the deepest obstacle at (x, z) (null when nothing overlaps there). */
  private contactNormal(x: number, z: number) {
    const r = this.radius
    let best: { x: number, z: number } | null = null
    let deepest = 0
    const consider = (px: number, pz: number, reach: number) => {
      const ox = x - px
      const oz = z - pz
      const d = Math.hypot(ox, oz)
      const depth = reach - d
      if (depth > deepest && d > 1e-6) { deepest = depth; best = { x: ox / d, z: oz / d } }
    }
    for (const box of this.options.solids) {
      consider(Math.max(box.min.x, Math.min(x, box.max.x)), Math.max(box.min.z, Math.min(z, box.max.z)), r)
    }
    for (const c of this.options.circles ?? []) consider(c.x, c.z, c.r + r)
    const b = this.options.bounds
    for (const [depth, nx, nz] of [[b.minX + r - x, 1, 0], [x - (b.maxX - r), -1, 0], [b.minZ + r - z, 0, 1], [z - (b.maxZ - r), 0, -1]] as const) {
      if (depth > deepest) { deepest = depth; best = { x: nx, z: nz } }
    }
    return best as { x: number, z: number } | null
  }

  /** Is a circle of the character's radius at (x, z) on the floor and clear of every solid? */
  free(x: number, z: number) {
    const r = this.radius
    const b = this.options.bounds
    if (x < b.minX + r || x > b.maxX - r || z < b.minZ + r || z > b.maxZ - r) return false
    for (const box of this.options.solids) {
      const cx = Math.max(box.min.x, Math.min(x, box.max.x))
      const cz = Math.max(box.min.z, Math.min(z, box.max.z))
      if ((x - cx) ** 2 + (z - cz) ** 2 < r * r) return false
    }
    for (const c of this.options.circles ?? []) {
      if ((x - c.x) ** 2 + (z - c.z) ** 2 < (c.r + r) ** 2) return false
    }
    return true
  }

  /** The requested spawn, or the nearest free point on growing rings around it. */
  private freeSpotNear(x: number, z: number): [number, number] {
    if (this.free(x, z)) return [x, z]
    for (let ring = 1; ring <= 30; ring += 1) {
      const radius = ring * 0.2
      for (let k = 0; k < 16; k += 1) {
        const a = (k / 16) * Math.PI * 2
        const px = x + Math.cos(a) * radius
        const pz = z + Math.sin(a) * radius
        if (this.free(px, pz)) return [px, pz]
      }
    }
    return [x, z]
  }

  /** Smooth, bounded follow: move the look-at point toward the character and the camera by the same amount. */
  private follow(dt: number) {
    const controls = this.engine.controls
    const goal = new THREE.Vector3(this.position.x, this.options.eye ?? 1.0, this.position.z)
    const k = this.engine.reducedMotion ? 1 : 1 - Math.exp(-dt * 6)
    const next = controls.target.clone().lerp(goal, k)
    const delta = next.sub(controls.target)
    this.engine.camera.position.add(delta)
    controls.target.add(delta)
    if (this.engine.camera.position.y < 2.2) this.engine.camera.position.y = 2.2 // never under the floor or a counter
    controls.update()
  }

  // ---- what E would use -----------------------------------------------------------------------------------------
  /** The nearest usable pickable within reach (edge distance on the floor plus the kind's handicap). */
  updateNear() {
    let best: PickData | null = null
    let bestScore = Infinity
    if (this.enabled) {
      const reach = this.options.reach ?? 1.2
      const { x, z } = this.position
      for (const object of this.engine.pickables) {
        const pick = object.userData.pick as PickData | undefined
        if (!pick || !(pick.kind in this.options.kinds) || !this.engine.visibleInScene(object)) continue
        let box = this.boxes.get(object)
        if (!box) {
          box = tmpBox.setFromObject(object).clone()
          this.boxes.set(object, box)
        }
        const cx = Math.max(box.min.x, Math.min(x, box.max.x))
        const cz = Math.max(box.min.z, Math.min(z, box.max.z))
        const distance = Math.hypot(x - cx, z - cz)
        if (distance > reach) continue
        const score = distance + this.options.kinds[pick.kind]!
        if (score < bestScore) { bestScore = score; best = pick }
      }
    }
    const changed = best?.kind !== this.near?.kind || best?.id !== this.near?.id
    this.near = best
    if (changed) this.onNear?.(best)
  }

  /** Pickables moved or appeared (a new state): measure them again next time. */
  forgetBoxes() {
    this.boxes.clear()
    this.updateNear()
  }

  dispose() {
    this.held.clear()
    this.engine.stopAnimation('walker')
    this.onStep = this.onNear = this.onStart = undefined
  }
}

/**
 * Solid boxes for collisions from finished geometry: every mesh under `group` that stands in the way of a walking
 * person (reaches from below knee height to above the hip) becomes one world-space box. Flat floors and rugs, wall
 * pictures and shelves high up are left out. Call it BEFORE mergeStatic (which bakes many meshes into one).
 */
export function solidsOf(group: THREE.Object3D, into: THREE.Box3[], minFootprint = 0.12) {
  group.updateMatrixWorld(true)
  group.traverse((object: any) => {
    if (!object.isMesh || !object.visible) return
    const box = new THREE.Box3().setFromObject(object)
    if (box.isEmpty() || box.min.y > 0.9 || box.max.y < 0.35) return
    if (box.max.x - box.min.x < minFootprint && box.max.z - box.min.z < minFootprint) return
    into.push(box)
  })
  return into
}
