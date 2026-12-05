<script setup lang="ts">
// Hosts one game's 3D scene. Client only (.client.vue) and loaded lazily, so three.js is downloaded only when a
// game page actually shows 3D. It owns nothing about the game: it receives public state and the local selection,
// and emits the player's intentions (pick). Unmounting it frees every GPU resource; the game controller, its
// pending request and the form state live in the page and are untouched.
//
// Implemented once for every game:
// - picking: a click/tap on a pickable thing emits `pick` (the engine's raycast);
// - hotspots: every visible pickable also gets a focusable button at its place on screen, so keyboard and
//   screen-reader players can do everything a mouse can (Tab to it, Enter to pick it);
// - anchored overlays: the page's #overlay slot receives `at(kind, id)`, the on-screen point above that thing,
//   clamped inside the stage, refreshed after every drawn frame (camera move, resize, animation);
// - camera flights (flyTo a thing, flyHome) that the player can interrupt;
// - walking (scenes with a `walker`): W/A/S/D move the character relative to the camera, E uses the highlighted
//   thing nearby exactly like a click (once per press). Keys typed into a field are left to the field; movement
//   pauses while the page says so (`walk` false: dialogs, close-ups) and stops on key release, blur or a hidden
//   tab. Walking is local: it never sends a request.
//
// Failure handling: no WebGL 2, a renderer error, a lost context, or a scene that takes longer than
// INIT_TIMEOUT_MS to start all emit 'failed'; the game shell then shows the reason and a Retry button.
// Test hooks: ?gfx=fail makes the start fail, ?gfx=stall makes it never finish (to exercise the timeout),
// ?gfx=bench exposes the engine's measure()/bench() for performance samples.
import type { PickData, SceneEngine, ScreenSpot } from '~/scene/engine'
import type { SceneInstance, SceneModule } from '~/scene/types'
import type { Quality } from '~/utils/graphics'
import type { Direction } from '~/scene/walker'

const props = defineProps<{ game: 'mystery' | 'kitchen' | 'quiz', state: any, focus?: any, quality: Quality,
  reducedMotion: boolean, label: string, hint?: string, walk?: boolean }>()
const emit = defineEmits<{ pick: [pick: PickData], hover: [pick: PickData | null], ready: [], failed: [reason: string],
  walk: [], pages: [pages: Record<string, number>] }>()

const INIT_TIMEOUT_MS = 10000
const LOADERS: Record<string, () => Promise<{ default: SceneModule }>> = {
  mystery: () => import('~/scene/mystery'),
  kitchen: () => import('~/scene/kitchen'),
  quiz: () => import('~/scene/quiz'),
}

const box = ref<HTMLElement | null>(null)
const canvas = ref<HTMLCanvasElement | null>(null)
const status = ref<'loading' | 'ready' | 'failed'>('loading')
const frameTick = ref(0) // bumped after drawn frames: anchored overlays re-read their position
const spots = shallowRef<ScreenSpot[]>([])
let engine: SceneEngine | null = null
let instance: SceneInstance | null = null
let alive = true
let pendingTick = false
const route = useRoute()
const { play } = useArcadeAudio()
const canWalk = ref(false)
const near = shallowRef<PickData | null>(null)
const notice = ref('')
let noticeTimer: ReturnType<typeof setTimeout> | undefined

function fail(reason: string) {
  if (!alive || status.value === 'failed') return
  status.value = 'failed'
  teardown()
  emit('failed', reason)
}

function teardown() {
  if ((window as any).__arcadeBench === engine) { delete (window as any).__arcadeBench; delete (window as any).__arcadeWalker }
  instance?.walker?.dispose()
  canWalk.value = false
  try { instance?.dispose() } catch { /* ignore */ }
  instance = null
  engine?.dispose()
  engine = null
}

// Overlays follow the picture, at most once per animation frame (the engine already renders on demand).
function onRender() {
  if (pendingTick) return
  pendingTick = true
  queueMicrotask(() => {
    pendingTick = false
    if (!engine || engine.isDisposed) return
    frameTick.value += 1
    spots.value = engine.spots()
  })
}

