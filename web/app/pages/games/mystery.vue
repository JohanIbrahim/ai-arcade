<script setup lang="ts">
// Midnight Mansion, played inside the scene (Decision 129: in-world text). One controller (useMystery) holds the
// case. Everything the game says is written ON things in the manor, never in floating bubbles or dialogs:
// - the notebook propped on the desk: the interview with a suspect (questions and the streamed reply), Present
//   Evidence, the case files, the clues and rooms, and how to play. Real inputs are aligned under its page while
//   the player inspects it (the camera squares up to it; Esc or "Back to the house" returns);
// - the evidence board: strikes, the accusation (pick, accuse, confirm), failed accusations and the verdict.
// Rulings come from the server (authored rules, Decision 125); this page only shows them. Sounds and the escape
// sequence play once per NEW server event (last_event.seq), never on a reload or a poll.
import { NOTEBOOK_TABS, boardContent, clueLetter, notebookContent, type NotebookTab } from '~/utils/mansionBoards'
import { surfaceText } from '~/utils/surfaces'

const { game, busy, pending, streaming, streamingFor, resume, start, ask, search, files, accuse, confirm, present, forget } = useMystery()
const { prefs, reducedMotion, failure, reportFailure } = useGraphics()
const { play, ambience } = useArcadeAudio()
const stageNotice = useStageNotice()
watch(failure, (now) => { if (now) sceneReady.value = false })

const scene = ref<any>(null)
const sceneReady = ref(false)
const opening = ref(true)
const hovered = ref<{ kind: string, id: string, label: string, disabled?: boolean } | null>(null)
/** The surface the player is inspecting ('' = walking about). */
const view = ref<'' | 'notebook' | 'board'>('')
const tab = ref<NotebookTab>('help')
const suspectId = ref('')
const room = ref('')
const question = ref('')
const query = ref('')
const searchingRoom = ref('')
const pick = reactive({ suspect: '', weapon: '' })
const evidence = reactive({ clue: '', statement: '' })
const confirmingPresent = ref(false)
const pageOf = reactive<Record<string, number | undefined>>({})
const pagesOf = ref<Record<string, number>>({})
const flashlight = ref(false)
const reaction = ref<{ key: string, kind: 'won' | 'lost', accused?: string } | null>(null)
const escape = ref<{ key: string } | null>(null)
const dimmed = ref(false)
const questionBox = ref<HTMLInputElement | null>(null)
const filesBox = ref<HTMLInputElement | null>(null)
const firstControl = ref<HTMLElement | null>(null)
let wantHelp = false
const timers: ReturnType<typeof setTimeout>[] = []
const later = (fn: () => void, ms: number) => { timers.push(setTimeout(fn, ms)) }

// Resume the saved case; create one only when there is none. Mounting or remounting the 3D view never does.
onMounted(async () => {
  ambience('mansion')
  try {
    await resume()
    if (!game.value) await start()
  } finally {
    opening.value = false
  }
})
onBeforeUnmount(() => { for (const t of timers) clearTimeout(t); ambience(null) })

const finished = computed(() => ['won', 'lost'].includes(game.value?.status))
const confirming = computed(() => game.value?.status === 'confirming')
const locked = computed(() => busy.value || finished.value || confirming.value)
const roomOf = (id: string) => game.value?.rooms.find((r: any) => r.id === id)
const searchedCount = computed(() => game.value?.rooms.filter((r: any) => r.searched).length ?? 0)
const pendingLabel = computed(() => ({ ask: 'Waiting for an answer', search: 'Searching the room',
  files: 'Reading the case files', accuse: 'Making the accusation', confirm: 'Settling the accusation',
  present: 'Weighing the evidence', start: 'Opening a new case' } as Record<string, string>)[pending.value ?? ''] ?? '')
