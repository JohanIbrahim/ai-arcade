<script setup lang="ts">
// Fridge Wars, played inside the kitchen as a timed round (Decision 126) with in-world text (Decision 129):
// - the chalkboard over the prep counter: tonight's theme, the server's 60-second countdown, the basket and what
//   happens next (an empty basket ends the round there, with a "new round" button);
// - the fridge: its door opens and the camera moves in; food clicked there flies into the basket;
// - the recipe card on the counter: the basket, allergies and servings (inputs aligned under it), and the finished
//   recipe after serving;
// - the preparation counter: serves early (the server also serves the saved basket when time is up);
// - the star board over the judge's dresser: the score, revealed star by star (skippable), and the judge's line.
// The basket is saved to the round as it changes (no model call). Every outcome comes from the service.
import { chalkboardContent, recipeContent, starsContent } from '~/utils/kitchenBoards'
import { surfaceText } from '~/utils/surfaces'
import { remainingSeconds } from '~/utils/timing'

const { order, busy, cooking, uncertain, stalled, checkAgain, round, deadline, openRound, ready, saveBasket, submitRound,
  newRound } = useKitchen()
const { prefs, reducedMotion, failure, reportFailure } = useGraphics()
const { play, playStar, ambience } = useArcadeAudio()
const stageNotice = useStageNotice()
watch(failure, (now) => { if (now) sceneReady.value = false })
const items = useState<string[]>('kitchen-items', () => [])
const entry = ref('')
const allergies = useState<string[]>('kitchen-allergies', () => [])
const customAllergy = ref('')
const servings = useState<number>('kitchen-servings', () => 2)
const scene = ref<any>(null)
const sceneReady = ref(false)
const hovered = ref<{ kind: string, id: string, label: string, disabled?: boolean } | null>(null)
const fridgeOpen = ref(false)
/** The surface being inspected ('' = walking about). */
const view = ref<'' | 'recipe' | 'chalkboard' | 'stars'>('')
const help = ref(false)
const message = ref('')
const entryBox = ref<HTMLInputElement | null>(null)
const firstControl = ref<HTMLElement | null>(null)
const pagesOf = ref<Record<string, number>>({})
const recipePage = ref(0)
const MAX = MAX_INGREDIENTS
const FINAL = ['served', 'refused', 'failed']
const timers: ReturnType<typeof setTimeout>[] = []
const later = (fn: () => void, ms: number) => { timers.push(setTimeout(fn, ms)) }
let messageTimer: ReturnType<typeof setTimeout> | undefined

// ---- the round: resume or open one; the timer starts when the scene is ready ----
onMounted(async () => {
  ambience('kitchen')
  await openRound()
})
watch(() => [sceneReady.value, round.value?.status] as const, ([ok, status]) => { if (ok && status === 'waiting') ready() }, { immediate: true })
// A resumed round brings back its saved basket (a refresh never loses it).
let restoredFor = ''
watch(round, (now) => {
  if (!now || restoredFor === now.id) return
  restoredFor = now.id
  if (['waiting', 'selecting'].includes(now.status)) {
    items.value = [...(now.basket ?? [])]
    allergies.value = [...(now.allergies ?? [])]
    servings.value = now.servings ?? 2
  }
}, { immediate: true })

const now = ref(Date.now())
let ticker: ReturnType<typeof setInterval> | null = null
onMounted(() => { ticker = setInterval(() => { now.value = Date.now() }, 250) })
const selecting = computed(() => round.value?.status === 'selecting')
const secondsLeft = computed(() => selecting.value ? remainingSeconds(deadline.value, now.value) : 0)
const timeUp = computed(() => selecting.value && secondsLeft.value === 0)
const editable = computed(() => selecting.value && !timeUp.value && !order.value)
const finished = computed(() => !!order.value && FINAL.includes(order.value.status))
const roundOver = computed(() => round.value?.status === 'empty' || finished.value)
const served = computed(() => order.value?.status === 'served' ? order.value.served : null)
const score = computed(() => served.value?.verdict?.score ?? null)

// Save the basket as it changes (throttled in useKitchen; plain code on the server, no model call).
watch([items, allergies, servings], () => { if (editable.value) saveBasket(items.value, allergies.value, servings.value) }, { deep: true })

