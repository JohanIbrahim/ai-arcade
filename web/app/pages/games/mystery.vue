<script setup lang="ts">
// Midnight Mansion. One controller (useMystery) drives the 3D stage and the HTML panel: both show the
// same public state and send the same commands. The scene only changes what is SELECTED; every command (ask,
// search, files, accuse, confirm) is an explicit button press or form submit in the HTML below.
const { game, busy, pending, streaming, streamingFor, resume, start, ask, search, files, accuse, confirm, forget } = useMystery()
const { prefs, reducedMotion, failure, reportFailure } = useGraphics()
watch(failure, (now) => { if (now) sceneReady.value = false })
const suspect = ref('s1')
const room = ref('')
const desk = ref(false)
const searchingRoom = ref('')
const scene = ref<{ resetCamera: () => void } | null>(null)
const sceneReady = ref(false)
const questionBox = ref<HTMLInputElement | null>(null)
const filesBox = ref<HTMLInputElement | null>(null)
const roomButtons = ref<HTMLElement | null>(null)
const accuseButton = ref<HTMLButtonElement | null>(null)
const accuseFirst = ref<HTMLSelectElement | null>(null)
const verdictCard = ref<HTMLElement | null>(null)
const confirmCard = ref<HTMLElement | null>(null)
const question = ref('')
const query = ref('')
const accusing = ref(false)
const pick = reactive({ suspect: '', weapon: '' })
const board = ref<{ load: () => void } | null>(null)
const chat = ref<HTMLElement | null>(null)
const opening = ref(true)
const hovered = ref<{ kind: string, id: string, label: string, disabled?: boolean } | null>(null)
const following = ref(true) // the transcript follows new lines unless the player scrolled up to read

// Resume the saved case; create one only when there is none. Mounting or remounting the 3D view never does.
onMounted(async () => {
  try {
    await resume()
    if (!game.value) await start()
  } finally {
    opening.value = false
  }
})

const finished = computed(() => ['won', 'lost'].includes(game.value?.status))
const confirming = computed(() => game.value?.status === 'confirming')
const locked = computed(() => busy.value || finished.value || confirming.value)
const suspectName = (id: string) => game.value?.suspects.find((s: any) => s.id === id)?.name ?? id
const roomOf = (id: string) => game.value?.rooms.find((r: any) => r.id === id)
const selectedRoom = computed(() => roomOf(room.value))
const focus = computed(() => ({ suspect: room.value || desk.value ? '' : suspect.value, room: room.value, desk: desk.value,
  pending: pending.value === 'search' ? searchingRoom.value : '',
  hover: hovered.value ? `${hovered.value.kind}:${hovered.value.id}` : '' }))
const selectionName = computed(() => selectedRoom.value?.name ?? (desk.value ? 'Case files desk' : suspectName(suspect.value)))
// The label inside the 3D view: what the mouse is over and what a click would do, else the current selection.
const sceneHint = computed(() => {
  const h = hovered.value
  if (h) {
    if (h.disabled) return `${h.label.replace(/^\w+: /, '')}: ${finished.value ? 'the case is closed' : 'answer the confirmation first'}`
    const what = h.kind === 'room' ? (roomOf(h.id)?.searched ? 'select (already searched)' : 'select, then Search')
      : h.kind === 'files' ? 'open the case files' : 'question this suspect'
    return `${h.label.replace(/^\w+: /, '')}: click to ${what}`
  }
  return `Selected: ${selectionName.value}`
})
const weaponName = (id: string) => game.value?.weapons.find((w: any) => w.id === id)?.name ?? id
const searchedCount = computed(() => game.value?.rooms.filter((r: any) => r.searched).length ?? 0)
const pendingLabel = computed(() => ({ ask: 'Waiting for an answer', search: 'Searching the room',
  files: 'Reading the case files', accuse: 'Making the accusation', confirm: 'Settling the accusation',
  start: 'Opening a new case' } as Record<string, string>)[pending.value ?? ''] ?? '')

// Screen readers hear each finished line once (who said what), never every streamed word: the transcript itself
// is not a live region, this short status is.
const announce = ref('')
watch(() => game.value?.history?.length ?? 0, (now, before) => {
  if (!before || now <= before) return
  const line = game.value.history[now - 1]
  announce.value = line ? `${line.who}: ${line.text}` : ''
})
watch(() => [game.value?.history?.length, streaming.value], async () => {
  await nextTick()
  if (chat.value && following.value) chat.value.scrollTop = chat.value.scrollHeight
})
function onChatScroll() {
  const el = chat.value
  if (el) following.value = el.scrollHeight - el.scrollTop - el.clientHeight < 40
}
function jumpToLatest() {
  following.value = true
  if (chat.value) chat.value.scrollTop = chat.value.scrollHeight
}
// When the case ends, show the verdict, move focus to it and refresh the leaderboard (the server's points).
watch(finished, async (now) => {
  if (!now) return
  await nextTick()
  verdictCard.value?.focus()
  setTimeout(() => board.value?.load(), 800)
})
watch(confirming, async (now) => {
  if (!now) return
  await nextTick()
  confirmCard.value?.querySelector<HTMLElement>('button:last-child')?.focus() // the safe choice
})