async function start() {
  const hook = route.query.gfx
  const loading = (async () => {
    if (hook === 'stall') await new Promise(() => {})
    if (hook === 'fail') throw new Error('Simulated graphics failure (?gfx=fail).')
    const [{ SceneEngine, GraphicsUnavailable }, module] = await Promise.all([import('~/scene/engine'), LOADERS[props.game]!()])
    return { SceneEngine, GraphicsUnavailable, scene: module.default }
  })()
  let timer: ReturnType<typeof setTimeout> | undefined
  const timeout = new Promise<never>((_, reject) => {
    timer = setTimeout(() => reject(new Error('The 3D scene took too long to start.')), INIT_TIMEOUT_MS)
  })
  try {
    const { SceneEngine, scene } = await Promise.race([loading, timeout])
    if (!alive || !canvas.value || !box.value) return // left the page while loading
    engine = new SceneEngine(canvas.value, box.value, {
      quality: props.quality, reducedMotion: props.reducedMotion, camera: scene.camera, background: scene.background,
      onPick: pick => emit('pick', pick), onHover: pick => emit('hover', pick), onFailure: fail, onRender,
    })
    instance = scene.create(engine, props.state, props.focus)
    paint()
    engine.trimShadowCasters()
    const walker = instance.walker
    if (walker) {
      walker.onStep = () => play('step')
      walker.onNear = (pick) => { near.value = pick; emit('hover', pick) }
      walker.onStart = () => { saved = null; engine?.restoreLimits(); emit('walk') } // the follow camera takes over
      walker.setEnabled(props.walk !== false)
      near.value = walker.near
      canWalk.value = true
    }
    // ?gfx=bench exposes only renderer measurements (no game data) for docs/3D_PERFORMANCE.md.
    if (hook === 'bench') {
      const bench = window as any
      bench.__arcadeBench = engine
      bench.__arcadeWalker = instance.walker ?? null // position/near only, for movement checks
    }
    status.value = 'ready'
    emit('ready')
  } catch (error: any) {
    fail(error?.message || 'The 3D view could not start.')
  } finally {
    clearTimeout(timer)
  }
}

// ---- walking: WASD + E (only for scenes with a walker) ----
const KEYS: Record<string, Direction> = { KeyW: 'forward', KeyS: 'back', KeyA: 'left', KeyD: 'right' }
let lastUse = 0
function typing(target: EventTarget | null) {
  const el = target as HTMLElement | null
  return !!el?.closest?.('input, textarea, select, [contenteditable="true"], [contenteditable=""]')
}
function say(text: string) {
  notice.value = text
  clearTimeout(noticeTimer)
  noticeTimer = setTimeout(() => { notice.value = '' }, 1800)
}
function interact() {
  const walker = instance?.walker
  if (!walker || props.walk === false) return
  const now = performance.now()
  if (now - lastUse < 350) return // rapid presses use a thing once
  lastUse = now
  const pick = walker.near
  if (!pick) { say('Nothing to use here: walk up to someone or something'); play('nope'); return }
  if (pick.disabled) { say('Not available right now'); play('nope'); return }
  emit('pick', pick)
}
function onKeyDown(event: KeyboardEvent) {
  const walker = instance?.walker
  if (!walker || status.value !== 'ready' || event.ctrlKey || event.metaKey || event.altKey || typing(event.target)) return
  const direction = KEYS[event.code]
  if (direction) {
    event.preventDefault()
    if (props.walk === false) { if (!event.repeat) say('Close the card first, then walk on'); return }
    walker.press(direction)
  } else if (event.code === 'KeyE') {
    event.preventDefault()
    if (!event.repeat) interact()
  }
}
function onKeyUp(event: KeyboardEvent) {
  const direction = KEYS[event.code]
  if (direction) instance?.walker?.release(direction) // always, even if the key went up inside a field
}
function stopWalking() { instance?.walker?.releaseAll() }
// Typing suspends walking: a key held when focus moves into a field is released at once (Decision 129).
function onFocusIn(event: FocusEvent) { if (typing(event.target)) stopWalking() }
function onVisibility() { if (document.hidden) stopWalking() }
watch(() => props.walk, (on) => instance?.walker?.setEnabled(on !== false))