// Urgency: a tense pulse each second of the last ten (follows the saved volume and mute).
watch(secondsLeft, (left, before) => {
  if (!selecting.value || left === before) return
  const urgent = round.value?.urgent_seconds ?? 10
  if (left > 0 && left <= urgent) play('urgent')
  if (left === 0 && before) { play('lock'); say('Time! The basket is locked.') }
})

// ---- the star reveal: suspense, then the EXACT server score; once per live result, skippable ----
const reveal = reactive({ lit: 0, running: false })
const lit = computed(() => reveal.running ? reveal.lit : (score.value ?? 0))
let starTimer: ReturnType<typeof setInterval> | null = null
function finishReveal() {
  if (starTimer) clearInterval(starTimer)
  starTimer = null
  reveal.running = false
  reveal.lit = score.value ?? 0
}
function revealStars() {
  const target = score.value ?? 0
  if (reducedMotion.value || !target) { finishReveal(); play('ding'); return }
  reveal.running = true
  reveal.lit = 0
  const step = Math.min(330, 3000 / target) // about 3 s whatever the score
  starTimer = setInterval(() => {
    reveal.lit += 1
    playStar(reveal.lit)
    if (reveal.lit >= target) { finishReveal(); later(() => play(target >= 7 ? 'cheer' : 'ding'), 250) }
  }, step)
}
/** After plating: a short look at the dish, then the star board. Both skippable (Skip or Escape). */
const focusing = ref(false)
function dishFocus() {
  if (reducedMotion.value) { inspect('stars'); revealStars(); return }
  focusing.value = true
  fridgeOpen.value = false
  scene.value?.flyTo('station', 'plating', 3.0, 1.2, { drop: 0.3, front: true })
  later(() => { if (focusing.value) endFocus() }, 1800)
}
function endFocus() {
  focusing.value = false
  inspect('stars')
  revealStars()
}
function skipCinematic() {
  if (focusing.value) { for (const t of timers) clearTimeout(t); timers.length = 0; focusing.value = false; inspect('stars'); finishReveal() }
  else finishReveal()
}
watch(() => order.value?.status, (status, before) => {
  if (!order.value || !status || !FINAL.includes(status) || !before || FINAL.includes(before)) return
  if (!firstTime(`kitchen:${order.value.id}:${status}`)) return
  if (status === 'served') { play('bell'); dishFocus() }
  else { play(status === 'refused' ? 'groan' : 'buzz'); inspect('stars') }
})
watch(() => round.value?.status, (status, before) => {
  if (status === 'empty' && before && round.value && firstTime(`kitchen:round:${round.value.id}:empty`)) {
    play('buzz')
    fridgeOpen.value = false
    inspect('chalkboard')
  }
})
// Real job stages: sizzle when cooking starts, a bell when tasting starts (once each).
watch(() => order.value?.stage, (stage, before) => {
  if (!stage || stage === before || finished.value) return
  if (stage === 'cooking' && firstTime(`kitchen:${order.value.id}:cooking:${order.value.attempt ?? 1}`)) play('sizzle')
  if (stage === 'judging' && firstTime(`kitchen:${order.value.id}:judging:${order.value.attempt ?? 1}`)) play('bell')
})

// ---- the surfaces ----
const chalk = computed(() => chalkboardContent({ round: round.value, order: order.value, secondsLeft: secondsLeft.value,
  items: items.value, message: message.value, notice: stageNotice.line.value, help: help.value,
  controls: view.value === 'chalkboard' }))
const recipe = computed(() => recipeContent({ round: round.value, order: order.value, items: items.value,
  allergies: allergies.value, servings: servings.value, page: recipePage.value, controls: view.value === 'recipe' }))
const stars = computed(() => starsContent({ order: order.value, round: round.value, lit: lit.value, revealing: reveal.running,
  controls: view.value === 'stars' }))
const focus = computed(() => ({ items: items.value, editable: editable.value, fridgeOpen: fridgeOpen.value,
  ready: editable.value && items.value.length > 0, hover: hovered.value ? `${hovered.value.kind}:${hovered.value.id}` : '',
  surfaces: { chalkboard: chalk.value, recipe: recipe.value, stars: stars.value } }))
const mirror = computed(() => surfaceText(view.value === 'recipe' ? recipe.value : view.value === 'stars' ? stars.value : chalk.value))

