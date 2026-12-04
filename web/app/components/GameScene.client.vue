<script setup lang="ts">
// Hosts one game's 3D scene. Client only (.client.vue) and loaded lazily, so three.js is downloaded only when a
// game page actually shows 3D. It owns nothing about the game: it receives public state and the local selection,
// and emits the player's intentions (pick). Unmounting it frees every GPU resource; the game controller, its
// pending request and the form state live in the page and are untouched.
//
// Failure handling: no WebGL 2, a renderer error, a lost context, or a scene that takes longer than
// INIT_TIMEOUT_MS to start all emit 'failed'; the game shell then shows the reason and a Retry button,
// while the HTML panel keeps the game playable.
// Test hooks: ?gfx=fail makes the start fail, ?gfx=stall makes it never finish (to exercise the timeout),
// ?gfx=bench exposes the engine's measure()/bench() for performance samples.
import type { PickData, SceneEngine } from '~/scene/engine'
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
let engine: SceneEngine | null = null
let instance: SceneInstance | null = null
let alive = true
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
    if (!alive || !canvas.value || !box.value) return // left the page or switched view while loading
    engine = new SceneEngine(canvas.value, box.value, {
      quality: props.quality, reducedMotion: props.reducedMotion, camera: scene.camera, background: scene.background,
      onPick: pick => emit('pick', pick), onHover: pick => emit('hover', pick), onFailure: fail,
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

defineExpose({
  resetCamera: () => engine?.resetCamera(),
  /** For checks in the browser: frames drawn and resources tracked. */
  debug: () => engine ? { frames: engine.stats.frames, tracked: engine.tracker.size, pickables: engine.pickables.length } : null,
})
</script>

<template>
  <div ref="box" class="scene-box" :aria-label="label" role="img">
    <canvas ref="canvas" class="scene-canvas" />
    <div v-if="status === 'loading'" class="scene-overlay"><span class="dots">Building the scene</span></div>
    <div v-else-if="hint" class="scene-hint" aria-hidden="true"><span>{{ hint }}</span></div>
  </div>
</template>
