<script setup lang="ts">
// The shell around every game: a compact top bar (back, title, live status, settings, Reset camera, Fullscreen,
// panel toggle), the 3D stage as the main area, and the game's HTML panel (HUD, inputs, evidence, questions)
// beside it on wide screens or as a bottom sheet on phones. Dialogs passed in the default slot stay inside the
// frame, so they are visible in fullscreen too. Everything inside goes fullscreen together (useFullscreen).
//
// Collapsing the panel or entering fullscreen only resizes the stage: the renderer follows through its
// ResizeObserver; the game, its pending request and any countdown are untouched.
const props = defineProps<{ game: 'mystery' | 'kitchen' | 'quiz', title: string, canReset?: boolean }>()
const emit = defineEmits<{ reset: [] }>()
const { prefs, reducedMotion, failure, retry } = useGraphics()
const frame = ref<HTMLElement | null>(null)
const toggle = ref<HTMLButtonElement | null>(null)
const { active, preferred, message, enter, exit } = useFullscreen(frame, toggle)
// Open beside the stage on wide screens; on phones the sheet starts collapsed so the scene is seen first.
const panelOpen = useState<boolean>('shell-panel-open', () => !(import.meta.client && matchMedia('(max-width: 900px)').matches))
const panelId = `${props.game}-panel`
</script>

<template>
  <div ref="frame" :class="['shell', `shell--${game}`, { 'is-fullscreen': active, 'panel-closed': !panelOpen, 'reduce-motion': reducedMotion }]">
    <div class="shell-bar">
      <NuxtLink to="/" class="shell-back" aria-label="Back to the arcade">←</NuxtLink>
      <h1 class="shell-title">{{ title }}</h1>
      <div class="shell-hud"><slot name="hud" /></div>
      <div class="shell-tools">
        <details class="shell-settings">
          <summary class="button small" aria-label="Graphics settings">Settings</summary>
          <div class="shell-settings-menu card">
            <label>Quality
              <select v-model="prefs.quality" aria-label="Graphics quality">
                <option value="low">Low</option><option value="medium">Medium</option><option value="high">High</option>
              </select>
            </label>
            <label>Motion
              <select v-model="prefs.motion" aria-label="Motion">
                <option value="auto">System setting</option><option value="reduce">Reduced</option><option value="full">Full</option>
              </select>
            </label>
            <NuxtLink :to="`/games/${game}/leaderboard`" class="small">Full leaderboard</NuxtLink>
          </div>
        </details>
        <button type="button" class="small" :disabled="!canReset" @click="emit('reset')">Reset camera</button>
        <button ref="toggle" type="button" :class="['small', { primary: preferred && !active }]" :aria-pressed="active"
                @click="active ? exit() : enter()">{{ active ? 'Exit fullscreen' : 'Fullscreen' }}</button>
        <button type="button" class="small shell-panel-toggle" :aria-expanded="panelOpen" :aria-controls="panelId"
                @click="panelOpen = !panelOpen">{{ panelOpen ? 'Hide panel' : 'Show panel' }}</button>
      </div>
    </div>
    <p v-if="message" class="small shell-message" role="status">{{ message }}</p>
    <p v-else-if="active" class="sr-only" role="status">Fullscreen. Press Esc or Exit fullscreen to return.</p>
    <!-- The page's message banner lives outside this frame, so show it here too while fullscreen. -->
    <NoticeBanner v-if="active" />

    <div class="shell-body">
      <section class="shell-stage" :aria-label="`${title}: 3D stage`">
        <slot v-if="!failure" name="stage" />
        <div v-else class="stage-failure" role="alert">
          <h2>The 3D stage stopped</h2>
          <p>{{ failure }}</p>
          <p class="muted small">Your game is safe and keeps running: everything you need is in the panel. Retry rebuilds
            only the picture.</p>
          <button type="button" class="primary" @click="retry">Retry 3D</button>
        </div>
      </section>
      <aside :id="panelId" class="shell-panel" :aria-label="`${title} panel`">
        <button type="button" class="sheet-handle" :aria-expanded="panelOpen" :aria-controls="panelId"
                @click="panelOpen = !panelOpen">
          <span aria-hidden="true" class="grip" />{{ panelOpen ? 'Hide panel' : 'Show panel' }}
        </button>
        <div v-show="panelOpen" class="shell-panel-body stack"><slot name="panel" /></div>
      </aside>
    </div>
    <slot />
  </div>
</template>