const sceneHint = computed(() => {
  if (view.value || focusing.value) return ''
  const h = hovered.value
  if (h) {
    const name = h.label.replace(/:.*$/, '')
    if (h.disabled) return `${name}: ${order.value ? 'the order is cooking' : 'the round is not open'}`
    if (h.kind === 'pantry') return `${name}: click to ${items.value.includes(h.id) ? 'take it back' : 'put it in the basket'}`
    if (h.kind === 'tray') return `${h.id}: click to take it out of the basket`
    if (h.kind === 'station' && h.id === 'prep' && editable.value) return items.value.length ? 'Preparation counter: click or press E to serve now' : 'Preparation counter: put food in the basket first'
    if (h.kind === 'fridge') return 'Fridge: click or press E to open it'
    return h.label
  }
  if (fridgeOpen.value) return `Click food to put it in the basket (${items.value.length}/${MAX})`
  return 'WASD to walk, E to use. The chalkboard shows the theme and the timer.'
})

function say(text: string) {
  message.value = text
  clearTimeout(messageTimer)
  messageTimer = setTimeout(() => { message.value = '' }, 3000)
}
async function inspect(which: 'recipe' | 'chalkboard' | 'stars') {
  fridgeOpen.value = false
  view.value = which
  if (which !== 'chalkboard') help.value = false
  scene.value?.inspect(which, which === 'recipe' ? 0.62 : 0.72)
  await nextTick()
  ;(which === 'recipe' && editable.value ? entryBox.value : firstControl.value)?.focus({ preventScroll: true })
}
function leave() {
  view.value = ''
  help.value = false
  scene.value?.flyBack()
}
function addItem() {
  for (const part of entry.value.split(',')) {
    const item = part.trim().toLowerCase().slice(0, 30)
    if (item && !items.value.includes(item) && items.value.length < MAX) items.value.push(item)
  }
  entry.value = ''
  play('pop')
}
function toggleItem(name: string) {
  if (!editable.value) { say(timeUp.value ? 'Time is up: the basket is locked.' : 'The basket cannot change now.'); play('nope'); return }
  if (items.value.includes(name)) {
    items.value = items.value.filter(i => i !== name)
    play('pop')
  } else if (items.value.length < MAX) {
    items.value.push(name)
    play('whoosh')
  } else say(`The basket is full (${MAX} items).`)
}
function addAllergy() {
  const name = customAllergy.value.trim().toLowerCase().slice(0, 30)
  if (name && !allergies.value.includes(name)) allergies.value.push(name)
  customAllergy.value = ''
}
function openFridge() {
  if (!editable.value) return
  view.value = ''
  help.value = false // the guide steps aside once the player starts cooking
  fridgeOpen.value = true
  play('door')
  scene.value?.flyTo('fridge', 'fridge', 4.6, 0.9, { drop: 1.6, front: true })
}
function backToKitchen() {
  if (fridgeOpen.value) play('door')
  fridgeOpen.value = false
  scene.value?.flyBack()
}
// Serve early at the counter: the only thing the player does to cook (the timer does it too, on the server).
async function serve() {
  if (!editable.value || busy.value) return
  if (entry.value.trim()) addItem()
  if (!items.value.length) { say('Put some food in the basket first: open the fridge.'); play('nope'); return }
  fridgeOpen.value = false
  view.value = ''
  scene.value?.flyBack()
  play('bell')
  await submitRound()
}
async function startNewRound() {
  for (const t of timers) clearTimeout(t)
  finishReveal()
  view.value = ''
  fridgeOpen.value = false
  items.value = []
  restoredFor = ''
  recipePage.value = 0
  scene.value?.flyHome()
  await newRound()
}