// The text box is cleared only when the command really went through; a refused or failed one keeps the text.
async function sendQuestion() {
  const text = question.value.trim()
  if (!text) return
  if (await ask(suspect.value, text) === 'done') question.value = ''
}
async function sendQuery() {
  const text = query.value.trim()
  if (!text) return
  if (await files(text) === 'done') query.value = ''
}
async function searchRoom(id: string) {
  if (!id || roomOf(id)?.searched) return
  room.value = id
  searchingRoom.value = id
  try {
    await search(id)
  } finally {
    searchingRoom.value = ''
  }
}

async function openAccusation() {
  accusing.value = true
  if (!pick.suspect) pick.suspect = suspect.value
  await nextTick()
  accuseFirst.value?.focus()
}
async function closeAccusation() {
  accusing.value = false
  await nextTick()
  accuseButton.value?.focus()
}
async function makeAccusation() {
  accusing.value = false
  await accuse(pick.suspect, pick.weapon) // the server answers with status 'confirming': the confirm card opens
}
async function answerConfirm(yes: boolean) {
  const result = await confirm(yes)
  if (!yes && result === 'done') {
    await nextTick()
    accuseButton.value?.focus()
  }
}
async function newCase() {
  forget()
  room.value = ''
  desk.value = false
  pick.suspect = ''
  pick.weapon = ''
  await start()
}

// The scene and the "In the scene" buttons only change what is selected; they never send anything.
function onPick(target: { kind: string, id: string }) {
  if (target.kind === 'suspect') {
    suspect.value = target.id
    desk.value = false
    room.value = ''
    questionBox.value?.focus({ preventScroll: true })
  } else if (target.kind === 'room') {
    room.value = target.id
    desk.value = false
  } else if (target.kind === 'files') {
    desk.value = true
    room.value = ''
    filesBox.value?.focus({ preventScroll: true })
  }
}
function onSceneFailed(reason: string) {
  sceneReady.value = false
  reportFailure(reason)
}
const kind = (who: string) => who === 'detective' ? 'detective' : (who === 'narrator' || who === 'files') ? who : 'suspect'
</script>