onMounted(() => {
  start()
  window.addEventListener('keydown', onKeyDown)
  window.addEventListener('keyup', onKeyUp)
  window.addEventListener('blur', stopWalking)
  window.addEventListener('focusin', onFocusIn)
  document.addEventListener('visibilitychange', onVisibility)
})
onBeforeUnmount(() => {
  alive = false
  window.removeEventListener('keydown', onKeyDown)
  window.removeEventListener('keyup', onKeyUp)
  window.removeEventListener('blur', stopWalking)
  window.removeEventListener('focusin', onFocusIn)
  document.removeEventListener('visibilitychange', onVisibility)
  clearTimeout(noticeTimer)
  teardown()
})

// The page's text for each in-world surface (focus.surfaces[id]); a surface redraws only when its text changes.
const lastPages: Record<string, number> = {}
function paint() {
  if (!engine) return
  let changed = false
  for (const [id, surface] of engine.surfaces) {
    const pages = surface.set(props.focus?.surfaces?.[id] ?? null)
    if (lastPages[id] !== pages) { lastPages[id] = pages; changed = true }
  }
  if (changed) emit('pages', { ...lastPages })
}

watch(() => [props.state, props.focus], () => {
  if (instance && engine && !engine.isDisposed) {
    instance.update(props.state, props.focus)
    paint()
    instance.walker?.forgetBoxes() // things may have appeared, moved or been locked
    engine.requestRender()
  }
}, { deep: true })
watch(() => props.quality, quality => engine?.setQuality(quality))
watch(() => props.reducedMotion, (value) => { if (engine) engine.reducedMotion = value })

/**
 * Where to put an overlay for a thing in the scene: the point just above it, kept inside the stage so a bubble
 * never leaves the viewport. `below` is true when there is no room above (the card then opens downwards).
 */
function at(kind: string, id: string, lift = 0.15, place: 'auto' | 'above' | 'below' = 'auto') {
  void frameTick.value // re-evaluate after every drawn frame
  const width = box.value?.clientWidth ?? 0
  const height = box.value?.clientHeight ?? 0
  const point = engine?.anchorOf(kind, id, lift)
  if (!engine || !point || !width) return { shown: false, x: width / 2, y: height / 2, below: false, style: {} }
  const p = engine.project(point)
  const half = Math.min(170, width / 2 - 8)
  const x = Math.min(width - half - 8, Math.max(half + 8, p.x))
  const below = place === 'below' || (place === 'auto' && p.y < 150)
  const y = Math.min(height - 12, Math.max(12, p.y))
  return { shown: p.visible, x, y, below,
    style: { left: `${x}px`, top: `${y}px`, transform: below ? 'translate(-50%, 12px)' : 'translate(-50%, calc(-100% - 12px))' } }
}

// The view before a close-up (fridge, a suspect): "back" returns there, so a walking player keeps their place.
let saved: { position: any, target: any } | null = null

function pickSpot(spot: ScreenSpot) {
  if (!spot.pick.disabled) emit('pick', spot.pick)
}

/**
 * Where a surface is on screen right now, as a CSS box inside the stage (for HTML controls aligned to it while the
 * player inspects it). `shown` is false when it is off-screen, behind the camera or too small to use.
 */
function surfaceAt(id: string, minWidth = 220) {
  void frameTick.value // re-evaluate after every drawn frame
  const surface = engine?.surfaces.get(id)
  if (!engine || !surface) return { shown: false, style: {} as Record<string, string> }
  const rect = engine.rectOf(surface.mesh, surface.width, surface.height)
  return { shown: rect.visible && rect.width >= minWidth, rect,
    style: { left: `${rect.left}px`, top: `${rect.top}px`, width: `${rect.width}px`, height: `${rect.height}px` } }
}