function onPick(pick: { kind: string, id: string }) {
  if (pick.kind === 'fridge') { if (!fridgeOpen.value) openFridge(); return }
  if (pick.kind === 'pantry' || pick.kind === 'tray') { toggleItem(pick.id); return }
  if (pick.kind === 'recipe') { play('click'); recipePage.value = 0; inspect('recipe'); return }
  if (pick.kind === 'chalkboard') { play('click'); inspect('chalkboard'); return }
  if (pick.kind === 'stars') { play('click'); inspect('stars'); return }
  if (pick.kind === 'station') {
    if (pick.id === 'prep' && editable.value) { serve(); return }
    if (pick.id === 'tray' && editable.value) { if (!fridgeOpen.value) openFridge(); return }
    if (finished.value && (pick.id === 'plating' || pick.id === 'judging')) { inspect('stars'); return }
    play('click')
  }
}
function onWalk() { /* the follow camera has taken over; nothing to close */ }
function onHelp() {
  help.value = true
  if (sceneReady.value) inspect('chalkboard')
}
function onKey(event: KeyboardEvent) {
  if (event.key !== 'Escape' || event.defaultPrevented) return
  if (focusing.value || reveal.running) { skipCinematic(); event.preventDefault() }
  else if (view.value) { leave(); event.preventDefault() }
  else if (fridgeOpen.value) { backToKitchen(); event.preventDefault() }
}
onMounted(() => window.addEventListener('keydown', onKey))
onBeforeUnmount(() => {
  for (const t of timers) clearTimeout(t)
  if (starTimer) clearInterval(starTimer)
  if (ticker) clearInterval(ticker)
  clearTimeout(messageTimer)
  ambience(null)
  window.removeEventListener('keydown', onKey)
})

function onSceneFailed(reason: string) {
  sceneReady.value = false
  reportFailure(reason)
}
const docked = { left: '1%', width: '98%', top: 'auto', bottom: '.5rem', height: '11rem' }
</script>

