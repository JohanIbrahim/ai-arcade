<script setup lang="ts">
// Fridge Wars, played inside the kitchen. One controller (useKitchen) holds the order; the page turns clicks on
// things into local edits and ONE guarded order:
// - the fridge: its door opens and the camera moves in; food clicked there flies into the basket;
//   "Back to the kitchen" (or Escape) closes it and flies back (any flight can be interrupted safely);
// - the basket: click an item to take it out; the recipe card: your own ingredients, allergies and servings;
// - the preparation counter: sends the order, once (the gate refuses a second press while it is on its way).
// The crew's animations follow the job's real stage. The rating meter is suspense only: it settles on the exact
// score the service returned, and a refused dish is never shown as served.
const { order, busy, cooking, uncertain, stalled, resume, checkAgain, submit, clear } = useKitchen()
const { prefs, reducedMotion, failure, reportFailure } = useGraphics()
const { play } = useArcadeAudio()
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
const card = ref<'' | 'recipe' | 'result'>('')
const recipeDialog = ref(false)
const nudge = ref('')
const entryBox = ref<HTMLInputElement | null>(null)
const board = ref<{ load: () => void } | null>(null)
const MAX = MAX_INGREDIENTS
const FINAL = ['served', 'refused', 'failed']
let nudgeTimer: ReturnType<typeof setTimeout> | undefined

onMounted(resume) // GET only: never creates an order

const finished = computed(() => !!order.value && FINAL.includes(order.value.status))
const stageName = computed(() => !order.value ? '' : finished.value ? order.value.status
  : order.value.stage === 'queued' ? 'getting ready' : order.value.stage)
const activeStation = computed(() => {
  const job = order.value
  if (!job || finished.value) return ''
  if (job.stage === 'inspecting' || job.stage === 'queued') return 'prep'
  if (job.stage === 'cooking') return 'stove'
  if (job.stage === 'judging') return 'judging'
  return ''
})
const setAside = computed(() => {
  const asked: string[] = order.value?.request?.ingredients ?? []
  const usable: string[] | undefined = order.value?.usable
  if (!usable || !order.value || order.value.stage === 'inspecting' || order.value.stage === 'queued') return []
  return asked.filter(item => !usable.includes(item))
})
const focus = computed(() => ({ items: items.value, editable: !order.value, fridgeOpen: fridgeOpen.value,
  ready: !order.value && items.value.length > 0, hover: hovered.value ? `${hovered.value.kind}:${hovered.value.id}` : '' }))
const sceneHint = computed(() => {
  const h = hovered.value
  if (h) {
    const name = h.label.replace(/:.*$/, '')
    if (h.disabled) return `${name}: the order is ${cooking.value ? 'cooking' : 'finished'}`
    if (h.kind === 'pantry') return `${name}: click to ${items.value.includes(h.id) ? 'take it back' : 'put it in the basket'}`
    if (h.kind === 'tray') return `${h.id}: click to take it out of the basket`
    if (h.kind === 'station' && h.id === 'prep' && !order.value) return items.value.length ? 'Preparation counter: click or press E to cook!' : 'Preparation counter: put food in the basket first'
    if (h.kind === 'fridge') return 'Fridge: click or press E to open it'
    return h.label
  }
  if (order.value) return cooking.value ? `The kitchen is ${stageName.value}` : `Finished: ${order.value.status}`
  if (fridgeOpen.value) return `Click food to put it in the basket (${items.value.length}/${MAX})`
  return items.value.length ? `${items.value.length}/${MAX} in the basket · press E at the preparation counter (or click it) to cook` : 'Walk to the fridge with WASD and press E (or click it) to choose food'
})

function say(text: string) {
  nudge.value = text
  clearTimeout(nudgeTimer)
  nudgeTimer = setTimeout(() => { nudge.value = '' }, 2600)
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
  if (order.value) return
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
  if (order.value) return
  fridgeOpen.value = true
  card.value = ''
  play('door')
  scene.value?.flyTo('fridge', 'fridge', 4.6, 0.9, { drop: 1.6, front: true })
}
function backToKitchen() {
  if (fridgeOpen.value) play('door')
  fridgeOpen.value = false
  card.value = ''
  scene.value?.flyBack()
}
// The one thing that sends an order. The gate refuses a second press while the first is on its way.
async function cook() {
  if (order.value || busy.value) return
  if (entry.value.trim()) addItem()
  if (!items.value.length) { say('Put some food in the basket first: click the fridge.'); return }
  fridgeOpen.value = false
  card.value = ''
  scene.value?.flyBack()
  play('bell')
  await submit([...items.value], [...allergies.value], servings.value)
}
function newOrder() {
  clear()
  card.value = ''
  recipeDialog.value = false
  meter.phase = 'off'
  scene.value?.flyBack()
}