const talking = computed(() => streaming.value && streamingFor.value ? streamingFor.value : '')
const statements = computed(() => game.value?.statements ?? [])
const clues = computed(() => game.value?.found_clues ?? [])
const presentQuestion = computed(() => {
  const ci = clues.value.findIndex((c: any) => c.id === evidence.clue)
  const si = statements.value.findIndex((s: any) => s.id === evidence.statement)
  return ci >= 0 && si >= 0 ? `Present clue ${clueLetter(ci)} against statement ${si + 1}?` : ''
})

const notebook = computed(() => notebookContent({ game: game.value, tab: tab.value, suspect: suspectId.value,
  streaming: streaming.value, streamingFor: streamingFor.value, pendingLabel: view.value === 'notebook' ? pendingLabel.value : '',
  notice: stageNotice.line.value, confirmPresent: confirmingPresent.value ? presentQuestion.value : '',
  page: pageOf.notebook, controls: view.value === 'notebook' }))
const boardText = computed(() => boardContent({ game: game.value, notice: view.value === 'notebook' ? null : stageNotice.line.value,
  controls: view.value === 'board', page: pageOf.board }))

const focus = computed(() => ({
  room: room.value,
  suspect: tab.value === 'interview' && view.value === 'notebook' ? suspectId.value : '',
  desk: view.value === 'notebook' && tab.value === 'files',
  prop: view.value,
  pending: pending.value === 'search' ? searchingRoom.value : '',
  hover: hovered.value ? `${hovered.value.kind}:${hovered.value.id}` : '',
  talking: talking.value,
  reaction: reaction.value,
  flashlight: flashlight.value,
  escape: escape.value,
  surfaces: { notebook: notebook.value, board: boardText.value },
}))
// The screen-reader mirror: the text of the surface in view (or the notice).
const mirror = computed(() => view.value === 'notebook' ? surfaceText(notebook.value)
  : view.value === 'board' ? surfaceText(boardText.value) : stageNotice.text.value ? [stageNotice.text.value] : [])

// The short hint at the top of the stage: what the pointer (or keyboard focus) is on and what a click does.
const sceneHint = computed(() => {
  if (view.value) return ''
  const h = hovered.value
  if (h) {
    const name = h.kind === 'suspect' || h.kind === 'room' ? h.label.replace(/^[^:]*:\s*/, '') : h.label.replace(/:.*$/, '')
    if (h.disabled) return `${name}: ${finished.value ? 'the case is closed' : 'answer "Are you sure?" at the board first'}`
    if (h.kind === 'suspect') return `${name}: click or press E to question`
    if (h.kind === 'room') return roomOf(h.id)?.searched ? `${name}: already searched` : `${name}: click or press E to search`
    return h.label
  }
  if (stageNotice.text.value) return stageNotice.text.value
  if (finished.value) return 'The case is closed: see the evidence board.'
  if (confirming.value) return 'Answer at the evidence board: are you sure?'
  return 'WASD to walk, E to use, F for the flashlight. Click a suspect, room, the notebook or the board.'
})

// ---- looking at things ----
async function inspect(which: 'notebook' | 'board', focusField?: () => HTMLElement | null) {
  room.value = ''
  confirmingPresent.value = false
  view.value = which
  scene.value?.inspect(which, which === 'notebook' ? 0.7 : 0.74)
  await nextTick()
  ;(focusField?.() ?? firstControl.value)?.focus({ preventScroll: true })
}
function openNotebook(which: NotebookTab, field?: () => HTMLElement | null) {
  if (tab.value !== which) pageOf.notebook = undefined
  tab.value = which
  return inspect('notebook', field)
}
function openBoard() { pageOf.board = undefined; return inspect('board') }
function leave() {
  view.value = ''
  confirmingPresent.value = false
  scene.value?.flyBack()
}
function setTab(which: NotebookTab) {
  play('click')
  pageOf.notebook = undefined
  tab.value = which
  confirmingPresent.value = false
}
function turnPage(id: string, delta: number) {
  const total = pagesOf.value[id] ?? 1
  const current = Math.min(total - 1, pageOf[id] ?? (id === 'notebook' && ['interview', 'files'].includes(tab.value) ? total - 1 : 0))
  pageOf[id] = Math.max(0, Math.min(total - 1, current + delta))
  play('click')
}
const pageNumber = (id: string) => {
  const total = pagesOf.value[id] ?? 1
  const latest = id === 'notebook' && ['interview', 'files'].includes(tab.value)
  return Math.min(total - 1, pageOf[id] ?? (latest ? total - 1 : 0)) + 1
}