<template>
  <GameShell game="mystery" title="Midnight Mansion" :can-reset="sceneReady" @reset="scene?.resetCamera()">
    <template #hud>
      <template v-if="game">
        <span class="badge">Questions {{ game.questions_left }}</span>
        <span class="badge">Rooms {{ searchedCount }}/{{ game.rooms.length }}</span>
        <span class="badge">Clues {{ game.clues.length }}</span>
        <span :class="['badge', game.status === 'won' ? 'good' : game.status === 'lost' ? 'bad' : '']">
          {{ game.status === 'confirming' ? 'Confirm?' : game.status }}</span>
        <span v-if="pendingLabel" class="badge dots" role="status">{{ pendingLabel }}</span>
      </template>
    </template>
    <template #stage>
      <GameScene v-if="game" ref="scene" game="mystery" :state="game" :focus="focus" :quality="prefs.quality"
                 :reduced-motion="reducedMotion" label="Ravensworth Manor: rooms, suspects and the case-file desk"
                 :hint="sceneReady ? sceneHint : ''" @hover="hovered = $event"
                 @pick="onPick" @ready="sceneReady = true" @failed="onSceneFailed" />
      <p v-else class="stage-wait muted dots">Opening the case</p>
    </template>
    <template #panel>
    <p v-if="!game && opening" class="muted dots">Opening the case</p>
    <div v-else-if="!game" class="card">
      <p>The case could not be opened.</p>
      <button class="primary" :disabled="busy" @click="newCase">Try again</button>
    </div>
    <template v-else>
        <div class="card objective" aria-label="Case status">
          <h2 style="margin-top:0">{{ game.title }}</h2>
          <p class="muted">{{ game.intro }}</p>
          <p class="small" style="margin:0">
            <strong>Objective:</strong> find who did it and with what. Question suspects, search rooms and read the
            case files, then make one accusation.
          </p>
          <p class="small muted" style="margin:.4rem 0 0">Questions left: {{ game.questions_left }} · rooms searched:
            {{ searchedCount }} of {{ game.rooms.length }} · clues: {{ game.clues.length }}</p>
        </div>

        <div class="stack">
          <div class="scene-objects" role="group" aria-label="In the scene">
            <span class="small muted">In the scene:</span>
            <button v-for="s in game.suspects" :key="s.id" type="button" :class="{ chosen: suspect === s.id && !room && !desk }"
                    :aria-pressed="suspect === s.id && !room && !desk" @click="onPick({ kind: 'suspect', id: s.id })">{{ s.name }}</button>
            <button v-for="r in game.rooms" :key="r.id" type="button" :class="{ chosen: room === r.id }"
                    :aria-pressed="room === r.id" @click="onPick({ kind: 'room', id: r.id })">{{ r.name }}<span v-if="r.searched"> ✓</span></button>
            <button type="button" :class="{ chosen: desk }" :aria-pressed="desk" @click="onPick({ kind: 'files', id: 'desk' })">Case files desk</button>
          </div>
          <div class="card selection" aria-live="polite">
            <p v-if="finished" class="small muted" style="margin:0 0 .4rem">The case is closed: the scene is for looking only.</p>
            <p v-else-if="confirming" class="small muted" style="margin:0 0 .4rem">Answer “Are you sure?” first.</p>
            <template v-if="selectedRoom">
              <strong>{{ selectedRoom.name }}</strong>
              <span v-if="selectedRoom.searched" class="small muted"> · already searched: its clues are in your notebook.</span>
              <div class="row" style="margin-top:.5rem">
                <button class="primary" :disabled="locked || selectedRoom.searched" @click="searchRoom(selectedRoom.id)">
                  {{ searchingRoom === selectedRoom.id ? 'Searching…' : `Search the ${selectedRoom.name}` }}</button>
              </div>
            </template>
            <template v-else-if="desk">
              <strong>Case files desk</strong>
              <span class="small muted"> · type a search in Case files below (police notes, coroner report, ledger).</span>
            </template>
            <template v-else>
              <strong>{{ suspectName(suspect) }}</strong>
              <span class="small muted"> · type your question in Interrogation below. Click a room to search it.</span>
            </template>
          </div>
        </div>

        <div v-if="confirming && game.pending" ref="confirmCard" class="card notice wait" role="alertdialog" aria-labelledby="confirm-title">
          <h3 id="confirm-title">Are you sure?</h3>
          <p>{{ game.pending.question }}</p>
          <div class="row">
            <button class="danger" :disabled="busy" @click="answerConfirm(true)">Yes, accuse</button>
            <button :disabled="busy" @click="answerConfirm(false)">No, step back</button>
          </div>
        </div>

        <div v-if="finished" ref="verdictCard" tabindex="-1" :class="['card', 'notice', game.status === 'won' ? 'ok' : 'error']">
          <h3>{{ game.status === 'won' ? 'Case solved!' : 'The killer walks free.' }}</h3>
          <p>{{ game.history[game.history.length - 1]?.text }}</p>
          <p class="small muted">Questions used: {{ game.questions_used }}. The result has been sent to the leaderboard (see your rank).</p>
          <div class="row">
            <button class="primary" :disabled="busy" @click="newCase">Start a new case</button>
            <NuxtLink to="/games/mystery/leaderboard">Full leaderboard</NuxtLink>
          </div>
        </div>

        <div class="card">
          <h3>Interrogation</h3>
          <p class="sr-only" role="status">{{ announce }}</p>
          <div ref="chat" class="chat" tabindex="0" aria-label="Transcript" @scroll="onChatScroll">
            <p v-if="!game.history.length" class="muted">Pick a suspect and ask your first question.</p>
            <div v-for="(line, index) in game.history" :key="index" :class="['bubble', kind(line.who)]">
              <span class="who">{{ line.who }}</span>{{ line.text }}
            </div>
            <div v-if="streaming" class="bubble suspect"><span class="who">{{ suspectName(streamingFor) }}</span>{{ streaming }}</div>
            <div v-else-if="pending === 'ask'" class="bubble narrator dots">Thinking</div>
          </div>
          <button v-if="!following" type="button" class="small" style="margin-top:.4rem" @click="jumpToLatest">Jump to the latest line ↓</button>
          <form class="row" style="margin-top:.8rem" @submit.prevent="sendQuestion">
            <select v-model="suspect" style="width:auto" aria-label="Suspect" :disabled="finished">
              <option v-for="s in game.suspects" :key="s.id" :value="s.id">{{ s.name }}</option>
            </select>
            <input ref="questionBox" v-model="question" maxlength="200" placeholder="Ask a question (up to 200 characters)" style="flex:1; min-width:200px"
                   :disabled="locked || game.questions_left === 0" aria-label="Question">
            <button class="primary" :disabled="locked || !question.trim() || game.questions_left === 0">Ask</button>
          </form>
          <p v-if="game.questions_left === 0 && !finished" class="small muted">No questions left: search, read the files, or accuse.</p>
        </div>

        <div class="card">
          <h3>Search a room</h3>
          <div ref="roomButtons" class="row">
            <button v-for="r in game.rooms" :key="r.id" :data-room="r.id" :disabled="locked || r.searched"
                    :class="{ chosen: r.searched }" :aria-label="r.searched ? `${r.name} (already searched)` : `Search the ${r.name}`"
                    @click="searchRoom(r.id)">
              {{ r.name }}<span v-if="r.searched" class="small"> ✓ searched</span><span v-else-if="searchingRoom === r.id" class="small"> …</span>
            </button>
          </div>
        </div>

        <div class="card">
          <h3>Case files</h3>
          <form class="row" @submit.prevent="sendQuery">
            <input ref="filesBox" v-model="query" maxlength="200" placeholder="Search the police notes, coroner report and ledger" style="flex:1"
                   :disabled="locked" aria-label="Case file search">
            <button :disabled="locked || !query.trim()">Search files</button>
          </form>
        </div>
        <div class="card">
          <h3>Suspects</h3>
          <div v-for="s in game.suspects" :key="s.id" class="small" style="margin-bottom:.5rem">
            <strong>{{ s.name }}</strong> <span class="muted">· {{ s.role }}</span><br><span class="muted">{{ s.alibi }}</span>
          </div>
        </div>
        <div class="card">
          <h3>Notebook</h3>
          <h4 class="small muted" style="margin:.2rem 0">Rooms</h4>
          <ul class="small notebook-rooms">
            <li v-for="r in game.rooms" :key="r.id">{{ r.searched ? '✓' : '○' }} {{ r.name }}
              <span class="muted">{{ r.searched ? 'searched' : 'not searched yet' }}</span></li>
          </ul>
          <h4 class="small muted" style="margin:.6rem 0 .2rem">Clues found ({{ game.clues.length }})</h4>
          <p v-if="!game.clues.length" class="muted small">None yet. Search the rooms to find clues.</p>
          <ol class="small" style="padding-left:1.3rem; margin:0"><li v-for="(clue, i) in game.clues" :key="i" style="margin-bottom:.3rem">{{ clue }}</li></ol>
          <button ref="accuseButton" class="danger" style="margin-top:.8rem" :disabled="locked" @click="openAccusation">Accuse…</button>
        </div>
        <details class="card help">
          <summary>Controls and help</summary>
          <ul class="small">
            <li><strong>3D view:</strong> drag to turn the camera, scroll or pinch to zoom, click a person, room or the desk to
              select it. Reset camera returns to the start.</li>
            <li><strong>Without a mouse:</strong> use the “In the scene” buttons, then the panels; Tab moves between them,
              Enter sends, Escape closes the accusation.</li>
            <li>Nothing is sent until you press Ask, Search, Search files, Accuse or confirm. One action runs at a time.</li>
            <li>You have a limited number of questions. A wrong accusation ends the case.</li>
          </ul>
        </details>
        <div class="card"><LeaderboardTable ref="board" game="mystery" compact /></div>
    </template>
    </template>

    <div v-if="accusing && game" class="modal-back" @click.self="closeAccusation" @keydown.esc="closeAccusation">
      <form class="card modal" role="dialog" aria-modal="true" aria-labelledby="acc-title" @submit.prevent="makeAccusation">
        <h2 id="acc-title">Make an accusation</h2>
        <p class="muted small">You will be asked to confirm. A wrong accusation ends the case.</p>
        <div class="field"><label for="acc-s">Who did it?</label>
          <select id="acc-s" ref="accuseFirst" v-model="pick.suspect" required><option value="" disabled>Choose a suspect</option>
            <option v-for="s in game.suspects" :key="s.id" :value="s.id">{{ s.name }}</option></select></div>
        <div class="field"><label for="acc-w">With what?</label>
          <select id="acc-w" v-model="pick.weapon" required><option value="" disabled>Choose a weapon</option>
            <option v-for="w in game.weapons" :key="w.id" :value="w.id">{{ w.name }}</option></select></div>
        <p v-if="pick.suspect && pick.weapon" class="small review" role="status">
          You will accuse <strong>{{ suspectName(pick.suspect) }}</strong> with <strong>{{ weaponName(pick.weapon) }}</strong>.
        </p>
        <div class="row" style="margin-top:1rem">
          <button class="danger" :disabled="busy || !pick.suspect || !pick.weapon">Accuse</button>
          <button type="button" @click="closeAccusation">Cancel</button>
        </div>
      </form>
    </div>
  </GameShell>
</template>