// Picks only edit the local list, open things or (prep counter) send the one order.
function onPick(pick: { kind: string, id: string }) {
  if (pick.kind === 'fridge') { if (!fridgeOpen.value) openFridge(); return }
  if (pick.kind === 'pantry' || pick.kind === 'tray') { toggleItem(pick.id); return }
  if (pick.kind === 'recipe') {
    play('click')
    card.value = 'recipe'
    nextTick(() => entryBox.value?.focus({ preventScroll: true }))
    return
  }
  if (pick.kind === 'station') {
    if (pick.id === 'prep' && !order.value) { cook(); return }
    if (pick.id === 'tray' && !order.value) { if (!fridgeOpen.value) openFridge(); return }
    if (finished.value && (pick.id === 'plating' || pick.id === 'judging')) { card.value = 'result'; return }
    play('click')
  }
}
// The chef walked off: a finished order's result card stays reachable at the plating station; other cards close.
function onWalk() {
  if (card.value === 'result') card.value = ''
}
function onKey(event: KeyboardEvent) {
  if (event.key !== 'Escape' || event.defaultPrevented) return
  if (recipeDialog.value) recipeDialog.value = false
  else if (card.value) card.value = ''
  else if (fridgeOpen.value) backToKitchen()
}

// ---- the critic's rating: suspense, then the EXACT server score (only when the result arrives live) ----
const meter = reactive({ phase: 'off' as 'off' | 'spinning' | 'done', needle: 0, timer: 0 as any })
const served = computed(() => order.value?.status === 'served' ? order.value.served : null)
const score = computed(() => served.value?.verdict?.score ?? null)
function settle() {
  clearInterval(meter.timer)
  meter.phase = 'done'
  meter.needle = score.value ?? 0
  card.value = 'result'
}
function suspense() {
  if (reducedMotion.value || score.value === null) { settle(); return }
  meter.phase = 'spinning'
  play('drumroll')
  let t = 0
  clearInterval(meter.timer)
  meter.timer = setInterval(() => {
    t += 0.08
    meter.needle = 5 + Math.sin(t * 7) * 4.5 * Math.max(0.2, 1 - t / 1.8) // a wobble with no number shown
    if (t >= 1.6) { settle(); play('ding'); setTimeout(() => play('cheer'), 200) }
  }, 80)
}
watch(() => order.value?.status, (now, before) => {
  if (!order.value || !now || !FINAL.includes(now) || !before || FINAL.includes(before)) return
  if (!firstTime(`kitchen:${order.value.id}:${now}`)) { card.value = 'result'; return }
  setTimeout(() => board.value?.load(), 800)
  if (now === 'served') suspense()
  else {
    play(now === 'refused' ? 'groan' : 'buzz')
    card.value = 'result'
  }
})
// A finished order reopened later shows its result directly, without suspense or sound.
watch(finished, (now) => { if (now && meter.phase !== 'spinning') card.value = card.value || 'result' }, { immediate: true })
watch(() => order.value?.stage, (now, before) => {
  if (!now || now === before || finished.value) return
  if (now === 'cooking' && firstTime(`kitchen:${order.value.id}:cooking:${order.value.attempt ?? 1}`)) play('sizzle')
  if (now === 'judging' && firstTime(`kitchen:${order.value.id}:judging:${order.value.attempt ?? 1}`)) play('bell')
})
onMounted(() => window.addEventListener('keydown', onKey))
onBeforeUnmount(() => { clearInterval(meter.timer); clearTimeout(nudgeTimer); window.removeEventListener('keydown', onKey) })

function onSceneFailed(reason: string) {
  sceneReady.value = false
  reportFailure(reason)
}
const STAGE_TEXT: Record<string, string> = { prep: 'Checking your ingredients', stove: 'Cooking', judging: 'The critic is tasting' }
</script>

