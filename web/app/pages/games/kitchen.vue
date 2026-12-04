<script setup lang="ts">
// Fridge Wars. One controller (useKitchen) drives the 3D stage and the HTML panel: both show the same
// ingredient list and the same job. The scene only edits the local ingredient list or moves focus; Cook is the
// one button that sends an order. Everything the service decides (usable ingredients, allergy refusal, score,
// retries, served or refused) is shown from its reply, never worked out here.
const { order, busy, cooking, uncertain, stalled, resume, checkAgain, submit, clear } = useKitchen()
const { prefs, reducedMotion, failure, reportFailure } = useGraphics()
watch(failure, (now) => { if (now) sceneReady.value = false })
const items = useState<string[]>('kitchen-items', () => [])
const entry = ref('')
const allergies = useState<string[]>('kitchen-allergies', () => [])
const customAllergy = ref('')
const servings = useState<number>('kitchen-servings', () => 2)
const board = ref<{ load: () => void } | null>(null)
const scene = ref<{ resetCamera: () => void } | null>(null)
const sceneReady = ref(false)
const hovered = ref<{ kind: string, id: string, label: string, disabled?: boolean } | null>(null)
const entryBox = ref<HTMLInputElement | null>(null)
const cookButton = ref<HTMLButtonElement | null>(null)
const resultBox = ref<HTMLElement | null>(null)
const MAX = MAX_INGREDIENTS
const STAGES = ['inspecting', 'cooking', 'judging']
const FINAL = ['served', 'refused', 'failed']

onMounted(resume) // GET only: never creates an order
watch(() => order.value?.status, (now) => { if (now === 'served' || now === 'refused') setTimeout(() => board.value?.load(), 800) })

const finished = computed(() => !!order.value && FINAL.includes(order.value.status))
const setAside = computed(() => {
  const asked: string[] = order.value?.request?.ingredients ?? []
  const usable: string[] | undefined = order.value?.usable
  if (!usable || !order.value || order.value.stage === 'inspecting' || order.value.stage === 'queued') return []
  return asked.filter(item => !usable.includes(item))
})
const focus = computed(() => ({ items: items.value, editable: !order.value,
  hover: hovered.value ? `${hovered.value.kind}:${hovered.value.id}` : '' }))
const sceneHint = computed(() => {
  const h = hovered.value
  if (!h) return order.value ? (cooking.value ? `The kitchen is ${order.value.stage}` : `Finished: ${order.value.status}`)
    : `${items.value.length} of ${MAX} ingredients on the tray`
  const name = h.label.replace(/^[^:]+: /, '')
  if (h.disabled) return `${name}: the order is ${cooking.value ? 'cooking' : 'finished'}`
  if (h.kind === 'pantry') return `${name}: click to ${items.value.includes(h.id) ? 'take it back' : 'put it on the tray'}`
  if (h.kind === 'tray') return `${name}: click to take it off the tray`
  return h.label
})

function addItem() {
  for (const part of entry.value.split(',')) {
    const item = part.trim().toLowerCase().slice(0, 30)
    if (item && !items.value.includes(item) && items.value.length < MAX) items.value.push(item)
  }
  entry.value = ''
}
function toggleItem(name: string) {
  if (order.value) return
  if (items.value.includes(name)) items.value = items.value.filter(i => i !== name)
  else if (items.value.length < MAX) items.value.push(name)
}
function addAllergy() {
  const name = customAllergy.value.trim().toLowerCase().slice(0, 30)
  if (name && !allergies.value.includes(name)) allergies.value.push(name)
  customAllergy.value = ''
}
// One order per press; the gate refuses a second press while the first is on its way.
async function cook() {
  if (entry.value.trim()) addItem()
  if (!items.value.length) return
  await submit([...items.value], [...allergies.value], servings.value)
}
function newOrder() {
  clear()
  nextTick(() => entryBox.value?.focus())
}

