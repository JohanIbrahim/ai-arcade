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
//   clamped inside the stage, refreshed after every drawn frame (camera move, resize, fullscreen, animation);
// - camera flights (flyTo a thing, flyHome) that the player can interrupt.
//
// Failure handling: no WebGL 2, a renderer error, a lost context, or a scene that takes longer than
// INIT_TIMEOUT_MS to start all emit 'failed'; the game shell then shows the reason and a Retry button.
// Test hooks: ?gfx=fail makes the start fail, ?gfx=stall makes it never finish (to exercise the timeout),
// ?gfx=bench exposes the engine's measure()/bench() for performance samples.
import type { PickData, SceneEngine, ScreenSpot } from '~/scene/engine'
import type { SceneInstance, SceneModule } from '~/scene/types'
import type { Quality } from '~/utils/graphics'

const props = defineProps<{ game: 'mystery' | 'kitchen' | 'quiz', state: any, focus?: any, quality: Quality,
  reducedMotion: boolean, label: string, hint?: string }>()
const emit = defineEmits<{ pick: [pick: PickData], hover: [pick: PickData | null], ready: [], failed: [reason: string] }>()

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

function fail(reason: string) {
  if (!alive || status.value === 'failed') return
  status.value = 'failed'
  teardown()
  emit('failed', reason)
}

function teardown() {
  if ((window as any).__arcadeBench === engine) delete (window as any).__arcadeBench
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
    engine.trimShadowCasters()
    // ?gfx=bench exposes only renderer measurements (no game data) for docs/3D_PERFORMANCE.md.
    if (hook === 'bench') (window as any).__arcadeBench = engine
    status.value = 'ready'
    emit('ready')
  } catch (error: any) {
    fail(error?.message || 'The 3D view could not start.')
  } finally {
    clearTimeout(timer)
  }
}

onMounted(start)
onBeforeUnmount(() => {
  alive = false
  teardown()
})

watch(() => [props.state, props.focus], () => {
  if (instance && engine && !engine.isDisposed) {
    instance.update(props.state, props.focus)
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

function pickSpot(spot: ScreenSpot) {
  if (!spot.pick.disabled) emit('pick', spot.pick)
}

defineExpose({
  resetCamera: () => engine?.resetCamera(),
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
    engine.flyTo(target.clone().add(away.multiplyScalar(distance)).setY(target.y + height), target)
  },
  flyHome: () => engine?.flyHome(),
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
      <slot name="overlay" :at="at" :tick="frameTick" />
    </div>
    <div v-if="status === 'loading'" class="scene-overlay"><span class="dots">Building the scene</span></div>
    <div v-else-if="hint" class="scene-hint" role="status"><span>{{ hint }}</span></div>
  </div>
</template>