defineExpose({
  resetCamera: () => { saved = null; engine?.resetCamera() },
  /** The inspection view: the camera squares up to a surface; "back" (flyBack) returns to the view before it. */
  inspect: (id: string, fill = 0.82) => {
    const surface = engine?.surfaces.get(id)
    if (!engine || !surface) return
    if (!saved) saved = { position: engine.camera.position.clone(), target: engine.controls.target.clone() }
    engine.inspect(surface.mesh, surface.width, surface.height, fill)
  },
  surfaceAt,
  /**
   * Fly close to a picked thing: `distance` in front of it (from the camera's side, or straight from the front),
   * `height` above the look-at point, which sits `drop` below the thing's top.
   */
  flyTo: (kind: string, id: string, distance = 4, height = 1.6, options: { drop?: number, front?: boolean } = {}) => {
    const point = engine?.anchorOf(kind, id, 0)
    if (!engine || !point) return
    const target = point.clone()
    target.y = Math.max(0.6, point.y - (options.drop ?? 0.9))
    const away = options.front ? target.clone().set(0, 0, 1) : engine.camera.position.clone().sub(target).setY(0).normalize()
    if (!saved) saved = { position: engine.camera.position.clone(), target: engine.controls.target.clone() }
    engine.flyTo(target.clone().add(away.multiplyScalar(distance)).setY(target.y + height), target)
  },
  flyHome: () => { saved = null; engine?.flyHome() },
  /** Leave a close-up: back to the view before it (where the player was walking), else the starting view. */
  flyBack: () => {
    if (!engine) return
    if (saved) engine.flyBack(saved.position, saved.target)
    else engine.flyHome()
    saved = null
  },
  at,
  /** For checks in the browser: frames drawn and resources tracked. */
  debug: () => engine ? { frames: engine.stats.frames, tracked: engine.tracker.size, pickables: engine.pickables.length } : null,
})
</script>

<template>
  <div ref="box" class="scene-box" role="group" :aria-label="label">
    <canvas ref="canvas" class="scene-canvas" aria-hidden="true" />
    <!-- Keyboard / screen-reader equivalents of clicking things in the picture (invisible until focused). -->
    <div v-if="status === 'ready'" class="scene-spots">
      <button v-for="spot in spots" v-show="spot.visible" :key="`${spot.pick.kind}:${spot.pick.id}`" type="button"
              class="scene-spot" :style="{ left: `${spot.x}px`, top: `${spot.y}px` }" :aria-disabled="spot.pick.disabled || undefined"
              :aria-label="spot.pick.label" @focus="emit('hover', spot.pick)" @blur="emit('hover', null)"
              @click="pickSpot(spot)" />
    </div>
    <div v-if="status === 'ready'" class="scene-overlay-layer">
      <slot name="overlay" :at="at" :surface-at="surfaceAt" :tick="frameTick" />
    </div>
    <div v-if="status === 'loading'" class="scene-overlay"><span class="dots">Building the scene</span></div>
    <div v-else-if="hint" class="scene-hint" role="status"><span>{{ hint }}</span></div>
    <!-- Walking controls and what E would use right now. -->
    <div v-if="canWalk && status === 'ready'" class="walk-hint" aria-live="polite">
      <span v-if="notice" class="walk-notice">{{ notice }}</span>
      <span v-else-if="walk === false">Walking paused</span>
      <template v-else>
        <span><kbd>W</kbd><kbd>A</kbd><kbd>S</kbd><kbd>D</kbd> Move</span>
        <span :class="{ ready: near && !near.disabled }"><kbd>E</kbd> {{ near ? (near.disabled ? `${near.label} (not now)` : near.label) : 'Interact' }}</span>
      </template>
    </div>
  </div>
</template>