// Picks only edit the local list or move focus. Nothing here sends a request.
function onPick(pick: { kind: string, id: string }) {
  if (pick.kind === 'pantry') toggleItem(pick.id)
  else if (pick.kind === 'tray') toggleItem(pick.id)
  else if (pick.kind === 'station') {
    if (order.value) resultBox.value?.scrollIntoView({ block: 'nearest', behavior: reducedMotion.value ? 'auto' : 'smooth' })
    else if (pick.id === 'stove') cookButton.value?.focus({ preventScroll: true })
    else entryBox.value?.focus({ preventScroll: true })
  }
}
function onSceneFailed(reason: string) {
  sceneReady.value = false
  reportFailure(reason)
}
function stageClass(stage: string) {
  if (!order.value) return ''
  if (finished.value) {
    // Mark only the stages the service's record shows actually happened (a pantry refusal never cooked).
    const rounds: any[] = order.value.rounds ?? []
    const reached = stage === 'inspecting' || (stage === 'cooking' && rounds.length > 0)
      || (stage === 'judging' && rounds.some(r => r.verdict))
    return reached ? 'done' : 'skipped'
  }
  const at = STAGES.indexOf(order.value.stage === 'queued' ? 'inspecting' : order.value.stage)
  const mine = STAGES.indexOf(stage)
  return mine < at ? 'done' : mine === at ? 'now' : ''
}
</script>