<template>
  <GameShell game="kitchen" title="Fridge Wars" :can-reset="sceneReady" @reset="scene?.resetCamera(); fridgeOpen = false">
    <template #hud>
      <span v-if="!order" class="badge">{{ items.length }}/{{ MAX }} in the basket</span>
      <span v-if="!order && allergies.length" class="badge">Avoiding {{ allergies.length }}</span>
      <template v-else-if="order">
        <span :class="['badge', order.status === 'served' ? 'good' : ['refused', 'failed'].includes(order.status) ? 'bad' : '']">{{ stageName }}</span>
        <span v-if="order.attempt" class="badge">Attempt {{ order.attempt }}</span>
        <span v-if="served && meter.phase !== 'spinning'" class="badge good">Critic {{ score }}/10</span>
      </template>
    </template>
    <template #stage>
      <GameScene ref="scene" game="kitchen" :state="order" :focus="focus" :quality="prefs.quality"
                 :reduced-motion="reducedMotion" label="The kitchen: fridge, basket, recipe card, preparation counter, stove, plating and the critic's table"
                 :hint="sceneReady ? sceneHint : ''" :walk="!fridgeOpen && card !== 'recipe' && !recipeDialog" @hover="hovered = $event"
                 @walk="onWalk" @pick="onPick" @ready="sceneReady = true" @failed="onSceneFailed">
        <template #overlay="{ at }">
          <!-- What the crew is doing now, above the active station. -->
          <span v-if="activeStation" class="scene-chip dots" :style="{ left: at('station', activeStation, 0.5).style.left, top: at('station', activeStation, 0.5).style.top }">
            {{ STAGE_TEXT[activeStation] }}<template v-if="order?.attempt && activeStation !== 'prep'"> · attempt {{ order.attempt }}</template></span>

          <!-- The recipe card: own ingredients, allergies, servings. -->
          <form v-if="card === 'recipe' && !order" class="scene-card" :style="at('recipe', 'recipe', 0.2, 'above').style"
                style="width:min(360px, calc(100% - 16px))" @submit.prevent="addItem">
            <button type="button" class="close" aria-label="Close the recipe card" @click="card = ''">×</button>
            <h3>Recipe card</h3>
            <div class="row">
              <input ref="entryBox" v-model="entry" placeholder="Any ingredient, e.g. sesame oil" maxlength="200" style="flex:1; min-width:0" aria-label="Ingredient">
              <button :disabled="!entry.trim() || items.length >= MAX">Add</button>
            </div>
            <div class="row small" style="margin-top:.45rem" aria-live="polite">
              <span v-for="item in items" :key="item" class="tag">{{ item }}
                <button type="button" :aria-label="`Take ${item} out`" @click="toggleItem(item)">×</button></span>
              <span v-if="!items.length" class="muted">The basket is empty.</span>
            </div>
            <p class="small" style="margin:.6rem 0 .25rem"><strong>Allergies</strong></p>
            <div class="row small">
              <label v-for="name in ALLERGIES" :key="name" class="row" style="margin:0; gap:.25rem">
                <input v-model="allergies" type="checkbox" :value="name" style="width:auto"> {{ name.replace('_', ' ') }}</label>
            </div>
            <div class="row" style="margin-top:.4rem">
              <input v-model="customAllergy" placeholder="Other allergy" maxlength="30" style="flex:1; min-width:0" aria-label="Other allergy"
                     @keydown.enter.prevent="addAllergy">
              <button type="button" :disabled="!customAllergy.trim()" @click="addAllergy">Add</button>
            </div>
            <div class="row" style="margin-top:.5rem">
              <label for="servings" style="margin:0">Servings</label>
              <select id="servings" v-model.number="servings" style="width:auto"><option v-for="n in 8" :key="n" :value="n">{{ n }}</option></select>
            </div>
            <p class="small muted" style="margin:.5rem 0 0">When ready, click the preparation counter to cook.</p>
          </form>

          <!-- The critic's meter (suspense only), above the judging table. -->
          <div v-if="meter.phase !== 'off' && served" class="scene-card" :style="at('station', 'judging', 0.4, 'above').style"
               role="status" style="width:min(300px, calc(100% - 16px)); text-align:center">
            <h3>{{ meter.phase === 'spinning' ? 'The critic is deciding…' : `Critic: ${score}/10` }}</h3>
            <div class="meter" aria-hidden="true"><div class="meter-fill" :style="{ width: `${meter.needle * 10}%` }" /></div>
            <p v-if="meter.phase === 'done'" class="small" style="margin:.5rem 0 0"><strong>Served!</strong> {{ served.recipe.title }}</p>
            <button v-if="meter.phase === 'spinning'" type="button" class="small" @click="settle">Skip</button>
          </div>

          <!-- The result at the plating station. -->
          <div v-if="card === 'result' && finished && meter.phase !== 'spinning'" class="scene-card" :style="at('station', 'plating', 0.5, 'above').style"
               role="group" aria-label="Your order">
            <button type="button" class="close" aria-label="Close" @click="card = ''">×</button>
            <template v-if="served">
              <h3>{{ served.recipe.title }}</h3>
              <p class="small"><span class="badge good">Critic {{ score }}/10</span> <em>“{{ served.verdict?.comment }}”</em></p>
            </template>
            <template v-else>
              <h3 style="color:var(--bad)">{{ order.status === 'refused' ? 'Not served' : 'The order failed' }}</h3>
              <p class="small">{{ order.reason }}</p>
            </template>
            <p v-if="setAside.length" class="small muted">Set aside by the pantry check: {{ setAside.join(', ') }}.</p>
            <div class="row">
              <button type="button" class="small" @click="recipeDialog = true">{{ served ? 'Recipe and attempts' : 'Attempts' }}</button>
              <button type="button" class="primary small" @click="newOrder">New order</button>
            </div>
          </div>

          <div class="scene-actions">
            <p v-if="nudge" class="notice small" role="status" style="margin:0">{{ nudge }}</p>
            <button v-if="fridgeOpen" type="button" class="primary" @click="backToKitchen">← Back to the kitchen</button>
            <button v-else-if="finished && card !== 'result' && meter.phase !== 'spinning'" type="button" class="primary" @click="card = 'result'">Show the result</button>
            <p v-if="uncertain" class="notice wait small" role="status" style="margin:0; max-width:46ch">
              The connection dropped while sending, so we cannot tell whether the kitchen took your order. It is not sent
              again automatically: if you cook again while a dish is cooking, the kitchen will say so.</p>
            <p v-if="stalled" class="notice wait small" style="margin:0">We stopped checking for now.
              <button type="button" class="small" @click="checkAgain">Check again</button></p>
          </div>
        </template>
      </GameScene>
    </template>

    <div v-if="recipeDialog && order" class="scene-dialog" role="dialog" aria-modal="true" aria-labelledby="rd-title">
      <button type="button" class="close small" @click="recipeDialog = false">Close</button>
      <h2 id="rd-title">{{ served ? served.recipe.title : 'Your order' }}</h2>
      <p class="small muted">Ingredients asked: {{ order.request?.ingredients?.join(', ') }}<span v-if="order.request?.allergies?.length"> · avoiding {{ order.request.allergies.join(', ') }}</span>
        · {{ order.request?.servings }} servings</p>
      <template v-if="served">
        <h3>Ingredients</h3><ul class="small"><li v-for="(i, n) in served.recipe.ingredients" :key="n">{{ i }}</li></ul>
        <h3>Steps</h3><ol class="small"><li v-for="(step, n) in served.recipe.steps" :key="n">{{ step }}</li></ol>
        <p class="small muted">{{ served.nutrition.calories_per_serving }} kcal per serving · {{ served.nutrition.tip }}</p>
      </template>
      <div v-if="order.rounds?.length">
        <h3>Attempts</h3>
        <table>
          <thead><tr><th>Try</th><th>Dish</th><th>Score</th><th>Critic</th></tr></thead>
          <tbody><tr v-for="round in order.rounds" :key="round.attempt">
            <td>{{ round.attempt }}</td><td>{{ round.recipe.title }}</td><td>{{ round.verdict?.score ?? '–' }}</td>
            <td class="small">{{ round.allergy?.length ? `Refused: contains ${round.allergy.join(', ')}` : (round.verdict?.improvement || round.verdict?.comment) }}</td>
          </tr></tbody>
        </table>
      </div>
      <p class="small muted">The critic scores 1 to 10; seven or more is served, otherwise the chef tries again (at most twice). Allergies are checked by code: a dish holding one of yours is never served.</p>
      <LeaderboardTable ref="board" game="kitchen" compact />
    </div>
  </GameShell>
</template>
