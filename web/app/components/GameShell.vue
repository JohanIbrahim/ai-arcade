<script setup lang="ts">
// The frame around every game: a slim toolbar (back, title, live status, Help, sound, settings, Reset camera, and
// the round fullscreen control at the far right) above the 3D stage, which is where the game is played. There is
// no gameplay panel: every action happens on things in the scene and in short contextual cards the page anchors
// there. Dialogs passed in the default slot and the message banner stay inside this frame, so the WHOLE game,
// HUD and speech bubbles included, goes fullscreen together.
//
// Entering fullscreen, resizing or retrying graphics only resizes or rebuilds the picture: the game, its pending
// request and any countdown are untouched.
const props = defineProps<{ game: 'mystery' | 'kitchen' | 'quiz', title: string, canReset?: boolean }>()
const emit = defineEmits<{ reset: [] }>()
const { prefs, reducedMotion, failure, retry } = useGraphics()
const frame = ref<HTMLElement | null>(null)
const toggle = ref<HTMLButtonElement | null>(null)
const { active, preferred, message, enter, exit } = useFullscreen(frame, toggle)
const stage = ref<HTMLElement | null>(null)
const settings = ref<HTMLDetailsElement | null>(null)
const { play } = useArcadeAudio()

// The game's own service status (the header's health check): offline gets a clear message on the stage.
const { health, load: checkHealth } = useHealth()
const offline = computed(() => health.value?.games?.[props.game]?.available === false)

// Short first-play guide: the real interactions, shown on a first visit, dismissable, reopened by Help. It only
// explains; it never starts a game or a timed round.
const INTRO: Record<typeof props.game, string[]> = {
  mystery: [
    'Click a suspect to question them: type in the card above their head and press Enter. Their answer appears in a speech bubble.',
    'Click a room to search it, the desk at the front to consult the case files, and the notebook on the desk to review what you found.',
    'When you are sure, click the evidence board on the back wall: pin a suspect and a weapon, then confirm the accusation.',
    'Drag to look around, scroll or pinch to zoom. Tab reaches every person and object; Enter picks it.',
  ],
  kitchen: [
    'Click the fridge to open it, then click food to drop it in the basket. Click an item in the basket to take it out.',
    'Click the recipe card on the counter for your own ingredients, allergies and servings.',
    'Click the preparation counter to send the order: that is the only thing that cooks. The crew then works in front of you.',
  ],
  quiz: [
    'Click the host to choose a topic and start. Every round has 30 seconds, counted by the server.',
    'Answer by clicking one of the four answer displays (or press 1-4). Click the host again to reveal and to go on.',
    'The studio reacts only after the reveal. Points and the final standings come from the server.',
  ],
}
const introKey = `arcade.intro.${props.game}`
const introOpen = ref(false)
const introButton = ref<HTMLButtonElement | null>(null)
onMounted(() => {
  try { introOpen.value = !localStorage.getItem(introKey) } catch { introOpen.value = false }
})
function closeIntro() {
  introOpen.value = false
  try { localStorage.setItem(introKey, '1') } catch { /* fine: it shows again next time */ }
  nextTick(() => introButton.value?.focus({ preventScroll: true }))
}
function retryStage() {
  retry()
  nextTick(() => stage.value?.focus({ preventScroll: true })) // keep keyboard focus on the rebuilt stage
}
function toggleSound() {
  prefs.value.sound = !prefs.value.sound
  if (prefs.value.sound) play('click')
}
// The fullscreen request runs synchronously inside this click handler (no await before it): browsers require that.
function onFullscreen() {
  if (active.value) exit()
  else enter()
}
// Escape: close the settings menu or the guide. Fullscreen's own Escape is left to the browser.
function onKey(event: KeyboardEvent) {
  if (event.key !== 'Escape' || event.defaultPrevented) return
  if (settings.value?.open) {
    event.preventDefault() // handled here: the page's own Escape (close a card) waits for the next press
    settings.value.open = false
    ;(settings.value.querySelector('summary') as HTMLElement | null)?.focus()
  } else if (introOpen.value) {
    event.preventDefault()
    closeIntro()
  }
}
</script>

<template>
  <div ref="frame" :class="['shell', `shell--${game}`, { 'is-fullscreen': active, 'reduce-motion': reducedMotion }]" @keydown="onKey">
    <div class="shell-bar">
      <NuxtLink to="/" class="shell-back" aria-label="Back to the arcade">←</NuxtLink>
      <h1 class="shell-title">{{ title }}</h1>
      <div class="shell-hud"><slot name="hud" /></div>
      <div class="shell-tools">
        <button ref="introButton" type="button" class="small" :aria-expanded="introOpen" aria-controls="shell-intro"
                @click="introOpen ? closeIntro() : (introOpen = true)">Help</button>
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
        <button ref="toggle" type="button" :class="['fs-button', { wanted: preferred && !active }]" :aria-pressed="active"
                :aria-label="active ? 'Exit fullscreen' : 'Enter fullscreen'" :title="active ? 'Exit fullscreen (Esc)' : 'Fullscreen'"
                @click="onFullscreen">
          <svg v-if="!active" viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
            <path d="M4 9V4h5M15 4h5v5M20 15v5h-5M9 20H4v-5" /></svg>
          <svg v-else viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
            <path d="M9 4v5H4M20 9h-5V4M15 20v-5h5M4 15h5v5" /></svg>
        </button>
      </div>
    </div>
    <p v-if="message" class="small shell-message" role="status">{{ message }}</p>
    <p v-else-if="active" class="sr-only" role="status">Fullscreen. Press Esc or the exit button to return.</p>
    <!-- The page's message banner lives outside this frame, so show it here too while fullscreen. -->
    <NoticeBanner v-if="active" />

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
      <div v-if="introOpen" id="shell-intro" class="stage-intro card" role="region" :aria-label="`How to play ${title}`">
        <h2>How to play</h2>
        <ul><li v-for="line in INTRO[game]" :key="line">{{ line }}</li></ul>
        <button type="button" class="primary small" @click="closeIntro">Got it</button>
        <span class="muted small">Reopen it any time with Help.</span>
      </div>
      <slot />
    </section>
  </div>
</template>