<template>
  <GameShell game="kitchen" title="Fridge Wars" :can-reset="sceneReady" @reset="scene?.resetCamera()">
    <template #hud>
      <span v-if="!order" class="badge">{{ items.length }}/{{ MAX }} ingredients</span>
      <template v-else>
        <span :class="['badge', order.status === 'served' ? 'good' : ['refused', 'failed'].includes(order.status) ? 'bad' : '']">
          {{ finished ? order.status : order.stage === 'queued' ? 'getting ready' : order.stage }}</span>
        <span v-if="order.attempt" class="badge">Attempt {{ order.attempt }}</span>
        <span v-if="order.served" class="badge good">Critic {{ order.served.verdict?.score }}/10</span>
      </template>
    </template>
    <template #stage>
      <GameScene ref="scene" game="kitchen" :state="order" :focus="focus" :quality="prefs.quality"
                 :reduced-motion="reducedMotion" label="The kitchen: fridge and pantry, ingredient tray, preparation counter, stove, plating and judging table"
                 :hint="sceneReady ? sceneHint : ''" @hover="hovered = $event"
                 @pick="onPick" @ready="sceneReady = true" @failed="onSceneFailed" />
    </template>
    <template #panel>

        <form v-if="!order" class="card" @submit.prevent="cook">
          <h2>What is in your fridge?</h2>
          <p class="muted small">Up to {{ MAX }} ingredients. A pantry inspector, a chef, a nutritionist and a critic take it from there.</p>
          <div class="row small pantry" role="group" aria-label="From the pantry">
            <span class="muted">From the pantry:</span>
            <button v-for="name in PANTRY" :key="name" type="button" :class="{ chosen: items.includes(name) }"
                    :aria-pressed="items.includes(name)" :disabled="!items.includes(name) && items.length >= MAX"
                    @click="toggleItem(name)">{{ name }}</button>
          </div>
          <div class="row" style="margin-top:.6rem">
            <input ref="entryBox" v-model="entry" placeholder="Or type anything: e.g. chicken breast, sesame oil" style="flex:1" maxlength="200"
                   aria-label="Ingredient" @keydown.enter.prevent="addItem">
            <button type="button" :disabled="!entry.trim() || items.length >= MAX" @click="addItem">Add</button>
          </div>
          <div class="row" style="margin-top:.6rem" aria-live="polite">
            <span v-for="item in items" :key="item" class="tag">{{ item }}
              <button type="button" :aria-label="`Remove ${item}`" @click="items = items.filter(i => i !== item)">×</button></span>
            <span v-if="!items.length" class="muted small">No ingredients yet.</span>
            <span v-else class="muted small">{{ items.length }} / {{ MAX }}</span>
          </div>
          <h3 style="margin-top:1rem">Allergies</h3>
          <div class="row">
            <label v-for="name in ALLERGIES" :key="name" class="row small" style="margin:0">
              <input v-model="allergies" type="checkbox" :value="name" style="width:auto"> {{ name.replace('_', ' ') }}
            </label>
          </div>
          <div class="row" style="margin-top:.5rem">
            <input v-model="customAllergy" placeholder="Other allergy (e.g. sesame)" maxlength="30" style="flex:1"
                   aria-label="Other allergy" @keydown.enter.prevent="addAllergy">
            <button type="button" :disabled="!customAllergy.trim()" @click="addAllergy">Add allergy</button>
          </div>
          <p v-if="allergies.length" class="small">Avoiding: {{ allergies.join(', ') }}</p>
          <div class="row" style="margin-top:1rem">
            <label for="servings" style="margin:0">Servings</label>
            <select id="servings" v-model.number="servings" style="width:auto"><option v-for="n in 8" :key="n" :value="n">{{ n }}</option></select>
            <span class="spacer" />
            <button ref="cookButton" class="primary" :disabled="busy || (!items.length && !entry.trim())">{{ busy ? 'Sending…' : 'Cook it' }}</button>
          </div>
          <p v-if="uncertain" class="notice wait small" role="status" style="margin-top:.8rem">
            The connection dropped while sending, so we cannot tell whether the kitchen received your order. It is not
            sent again automatically. Your list is kept: if you press Cook and a dish is already cooking, the kitchen
            will say so instead of making a second one.
          </p>
        </form>

        <div v-else ref="resultBox" class="card">
          <div class="row spread">
            <h2>Your order</h2>
            <button v-if="!cooking" class="primary" @click="newOrder">New order</button>
          </div>
          <div class="steps" style="margin:.4rem 0 1rem" aria-label="Kitchen progress">
            <span v-for="stage in STAGES" :key="stage" :class="stageClass(stage)">{{ stage }}</span>
            <span :class="finished ? 'now' : ''">{{ finished ? `finished: ${order.status}` : 'served / refused' }}</span>
          </div>
          <p v-if="cooking" class="muted dots" role="status">The kitchen is {{ order.stage === 'queued' ? 'getting ready' : order.stage }}<template v-if="order.attempt"> (attempt {{ order.attempt }})</template></p>
          <div v-if="stalled" class="notice wait small">
            We stopped checking for now. <button type="button" class="small" @click="checkAgain">Check again</button>
          </div>
          <p class="small muted">Ingredients: {{ order.request?.ingredients?.join(', ') }}<span v-if="order.request?.allergies?.length"> · avoiding {{ order.request.allergies.join(', ') }}</span>
            · {{ order.request?.servings }} servings</p>
          <p v-if="setAside.length" class="small">Set aside by the pantry check (not recognised as food, or unsafe for your allergies):
            <strong>{{ setAside.join(', ') }}</strong>. Used: {{ order.usable.join(', ') || 'nothing' }}.</p>
          <div v-if="order.status === 'refused' || order.status === 'failed'" class="notice error" role="alert">
            <strong>{{ order.status === 'refused' ? 'Not served.' : 'The order failed.' }}</strong> {{ order.reason }}</div>

          <div v-if="order.served" class="card" style="background:var(--panel-2)">
            <div class="row spread"><h3>{{ order.served.recipe.title }}</h3>
              <span class="badge good">Critic: {{ order.served.verdict?.score }}/10</span></div>
            <p class="small"><strong>Ingredients</strong></p>
            <ul class="small"><li v-for="(i, n) in order.served.recipe.ingredients" :key="n">{{ i }}</li></ul>
            <p class="small"><strong>Steps</strong></p>
            <ol class="small"><li v-for="(s, n) in order.served.recipe.steps" :key="n">{{ s }}</li></ol>
            <p class="small muted">{{ order.served.nutrition.calories_per_serving }} kcal per serving · {{ order.served.nutrition.tip }}</p>
            <p class="small"><em>“{{ order.served.verdict?.comment }}”</em></p>
          </div>

          <div v-if="order.rounds?.length">
            <h3 style="margin-top:1rem">Attempts</h3>
            <table>
              <thead><tr><th>Try</th><th>Dish</th><th>Score</th><th>Critic</th></tr></thead>
              <tbody>
                <tr v-for="round in order.rounds" :key="round.attempt">
                  <td>{{ round.attempt }}</td>
                  <td>{{ round.recipe.title }}</td>
                  <td>{{ round.verdict?.score ?? '–' }}</td>
                  <td class="small">{{ round.allergy?.length ? `Refused: contains ${round.allergy.join(', ')}` : (round.verdict?.improvement || round.verdict?.comment) }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
        <div class="card small">
          <h3>How it works</h3>
          <p>The critic scores 1 to 10. Seven or more is served. Below that the chef gets the critic's note and tries again, at most twice.</p>
          <p class="muted">Allergies are checked by code, not by the AI: a dish holding one of yours is never served.</p>
          <p class="muted">In 3D: click pantry items in the fridge to put them on the tray (click again to take them back). The stations light up as the kitchen really works through your order.</p>
        </div>
        <div class="card"><LeaderboardTable ref="board" game="kitchen" compact /></div>
    </template>
  </GameShell>
</template>