// ---- choosing things in the scene (never sends anything by itself) ----
function onPick(target: { kind: string, id: string }) {
  play('click')
  if (target.kind === 'notebook') { openNotebook(tab.value); return }
  if (target.kind === 'board') { openBoard(); return }
  if (finished.value || confirming.value) return
  if (target.kind === 'suspect') {
    suspectId.value = target.id
    openNotebook('interview', () => questionBox.value)
  } else if (target.kind === 'room') {
    view.value = ''
    room.value = target.id
    scene.value?.flyTo('room', target.id, 4, 6.5)
  } else if (target.kind === 'files') {
    openNotebook('files', () => filesBox.value)
  }
}
function onWalk() {
  if (!busy.value) room.value = ''
}
function closeRoom() {
  room.value = ''
  scene.value?.flyBack()
}

// ---- the commands (the same guarded actions as before) ----
async function sendQuestion() {
  const text = question.value.trim()
  if (!text || !suspectId.value) return
  pageOf.notebook = undefined
  if (await ask(suspectId.value, text) === 'done') question.value = ''
  await nextTick()
  questionBox.value?.focus({ preventScroll: true })
}
async function searchRoom(id: string) {
  if (!id || roomOf(id)?.searched) return
  searchingRoom.value = id
  try {
    if (await search(id) === 'done') {
      play('pop')
      await openNotebook('clues') // what was found is written in the notebook
    }
  } finally {
    searchingRoom.value = ''
  }
}
async function sendQuery() {
  const text = query.value.trim()
  if (!text) return
  pageOf.notebook = undefined
  if (await files(text) === 'done') {
    query.value = ''
    play('whoosh')
  }
}
function askPresent() {
  if (!evidence.clue || !evidence.statement) return
  confirmingPresent.value = true
}
async function doPresent() {
  confirmingPresent.value = false
  pageOf.notebook = 0
  if (await present(evidence.clue, evidence.statement) === 'done') evidence.clue = ''
}
async function makeAccusation() {
  if (!pick.suspect || !pick.weapon) return
  await accuse(pick.suspect, pick.weapon) // the server answers with status 'confirming'
}
async function answerConfirm(yes: boolean) {
  await confirm(yes)
}
async function newCase() {
  for (const t of timers) clearTimeout(t)
  forget()
  view.value = ''
  room.value = ''
  tab.value = 'help'
  suspectId.value = ''
  reaction.value = null
  escape.value = null
  dimmed.value = false
  flashlight.value = false
  pick.suspect = ''
  pick.weapon = ''
  evidence.clue = ''
  evidence.statement = ''
  scene.value?.flyHome()
  await start()
}

