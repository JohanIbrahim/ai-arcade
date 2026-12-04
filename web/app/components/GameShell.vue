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
const stage = ref<HTMLElement | null>(null)
const settings = ref<HTMLDetailsElement | null>(null)

// The game's own service status (the header's health check): offline gets a clear message on the stage.
const { health, load: checkHealth } = useHealth()
const offline = computed(() => health.value?.games?.[props.game]?.available === false)

// Short onboarding: the real controls, shown on a first visit, dismissable and reopened by "Help". It only
// explains; it never starts a game or a timed round.
const INTRO: Record<typeof props.game, string[]> = {
  mystery: [
    'Click or tap a suspect or a room in the manor to select it, or use the "In the scene" buttons in the panel.',
    'Question the selected suspect in Interrogation; search a selected room with its Search button.',
    'Drag to look around, scroll or pinch to zoom, and Reset camera to return.',
    'When you are sure, choose Accuse, pick the suspect and weapon, then confirm.',
  ],
  kitchen: [
    'Tap food in the fridge or type ingredients in the panel to build your list.',
    'Add any allergies, then press Cook: that is the only button that sends an order.',
    'The kitchen shows each stage as the crew works; the dish, its score and the critic appear in the panel.',
  ],
  quiz: [
    'Choose a topic in the panel to start. Each round has 30 seconds, counted by the server.',
    'Answer by clicking or tapping a pad (A to D) in the studio or the answer buttons in the panel.',
    'Reveal shows the right answer and everyone’s points; then go to the next question.',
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
// Escape: close the settings menu, the help card, or (on phones) the open sheet. Dialogs handle their own Escape.
function onKey(event: KeyboardEvent) {
  if (event.key !== 'Escape' || event.defaultPrevented) return
  if (settings.value?.open) {
    settings.value.open = false
    ;(settings.value.querySelector('summary') as HTMLElement | null)?.focus()
  } else if (introOpen.value) {
    closeIntro()
  } else if (panelOpen.value && matchMedia('(max-width: 900px)').matches
    && (event.target as HTMLElement | null)?.closest?.('.shell-panel')) {
    panelOpen.value = false
  }
}
</script>

<template>
  <div ref="frame" @keydown="onKey" :class="['shell', `shell--${game}`, { 'is-fullscreen': active, 'panel-closed': !panelOpen, 'reduce-motion': reducedMotion }]">
    <div class="shell-bar">
      <NuxtLink to="/" class="shell-back" aria-label="Back to the arcade">←</NuxtLink>
      <h1 class="shell-title">{{ title }}</h1>
      <div class="shell-hud"><slot name="hud" /></div>
      <div class="shell-tools">
        <button ref="introButton" type="button" class="small" :aria-expanded="introOpen" aria-controls="shell-intro"
                @click="introOpen ? closeIntro() : (introOpen = true)">Help</button>
        <details ref="settings" class="shell-settings">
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
      <section ref="stage" class="shell-stage" tabindex="-1" :aria-label="`${title}: 3D stage`">
        <slot v-if="!failure" name="stage" />
        <div v-else class="stage-failure" role="alert">
          <h2>The 3D stage stopped</h2>
          <p>{{ failure }}</p>
          <p class="muted small">Your game is safe and keeps running: everything you need is in the panel. Retry rebuilds
            only the picture.</p>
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
