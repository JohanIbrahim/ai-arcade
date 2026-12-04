<script setup lang="ts">
const { order, busy, cooking, resume, submit, clear, stop } = useKitchen()
const items = ref<string[]>([])
const entry = ref('')
const allergies = ref<string[]>([])
const customAllergy = ref('')
const servings = ref(2)
const board = ref<{ load: () => void } | null>(null)
const MAX = 12
const STAGES = ['inspecting', 'cooking', 'judging', 'done']

onMounted(resume)
onBeforeUnmount(stop)
watch(() => order.value?.status, (now) => { if (now === 'served' || now === 'refused') setTimeout(() => board.value?.load(), 800) })

function addItem() {
  for (const part of entry.value.split(',')) {
    const item = part.trim().toLowerCase().slice(0, 30)
    if (item && !items.value.includes(item) && items.value.length < MAX) items.value.push(item)
  }
  entry.value = ''
}
function addAllergy() {
  const name = customAllergy.value.trim().toLowerCase().slice(0, 30)
  if (name && !allergies.value.includes(name)) allergies.value.push(name)
  customAllergy.value = ''
}
async function cook() {
  if (entry.value.trim()) addItem()
  try { await submit(items.value, allergies.value, servings.value) } catch {}
}
function stageClass(stage: string) {
  const now = order.value?.stage
  if (order.value?.status && ['served', 'refused', 'failed'].includes(order.value.status)) return 'done'
  const at = STAGES.indexOf(now), mine = STAGES.indexOf(stage)
  return mine < at ? 'done' : mine === at ? 'now' : ''
}
</script>

<template>
  <GameFrame>
    <div class="row spread">
      <NuxtLink to="/">← Back to games</NuxtLink>
      <NuxtLink to="/games/kitchen/leaderboard">Full leaderboard</NuxtLink>
    </div>
    <h1 style="margin-top:.6rem">Fridge Wars</h1>
    <div class="game-layout">
      <section class="stack">
        <form v-if="!order" class="card" @submit.prevent="cook">
          <h2>What is in your fridge?</h2>
          <p class="muted small">Up to {{ MAX }} ingredients. A pantry inspector, a chef, a nutritionist and a critic take it from there.</p>
          <div class="row">
            <input v-model="entry" placeholder="e.g. chicken breast, garlic, lemon" style="flex:1" maxlength="200"
                   aria-label="Ingredient" @keydown.enter.prevent="addItem">
            <button type="button" :disabled="!entry.trim() || items.length >= MAX" @click="addItem">Add</button>
          </div>
          <div class="row" style="margin-top:.6rem">
            <span v-for="item in items" :key="item" class="tag">{{ item }}
              <button type="button" :aria-label="`Remove ${item}`" @click="items = items.filter(i => i !== item)">×</button></span>
            <span v-if="!items.length" class="muted small">No ingredients yet.</span>
          </div>
          <h3 style="margin-top:1rem">Allergies</h3>
          <div class="row">
            <label v-for="name in ALLERGIES" :key="name" class="row small" style="margin:0">
              <input v-model="allergies" type="checkbox" :value="name" style="width:auto"> {{ name.replace('_', ' ') }}
            </label>
          </div>
          <div class="row" style="margin-top:.5rem">
            <input v-model="customAllergy" placeholder="Other allergy (e.g. sesame)" maxlength="30" style="flex:1"
                   @keydown.enter.prevent="addAllergy">
            <button type="button" :disabled="!customAllergy.trim()" @click="addAllergy">Add allergy</button>
          </div>
          <p v-if="allergies.length" class="small">Avoiding: {{ allergies.join(', ') }}</p>
          <div class="row" style="margin-top:1rem">
            <label for="servings" style="margin:0">Servings</label>
            <select id="servings" v-model.number="servings" style="width:auto"><option v-for="n in 8" :key="n" :value="n">{{ n }}</option></select>
            <span class="spacer" />
            <button class="primary" :disabled="busy || (!items.length && !entry.trim())">Cook it</button>
          </div>
        </form>

        <div v-else class="card">
          <div class="row spread">
            <h2>Your order</h2>
            <button v-if="!cooking" class="primary" @click="clear">New order</button>
          </div>
          <div class="steps" style="margin:.4rem 0 1rem">
            <span v-for="stage in STAGES.slice(0, 3)" :key="stage" :class="stageClass(stage)">{{ stage }}</span>
            <span :class="['served', 'refused', 'failed'].includes(order.status) ? 'now' : ''">{{ ['served', 'refused', 'failed'].includes(order.status) ? order.status : 'served / refused' }}</span>
          </div>
          <p v-if="cooking" class="muted dots">The kitchen is {{ order.stage }}</p>
          <p class="small muted">Ingredients: {{ order.request?.ingredients?.join(', ') }}<span v-if="order.request?.allergies?.length"> · avoiding {{ order.request.allergies.join(', ') }}</span></p>
          <p v-if="order.usable && order.usable.length !== order.request?.ingredients?.length" class="small">
            Used after the pantry check: {{ order.usable.join(', ') || 'nothing' }}</p>
          <div v-if="order.status === 'refused' || order.status === 'failed'" class="notice error">{{ order.reason }}</div>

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
            <h3 style="margin-top:1rem">Rounds</h3>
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
      </section>
      <aside class="stack">
        <div class="card small">
          <h3>How it works</h3>
          <p>The critic scores 1 to 10. Seven or more is served. Below that the chef gets the critic's note and tries again, at most twice.</p>
          <p class="muted">Allergies are checked by code, not by the AI: a dish holding one of yours is never served.</p>
        </div>
        <div class="card"><LeaderboardTable ref="board" game="kitchen" compact /></div>
      </aside>
    </div>
  </GameFrame>
</template>