// ---- server events: a sound and a reaction once per NEW event (never on a reload or remount) ----
let seenSeq: number | null = null
let seenGame = ''
watch(() => [game.value?.id, game.value?.last_event?.seq] as const, ([id, seq]) => {
  if (!id) return
  if (id !== seenGame) { seenGame = id; seenSeq = seq ?? 0; return } // arrived with the game: history, not news
  if (!seq || (seenSeq !== null && seq <= seenSeq)) return
  seenSeq = seq
  if (!firstTime(`mystery:${id}:event:${seq}`)) return
  const event = game.value.last_event
  if (event.kind === 'evidence') {
    if (event.outcome === 'relevant') play('aha')
    else if (event.outcome === 'irrelevant') play('strike')
    else play('nope')
  } else if (event.kind === 'accusation') {
    if (event.outcome === 'right') {
      play('cheer')
      later(() => play('fanfare'), 500)
      reaction.value = { key: `${id}:${seq}`, kind: 'won', accused: event.suspect }
      if (view.value !== 'board') openBoard()
    } else {
      play('strike')
      reaction.value = { key: `${id}:${seq}`, kind: 'lost' }
    }
  }
  if (event.final) runEscape(`${id}:${seq}`)
})
/** Three strikes: the stage darkens, the camera turns to the board, thunder rolls. Skippable. */
function runEscape(key: string) {
  escape.value = { key }
  dimmed.value = !reducedMotion.value
  if (view.value !== 'board') openBoard()
  play('thunder')
  later(() => play('door'), 1200)
  later(() => play('groan'), 2000)
  later(() => { dimmed.value = false }, reducedMotion.value ? 0 : 3400)
}
function skipEscape() {
  for (const t of timers) clearTimeout(t)
  timers.length = 0
  dimmed.value = false
}

// Present Evidence: forget a confirmation when the choice changes.
watch(() => [evidence.clue, evidence.statement], () => { confirmingPresent.value = false })
// The accusation's "Are you sure?" lives on the board: go there when it opens.
watch(confirming, (now) => { if (now && view.value !== 'board') openBoard() })
// The first visit's guide waits for the scene.
watch(sceneReady, (ready) => { if (ready && wantHelp) { wantHelp = false; openNotebook('help') } })
function onHelp(first: boolean) {
  void first
  if (!sceneReady.value) { wantHelp = true; tab.value = 'help'; return }
  openNotebook('help')
}

// Keys: Escape leaves the surface (or the room card); F switches the flashlight.
function typingIn(target: EventTarget | null) {
  return !!(target as HTMLElement | null)?.closest?.('input, textarea, select, [contenteditable="true"]')
}
function onKey(event: KeyboardEvent) {
  if (event.defaultPrevented) return
  if (event.key === 'Escape') {
    if (dimmed.value) { skipEscape(); event.preventDefault() }
    else if (confirmingPresent.value) { confirmingPresent.value = false; event.preventDefault() }
    else if (view.value && !confirming.value) { leave(); event.preventDefault() }
    else if (room.value) { closeRoom(); event.preventDefault() }
  } else if (event.code === 'KeyF' && !event.ctrlKey && !event.metaKey && !event.altKey && !typingIn(event.target) && sceneReady.value) {
    flashlight.value = !flashlight.value
    play('click')
  }
}
onMounted(() => window.addEventListener('keydown', onKey))
onBeforeUnmount(() => window.removeEventListener('keydown', onKey))

function onSceneFailed(reason: string) {
  sceneReady.value = false
  reportFailure(reason)
}
const docked = { left: '1%', width: '98%', top: 'auto', bottom: '.5rem', height: '10rem' }
</script>

