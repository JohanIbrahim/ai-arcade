<script setup lang="ts">
// The frame around every game: a slim toolbar (back, title, live status, Help, sound, settings, Reset camera)
// above a large embedded 3D stage (about 82% of the viewport height), which is where the game is played. There is
// no gameplay panel and no app fullscreen mode (Decision 122): every action happens on things in the scene and in
// short contextual cards the page anchors there; dialogs passed in the default slot sit inside the stage.
//
// Resizing or retrying graphics only resizes or rebuilds the picture: the game, its pending request and any
// countdown are untouched.
const props = defineProps<{ game: 'mystery' | 'kitchen' | 'quiz', title: string, canReset?: boolean,
  /** The text of the surface the player is looking at, for screen readers only (never a second visible panel). */
  mirror?: string[] }>()
// Help is shown IN the world (Decision 129): the page draws the guide on its notebook, chalkboard or screen. The shell
// only asks for it: on Help, and once on a first visit ('help' with first = true).
const emit = defineEmits<{ reset: [], help: [first: boolean] }>()
const { prefs, reducedMotion, failure, retry } = useGraphics()
const stage = ref<HTMLElement | null>(null)
const settings = ref<HTMLDetailsElement | null>(null)
const { play } = useArcadeAudio()

// The game's own service status (the header's health check): offline gets a clear message on the stage.
const { health, load: checkHealth } = useHealth()
const offline = computed(() => health.value?.games?.[props.game]?.available === false)

// The first-play guide lives in utils/help.ts and is drawn on the game's own surfaces by the page.
const introKey = `arcade.intro.${props.game}`
const introButton = ref<HTMLButtonElement | null>(null)
onMounted(() => {
  let first = false
  try { first = !localStorage.getItem(introKey); localStorage.setItem(introKey, '1') } catch { first = false }
  if (first) emit('help', true)
})
function openHelp() {
  play('click')
  emit('help', false)
}
function retryStage() {
  retry()
  nextTick(() => stage.value?.focus({ preventScroll: true })) // keep keyboard focus on the rebuilt stage
}
function toggleSound() {
  prefs.value.sound = !prefs.value.sound
  if (prefs.value.sound) play('click')
}
// Escape: close the settings menu or the guide.
function onKey(event: KeyboardEvent) {
  if (event.key !== 'Escape' || event.defaultPrevented) return
  if (settings.value?.open) {
    event.preventDefault() // handled here: the page's own Escape (close a card) waits for the next press
    settings.value.open = false
    ;(settings.value.querySelector('summary') as HTMLElement | null)?.focus()
  }
}
</script>

<template>
  <div :class="['shell', `shell--${game}`, { 'reduce-motion': reducedMotion }]" @keydown="onKey">
    <div class="shell-bar">
      <NuxtLink to="/" class="shell-back" aria-label="Back to the arcade">←</NuxtLink>
      <h1 class="shell-title">{{ title }}</h1>
      <div class="shell-hud"><slot name="hud" /></div>
      <div class="shell-tools">
        <button ref="introButton" type="button" class="small"
                @click="openHelp">Help</button>
        <button type="button" class="small icon-button" :aria-pressed="prefs.sound"
                :aria-label="prefs.sound ? 'Sound on (click to mute)' : 'Sound muted (click to turn on)'" @click="toggleSound">
          <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true"><path d="M4 9h4l5-4v14l-5-4H4z" fill="currentColor" />
            <path v-if="prefs.sound" d="M16 8.5a5 5 0 0 1 0 7M18.5 6a8.5 8.5 0 0 1 0 12" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" />
            <path v-else d="M16 9l5 6M21 9l-5 6" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" /></svg>
        </button>
        <details ref="settings" class="shell-settings">
          <summary class="button small" aria-label="Settings">Settings</summary>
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
            <label class="row" style="grid-template-columns:auto 1fr; display:flex; gap:.5rem; align-items:center">
              <input v-model="prefs.sound" type="checkbox" style="width:auto"> Sound effects
            </label>
            <label>Volume
              <input v-model.number="prefs.volume" type="range" min="0" max="1" step="0.05" :disabled="!prefs.sound" aria-label="Volume">
            </label>
            <NuxtLink :to="`/games/${game}/leaderboard`" class="small">Full leaderboard</NuxtLink>
          </div>
        </details>
        <button type="button" class="small" :disabled="!canReset" @click="emit('reset')">Reset camera</button>
      </div>
    </div>

    <section ref="stage" class="shell-stage" tabindex="-1" :aria-label="`${title}: the game`">
      <slot v-if="!failure" name="stage" />
      <div v-else class="stage-failure" role="alert">
        <h2>The 3D stage stopped</h2>
        <p>{{ failure }}</p>
        <p class="muted small">Your game is safe on the server and nothing was sent. Retry rebuilds only the picture.
          If it keeps failing, switch Quality to Low in Settings, close other tabs that use graphics, or update the
          browser.</p>
        <button type="button" class="primary" @click="retryStage">Retry 3D</button>
      </div>
      <div v-if="offline" class="stage-offline" role="status">
        <strong>{{ title }} is offline right now.</strong>
        <span class="small">Its game service is not answering. Nothing was sent.</span>
        <button type="button" class="small" @click="checkHealth">Check again</button>
      </div>
      <!-- Screen-reader mirror of the surface in view: announced politely, never drawn. -->
      <div class="sr-only" role="status" aria-live="polite" aria-atomic="true">
        <p v-for="(line, i) in mirror ?? []" :key="i">{{ line }}</p>
      </div>
      <slot />
    </section>
  </div>
</template>
