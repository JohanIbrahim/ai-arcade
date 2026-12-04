<script setup lang="ts">
const { game, busy, streaming, resume, start, ask, search, files, accuse, confirm, forget } = useMystery()
const suspect = ref('s1')
const question = ref('')
const query = ref('')
const accusing = ref(false)
const pick = reactive({ suspect: '', weapon: '' })
const board = ref<{ load: () => void } | null>(null)
const chat = ref<HTMLElement | null>(null)

onMounted(async () => {
  await resume()
  if (!game.value) await start()
})

const finished = computed(() => ['won', 'lost'].includes(game.value?.status))
const suspectName = (id: string) => game.value?.suspects.find((s: any) => s.id === id)?.name ?? id
watch(() => [game.value?.history?.length, streaming.value], async () => {
  await nextTick()
  if (chat.value) chat.value.scrollTop = chat.value.scrollHeight
})
watch(finished, (now) => { if (now) setTimeout(() => board.value?.load(), 800) })

async function sendQuestion() {
  const text = question.value.trim()
  if (!text) return
  question.value = ''
  await ask(suspect.value, text)
}
async function sendQuery() {
  const text = query.value.trim()
  if (!text) return
  query.value = ''
  await files(text)
}
async function makeAccusation() {
  accusing.value = false
  await accuse(pick.suspect, pick.weapon)
}
async function newCase() {
  forget()
  await start()
}
const kind = (who: string) => who === 'detective' ? 'detective' : (who === 'narrator' || who === 'files') ? who : 'suspect'
</script>

<template>
  <div>
    <div class="row spread">
      <NuxtLink to="/">← Back to games</NuxtLink>
      <NuxtLink to="/games/mystery/leaderboard">Full leaderboard</NuxtLink>
    </div>
    <h1 style="margin-top:.6rem">Midnight Mansion</h1>
    <p v-if="!game" class="muted dots">Opening the case</p>
    <div v-else class="game-layout">
      <section class="stack">
        <div class="card">
          <h2>{{ game.title }}</h2>
          <p class="muted">{{ game.intro }}</p>
          <div class="row small">
            <span class="badge">Questions left: {{ game.questions_left }}</span>
            <span class="badge">Model steps left: {{ game.steps_left }}</span>
            <span :class="['badge', game.status === 'won' ? 'good' : game.status === 'lost' ? 'bad' : '']">{{ game.status }}</span>
          </div>
        </div>

        <div v-if="game.status === 'confirming' && game.pending" class="card notice wait">
          <h3>Are you sure?</h3>
          <p>{{ game.pending.question }}</p>
          <div class="row">
            <button class="danger" :disabled="busy" @click="confirm(true)">Yes, accuse</button>
            <button :disabled="busy" @click="confirm(false)">No, step back</button>
          </div>
        </div>

        <div v-if="finished" :class="['card', 'notice', game.status === 'won' ? 'ok' : 'error']">
          <h3>{{ game.status === 'won' ? 'Case solved!' : 'The killer walks free.' }}</h3>
          <p>{{ game.history[game.history.length - 1]?.text }}</p>
          <button class="primary" :disabled="busy" @click="newCase">Start a new case</button>
        </div>

        <div class="card">
          <h3>Interrogation</h3>
          <div ref="chat" class="chat" aria-live="polite">
            <p v-if="!game.history.length" class="muted">Pick a suspect and ask your first question.</p>
            <div v-for="(line, index) in game.history" :key="index" :class="['bubble', kind(line.who)]">
              <span class="who">{{ line.who }}</span>{{ line.text }}
            </div>
            <div v-if="streaming" class="bubble suspect"><span class="who">{{ suspectName(suspect) }}</span>{{ streaming }}</div>
            <div v-else-if="busy" class="bubble narrator dots">Thinking</div>
          </div>
          <form class="row" style="margin-top:.8rem" @submit.prevent="sendQuestion">
            <select v-model="suspect" style="width:auto" aria-label="Suspect" :disabled="finished">
              <option v-for="s in game.suspects" :key="s.id" :value="s.id">{{ s.name }}</option>
            </select>
            <input v-model="question" maxlength="200" placeholder="Ask a question (up to 200 characters)" style="flex:1; min-width:200px"
                   :disabled="busy || finished || game.status === 'confirming' || game.questions_left === 0" aria-label="Question">
            <button class="primary" :disabled="busy || !question.trim() || finished || game.status === 'confirming'">Ask</button>
          </form>
        </div>

        <div class="card">
          <h3>Search a room</h3>
          <div class="row">
            <button v-for="room in game.rooms" :key="room.id" :disabled="busy || finished || game.status === 'confirming'"
                    :class="{ chosen: room.searched }" @click="search(room.id)">
              {{ room.name }}<span v-if="room.searched" class="small">✓</span>
            </button>
          </div>
        </div>

        <div class="card">
          <h3>Case files</h3>
          <form class="row" @submit.prevent="sendQuery">
            <input v-model="query" maxlength="200" placeholder="Search the police notes, coroner report and ledger" style="flex:1"
                   :disabled="busy || finished || game.status === 'confirming'" aria-label="Case file search">
            <button :disabled="busy || !query.trim() || finished">Search files</button>
          </form>
        </div>
      </section>

      <aside class="stack">
        <div class="card">
          <h3>Suspects</h3>
          <div v-for="s in game.suspects" :key="s.id" class="small" style="margin-bottom:.5rem">
            <strong>{{ s.name }}</strong> <span class="muted">· {{ s.role }}</span><br><span class="muted">{{ s.alibi }}</span>
          </div>
        </div>
        <div class="card">
          <h3>Clues found</h3>
          <p v-if="!game.clues.length" class="muted small">Search the rooms to find clues.</p>
          <ul class="small" style="padding-left:1.1rem; margin:0"><li v-for="(clue, i) in game.clues" :key="i">{{ clue }}</li></ul>
          <button class="danger" style="margin-top:.8rem" :disabled="busy || finished || game.status === 'confirming'"
                  @click="accusing = true">Accuse…</button>
        </div>
        <div class="card"><LeaderboardTable ref="board" game="mystery" compact /></div>
      </aside>
    </div>

    <div v-if="accusing && game" class="modal-back" @click.self="accusing = false">
      <form class="card modal" @submit.prevent="makeAccusation">
        <h2>Make an accusation</h2>
        <p class="muted small">You will be asked to confirm. A wrong accusation ends the case.</p>
        <div class="field"><label for="acc-s">Who did it?</label>
          <select id="acc-s" v-model="pick.suspect" required><option value="" disabled>Choose a suspect</option>
            <option v-for="s in game.suspects" :key="s.id" :value="s.id">{{ s.name }}</option></select></div>
        <div class="field"><label for="acc-w">With what?</label>
          <select id="acc-w" v-model="pick.weapon" required><option value="" disabled>Choose a weapon</option>
            <option v-for="w in game.weapons" :key="w.id" :value="w.id">{{ w.name }}</option></select></div>
        <div class="row" style="margin-top:1rem">
          <button class="danger" :disabled="!pick.suspect || !pick.weapon">Accuse</button>
          <button type="button" @click="accusing = false">Cancel</button>
        </div>
      </form>
    </div>
  </div>
</template>