<template>
  <GameShell game="mystery" title="Midnight Mansion" :can-reset="sceneReady" :mirror="mirror" @reset="leave(); scene?.resetCamera()"
             @help="onHelp">
    <template #hud>
      <template v-if="game">
        <span class="badge">Questions {{ game.questions_left }}</span>
        <span class="badge">Rooms {{ searchedCount }}/{{ game.rooms.length }}</span>
        <span class="badge">Clues {{ game.clues.length }}</span>
        <span :class="['badge', game.strikes ? 'bad' : '']">Strikes {{ game.strikes }}/{{ game.max_strikes }}</span>
        <span :class="['badge', game.status === 'won' ? 'good' : game.status === 'lost' ? 'bad' : '']">
          {{ game.status === 'confirming' ? 'Confirm?' : game.status }}</span>
        <span v-if="flashlight" class="badge">Flashlight</span>
        <span v-if="pendingLabel" class="badge dots" role="status">{{ pendingLabel }}</span>
      </template>
    </template>
    <template #stage>
      <GameScene v-if="game" ref="scene" game="mystery" :state="game" :focus="focus" :quality="prefs.quality"
                 :reduced-motion="reducedMotion" label="Ravensworth Manor: suspects, rooms, the desk with the notebook, and the evidence board"
                 :hint="sceneReady ? sceneHint : ''" :walk="!view && !confirming" @hover="hovered = $event"
                 @walk="onWalk" @pick="onPick" @ready="sceneReady = true" @failed="onSceneFailed" @pages="pagesOf = $event">
        <template #overlay="{ at, surfaceAt }">
          <!-- A room: one action, anchored over it. What is found is written in the notebook. -->
          <div v-if="room && !view" class="scene-card compact" :style="at('room', room, 0.6, 'above').style" role="group"
               :aria-label="roomOf(room)?.name">
            <button type="button" class="close" aria-label="Close" @click="closeRoom">×</button>
            <button v-if="!roomOf(room)?.searched" class="primary" :disabled="locked" @click="searchRoom(room)">
              {{ searchingRoom === room ? 'Searching…' : `Search the ${roomOf(room)?.name}` }}</button>
            <button v-else type="button" class="small" @click="openNotebook('clues')">Searched: open the notebook</button>
          </div>

          <div v-if="(finished || confirming) && !view" class="scene-actions">
            <button type="button" class="primary" @click="openBoard">{{ finished ? 'Show the verdict' : 'Answer at the board' }}</button>
          </div>

          <!-- The notebook's controls, aligned under its page while the player inspects it. -->
          <template v-for="nb in (view === 'notebook' ? [surfaceAt('notebook', 260)] : [])" :key="'nb'">
            <div class="surface-ui" :style="nb.shown ? nb.style : docked">
              <div class="surface-tabs" role="toolbar" aria-label="Notebook pages">
                <button v-for="(t, i) in NOTEBOOK_TABS" :key="t.id" :ref="el => { if (i === 0) firstControl = el as HTMLElement }"
                        type="button" class="small" :aria-pressed="tab === t.id" @click="setTab(t.id)">{{ t.label }}</button>
              </div>
              <div v-if="(pagesOf.notebook ?? 1) > 1" class="surface-pager" role="group" aria-label="Turn the page">
                <button type="button" class="small" aria-label="Previous page" :disabled="pageNumber('notebook') <= 1" @click="turnPage('notebook', -1)">‹</button>
                <button type="button" class="small" aria-label="Next page" :disabled="pageNumber('notebook') >= (pagesOf.notebook ?? 1)" @click="turnPage('notebook', 1)">›</button>
              </div>

              <form v-if="tab === 'interview'" class="surface-controls" @submit.prevent="sendQuestion">
                <select v-model="suspectId" aria-label="Suspect to question" :disabled="busy" style="flex:0 1 11rem">
                  <option value="" disabled>Choose a suspect</option>
                  <option v-for="s in game.suspects" :key="s.id" :value="s.id">{{ s.name }}</option>
                </select>
                <input :ref="el => { questionBox = el as HTMLInputElement }" v-model="question" maxlength="200"
                       :placeholder="game.questions_left ? 'Ask a question, then Enter' : 'No questions left'"
                       :disabled="locked || !suspectId || game.questions_left === 0" aria-label="Your question">
                <button class="primary" :disabled="locked || !suspectId || !question.trim() || game.questions_left === 0">Ask</button>
              </form>

              <form v-else-if="tab === 'evidence'" class="surface-controls" @submit.prevent="askPresent">
                <template v-if="!confirmingPresent">
                  <select v-model="evidence.clue" aria-label="Clue to present" :disabled="locked || !clues.length">
                    <option value="" disabled>{{ clues.length ? 'Clue…' : 'No clues yet' }}</option>
                    <option v-for="(c, i) in clues" :key="c.id" :value="c.id">{{ clueLetter(i) }}. {{ c.text.slice(0, 60) }}</option>
                  </select>
                  <select v-model="evidence.statement" aria-label="Statement to challenge" :disabled="locked">
                    <option value="" disabled>Statement…</option>
                    <option v-for="(s, i) in statements" :key="s.id" :value="s.id" :disabled="s.disproved">{{ i + 1 }}. {{ s.text.slice(0, 60) }}</option>
                  </select>
                  <button class="primary" :disabled="locked || !evidence.clue || !evidence.statement">Present</button>
                </template>
                <template v-else>
                  <p class="status">{{ presentQuestion }} An irrelevant clue costs a strike.</p>
                  <button type="button" class="primary" :disabled="locked" @click="doPresent">Yes, present it</button>
                  <button type="button" @click="confirmingPresent = false">No, not yet</button>
                </template>
              </form>

              <form v-else-if="tab === 'files'" class="surface-controls" @submit.prevent="sendQuery">
                <input :ref="el => { filesBox = el as HTMLInputElement }" v-model="query" maxlength="200" placeholder="Search the files, then Enter" :disabled="locked"
                       aria-label="Case file search">
                <button class="primary" :disabled="locked || !query.trim()">{{ pending === 'files' ? 'Reading…' : 'Consult' }}</button>
              </form>

              <div v-else class="surface-controls">
                <button type="button" class="small" @click="openBoard">Go to the evidence board</button>
                <button v-if="tab === 'help'" type="button" class="small" @click="setTab('interview')">Start questioning</button>
              </div>
              <button type="button" class="surface-leave small" @click="leave">Back to the house (Esc)</button>
            </div>
          </template>

          <!-- The board's controls: the accusation, the confirmation, or a new case. -->
          <template v-for="bd in (view === 'board' ? [surfaceAt('board', 260)] : [])" :key="'bd'">
            <div class="surface-ui" :style="bd.shown ? bd.style : docked">
              <form v-if="game.status === 'active'" class="surface-controls" @submit.prevent="makeAccusation">
                <select :ref="el => { firstControl = el as HTMLElement }" v-model="pick.suspect" aria-label="Who did it" :disabled="busy">
                  <option value="" disabled>Who?</option>
                  <option v-for="s in game.suspects" :key="s.id" :value="s.id">{{ s.name }}</option>
                </select>
                <select v-model="pick.weapon" aria-label="With what" :disabled="busy">
                  <option value="" disabled>With what?</option>
                  <option v-for="w in game.weapons" :key="w.id" :value="w.id">{{ w.name }}</option>
                </select>
                <button class="danger" :disabled="busy || !pick.suspect || !pick.weapon">Accuse</button>
              </form>
              <div v-else-if="confirming" class="surface-controls" role="group" aria-label="Are you sure?">
                <button type="button" class="danger" :disabled="busy" @click="answerConfirm(true)">Yes, accuse</button>
                <button :ref="el => { firstControl = el as HTMLElement }" type="button" :disabled="busy" @click="answerConfirm(false)">No, step back</button>
              </div>
              <div v-else class="surface-controls">
                <button :ref="el => { firstControl = el as HTMLElement }" type="button" class="primary" :disabled="busy" @click="newCase">Start a new case</button>
                <NuxtLink to="/games/mystery/leaderboard" class="button small">Leaderboard</NuxtLink>
              </div>
              <button v-if="!confirming" type="button" class="surface-leave small" @click="leave">Back to the house (Esc)</button>
            </div>
          </template>
        </template>
      </GameScene>
      <p v-else-if="opening" class="stage-wait muted dots">Opening the case</p>
      <div v-else class="stage-wait"><div style="text-align:center"><p>The case could not be opened.</p>
        <button class="primary" :disabled="busy" @click="newCase">Try again</button></div></div>
      <div v-if="dimmed" class="stage-dim" aria-hidden="true" />
      <button v-if="dimmed" type="button" class="cinematic-skip small" @click="skipEscape">Skip</button>
    </template>
  </GameShell>
</template>