<template>
  <GameShell game="kitchen" title="Fridge Wars" :can-reset="sceneReady" :mirror="mirror" @help="onHelp"
             @reset="view = ''; fridgeOpen = false; scene?.resetCamera()">
    <template #hud>
      <span v-if="round?.theme" class="badge">{{ round.theme }}</span>
      <span v-if="selecting" :class="['badge', 'hud-timer', secondsLeft <= (round.urgent_seconds ?? 10) ? 'bad' : '']" role="timer">
        {{ Math.floor(secondsLeft / 60) }}:{{ String(secondsLeft % 60).padStart(2, '0') }}</span>
      <span v-if="!order && round" class="badge">{{ items.length }}/{{ MAX }} in the basket</span>
      <template v-if="order">
        <span :class="['badge', order.status === 'served' ? 'good' : ['refused', 'failed'].includes(order.status) ? 'bad' : '']">
          {{ finished ? order.status : order.stage }}</span>
        <span v-if="order.attempt" class="badge">Attempt {{ order.attempt }}</span>
        <span v-if="served && !reveal.running" class="badge good">Judge {{ score }}/10</span>
      </template>
    </template>
    <template #stage>
      <GameScene ref="scene" game="kitchen" :state="order" :focus="focus" :quality="prefs.quality"
                 :reduced-motion="reducedMotion" label="The kitchen: fridge, basket, recipe card, chalkboard, preparation counter, stove, plating and the judge's star board"
                 :hint="sceneReady ? sceneHint : ''" :walk="!fridgeOpen && !view && !focusing" @hover="hovered = $event"
                 @walk="onWalk" @pick="onPick" @ready="sceneReady = true" @failed="onSceneFailed" @pages="pagesOf = $event">
        <template #overlay="{ surfaceAt }">
          <!-- The recipe card's inputs, aligned under the card while it is inspected. -->
          <template v-for="rc in (view === 'recipe' ? [surfaceAt('recipe', 220)] : [])" :key="'rc'">
            <div class="surface-ui" :style="rc.shown ? rc.style : docked">
              <div v-if="(pagesOf.recipe ?? 1) > 1" class="surface-pager" role="group" aria-label="Turn the page">
                <button type="button" class="small" aria-label="Previous page" :disabled="recipePage <= 0" @click="recipePage -= 1">‹</button>
                <button type="button" class="small" aria-label="Next page" :disabled="recipePage >= (pagesOf.recipe ?? 1) - 1" @click="recipePage += 1">›</button>
              </div>
              <form v-if="editable" class="surface-controls" @submit.prevent="addItem">
                <input :ref="el => { entryBox = el as HTMLInputElement }" v-model="entry" placeholder="Any ingredient, then Enter" maxlength="200" aria-label="Ingredient">
                <button :disabled="!entry.trim() || items.length >= MAX">Add</button>
                <select v-model.number="servings" aria-label="Servings" style="flex:0 0 auto">
                  <option v-for="n in 8" :key="n" :value="n">{{ n }} servings</option></select>
                <details class="allergy-pick" style="flex-basis:100%">
                  <summary class="small">Allergies ({{ allergies.length }})</summary>
                  <div class="row small">
                    <label v-for="name in ALLERGIES" :key="name" class="row" style="margin:0; gap:.25rem; flex:0 0 auto">
                      <input v-model="allergies" type="checkbox" :value="name" style="width:auto"> {{ name.replace('_', ' ') }}</label>
                    <input v-model="customAllergy" placeholder="Other allergy" maxlength="30" aria-label="Other allergy" style="flex:1 1 8rem"
                           @keydown.enter.prevent="addAllergy">
                    <button type="button" class="small" :disabled="!customAllergy.trim()" @click="addAllergy">Add</button>
                  </div>
                </details>
                <span v-for="item in items" :key="item" class="tag small">{{ item }}
                  <button type="button" :aria-label="`Take ${item} out`" @click="toggleItem(item)">×</button></span>
              </form>
              <div v-else class="surface-controls">
                <button v-if="roundOver" :ref="el => { firstControl = el as HTMLElement }" type="button" class="primary" :disabled="busy" @click="startNewRound">New round</button>
                <p v-else class="status">{{ order ? 'The crew is cooking this order.' : 'The basket is locked.' }}</p>
              </div>
              <button type="button" class="surface-leave small" @click="leave">Back to the kitchen (Esc)</button>
            </div>
          </template>

          <!-- Chalkboard: a new round after an empty one; the guide; back. -->
          <template v-for="cb in (view === 'chalkboard' ? [surfaceAt('chalkboard', 240)] : [])" :key="'cb'">
            <div class="surface-ui" :style="cb.shown ? cb.style : docked">
              <div class="surface-controls">
                <button v-if="roundOver" :ref="el => { firstControl = el as HTMLElement }" type="button" class="primary" :disabled="busy" @click="startNewRound">New round</button>
                <button v-if="editable" :ref="el => { if (!roundOver) firstControl = el as HTMLElement }" type="button" class="small" @click="openFridge">Open the fridge</button>
                <button v-if="help" type="button" class="small" @click="help = false">Show the round</button>
                <button v-if="stalled" type="button" class="small" @click="checkAgain">Check the order again</button>
              </div>
              <button type="button" class="surface-leave small" @click="leave">Back to the kitchen (Esc)</button>
            </div>
          </template>

          <!-- Star board: after the reveal, the next round, the recipe and the leaderboard. -->
          <template v-for="sb in (view === 'stars' ? [surfaceAt('stars', 240)] : [])" :key="'sb'">
            <div class="surface-ui" :style="sb.shown ? sb.style : docked">
              <div v-if="!reveal.running" class="surface-controls">
                <button v-if="roundOver" :ref="el => { firstControl = el as HTMLElement }" type="button" class="primary" :disabled="busy" @click="startNewRound">New round</button>
                <button v-if="order" type="button" class="small" @click="recipePage = 0; inspect('recipe')">{{ served ? 'The recipe' : 'Attempts' }}</button>
                <NuxtLink to="/games/kitchen/leaderboard" class="button small">Leaderboard</NuxtLink>
              </div>
              <button v-if="!reveal.running" type="button" class="surface-leave small" @click="leave">Back to the kitchen (Esc)</button>
            </div>
          </template>

          <div class="scene-actions">
            <button v-if="fridgeOpen" type="button" class="primary" @click="backToKitchen">← Back to the kitchen</button>
            <button v-else-if="finished && !view && !focusing" type="button" class="primary" @click="inspect('stars')">Show the score</button>
            <button v-else-if="round?.status === 'empty' && !view" type="button" class="primary" @click="inspect('chalkboard')">What happened?</button>
            <p v-if="uncertain" class="notice wait small" role="status" style="margin:0; max-width:46ch">
              The connection dropped while sending. The order is not sent again; the kitchen shows what really happened.</p>
          </div>
        </template>
      </GameScene>
      <button v-if="focusing || reveal.running" type="button" class="cinematic-skip small" @click="skipCinematic">Skip</button>
    </template>
  </GameShell>
</template>
