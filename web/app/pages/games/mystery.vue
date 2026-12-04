<script setup lang="ts">
// Midnight Mansion, played inside the scene. One controller (useMystery) holds the case; the page turns clicks on
// things in the manor into the SAME guarded commands as before:
// - a suspect: the camera moves in, a question card opens under them (Enter = ask); the reply streams into a
//   speech bubble above their head while they gesture;
// - a room: a card with "Search the <room>"; the case-file desk: a card to consult the files;
// - the notebook on the desk: everything found so far (public data only);
// - the evidence board: pin a suspect and a weapon, accuse, then confirm or step back.
// Cheers or a gunshot play once, only when a verdict ARRIVES while the page is open (utils/fx.ts).
const { game, busy, pending, streaming, streamingFor, resume, start, ask, search, files, accuse, confirm, forget } = useMystery()
const { prefs, reducedMotion, failure, reportFailure } = useGraphics()
const { play } = useArcadeAudio()
watch(failure, (now) => { if (now) sceneReady.value = false })
type Card = { kind: 'suspect' | 'room' | 'desk' | '', id: string }
const selected = ref<Card>({ kind: '', id: '' })
const dialog = ref<'' | 'notebook' | 'board' | 'verdict'>('')
const scene = ref<any>(null)
const sceneReady = ref(false)
const opening = ref(true)
const hovered = ref<{ kind: string, id: string, label: string, disabled?: boolean } | null>(null)
const question = ref('')
const query = ref('')
const searchingRoom = ref('')
const pick = reactive({ suspect: '', weapon: '' })
const accusedLocal = ref('')
const reaction = ref<{ key: string, kind: 'won' | 'lost', accused?: string } | null>(null)
const said = ref<{ id: string, text: string } | null>(null) // the last finished reply, shown in a bubble
const roomResult = reactive<Record<string, string>>({})
const filesResult = ref('')
const questionBox = ref<HTMLInputElement | null>(null)
const filesBox = ref<HTMLInputElement | null>(null)
const boardFirst = ref<HTMLButtonElement | null>(null)
const confirmSafe = ref<HTMLButtonElement | null>(null)
const verdictBox = ref<HTMLElement | null>(null)
const board = ref<{ load: () => void } | null>(null)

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
const suspectOf = (id: string) => game.value?.suspects.find((s: any) => s.id === id)
const suspectByName = (name: string) => game.value?.suspects.find((s: any) => s.name === name)
const roomOf = (id: string) => game.value?.rooms.find((r: any) => r.id === id)
const weaponName = (id: string) => game.value?.weapons.find((w: any) => w.id === id)?.name ?? id
const searchedCount = computed(() => game.value?.rooms.filter((r: any) => r.searched).length ?? 0)
const pendingLabel = computed(() => ({ ask: 'Waiting for an answer', search: 'Searching the room',
  files: 'Reading the case files', accuse: 'Making the accusation', confirm: 'Settling the accusation',
  start: 'Opening a new case' } as Record<string, string>)[pending.value ?? ''] ?? '')
const talking = computed(() => streaming.value && streamingFor.value ? streamingFor.value : '')
const focus = computed(() => ({
  suspect: selected.value.kind === 'suspect' ? selected.value.id : '',
  room: selected.value.kind === 'room' ? selected.value.id : '',
  desk: selected.value.kind === 'desk',
  prop: dialog.value === 'notebook' || dialog.value === 'board' ? dialog.value : '',
  pending: pending.value === 'search' ? searchingRoom.value : '',
  hover: hovered.value ? `${hovered.value.kind}:${hovered.value.id}` : '',
  talking: talking.value,
  reaction: reaction.value,
}))
// The short hint at the top of the stage: what the pointer (or keyboard focus) is on and what a click does.
const sceneHint = computed(() => {
  const h = hovered.value
  if (h) {
    // "Suspect: Margaret Hale" -> "Margaret Hale"; "Room: Study" -> "Study"; other labels up to their colon.
    const name = h.kind === 'suspect' || h.kind === 'room' ? h.label.replace(/^[^:]*:\s*/, '') : h.label.replace(/:.*$/, '')
    if (h.disabled) return `${name}: ${finished.value ? 'the case is closed' : 'answer "Are you sure?" first'}`
    if (h.kind === 'suspect') return `${name}: click or press E to question`
    if (h.kind === 'room') return roomOf(h.id)?.searched ? `${name}: already searched` : `${name}: click or press E to search`
    return h.label
  }
  if (finished.value) return 'The case is closed.'
  if (confirming.value) return 'Answer: are you sure?'
  return 'Walk with WASD and press E near someone, or click a suspect, room, desk, notebook or the board'
})

// ---- choosing things in the scene (never sends anything by itself) ----
function onPick(target: { kind: string, id: string }) {
  play('click')
  if (target.kind === 'notebook') { openDialog('notebook'); return }
  if (target.kind === 'board') { openBoard(); return }
  if (finished.value || confirming.value) return
  if (target.kind === 'suspect') {
    selected.value = { kind: 'suspect', id: target.id }
    if (said.value && said.value.id !== target.id) said.value = null
    scene.value?.flyTo('suspect', target.id, 5.5, 2.2)
    nextTick(() => questionBox.value?.focus({ preventScroll: true }))
  } else if (target.kind === 'room') {
    selected.value = { kind: 'room', id: target.id }
    scene.value?.flyTo('room', target.id, 4, 6.5) // steep, so the room fills the view (no sky below the floor)
  } else if (target.kind === 'files') {
    selected.value = { kind: 'desk', id: 'desk' }
    scene.value?.flyTo('files', 'desk', 5, 2.6)
    nextTick(() => filesBox.value?.focus({ preventScroll: true }))
  }
}
// The detective walked off: a card about something left behind closes (a streaming reply keeps its bubble). The
// follow camera has already taken over, so no camera flight here.
function onWalk() {
  if (selected.value.kind && !busy.value) selected.value = { kind: '', id: '' }
}
function closeCard() {
  selected.value = { kind: '', id: '' }
  scene.value?.flyBack()
}
function openDialog(which: 'notebook' | 'board' | 'verdict') {
  selected.value = { kind: '', id: '' }
  dialog.value = which
}
async function openBoard() {
  if (finished.value) { openDialog('verdict'); return }
  if (confirming.value) return
  openDialog('board')
  if (!pick.suspect && selected.value.kind === 'suspect') pick.suspect = selected.value.id
  await nextTick()
  boardFirst.value?.focus()
}
function closeDialog() {
  dialog.value = ''
}

// ---- the commands (the same guarded actions as before) ----
async function sendQuestion() {
  const text = question.value.trim()
  const id = selected.value.id
  if (!text || !id) return
  said.value = null
  if (await ask(id, text) === 'done') question.value = ''
  await nextTick()
  if (selected.value.kind === 'suspect') questionBox.value?.focus({ preventScroll: true })
}
async function searchRoom(id: string) {
  if (!id || roomOf(id)?.searched) return
  searchingRoom.value = id
  const before = game.value?.history?.length ?? 0
  try {
    if (await search(id) === 'done') {
      const lines = (game.value?.history ?? []).slice(before).filter((l: any) => l.who === 'narrator')
      roomResult[id] = lines.map((l: any) => l.text).join(' ')
      play('pop')
    }
  } finally {
    searchingRoom.value = ''
  }
}
async function sendQuery() {
  const text = query.value.trim()
  if (!text) return
  const before = game.value?.history?.length ?? 0
  if (await files(text) === 'done') {
    query.value = ''
    filesResult.value = (game.value?.history ?? []).slice(before).filter((l: any) => l.who === 'files').map((l: any) => l.text).join(' ')
    play('whoosh')
  }
}
async function makeAccusation() {
  if (!pick.suspect || !pick.weapon) return
  accusedLocal.value = pick.suspect
  dialog.value = ''
  await accuse(pick.suspect, pick.weapon) // the server answers with status 'confirming'
}
async function answerConfirm(yes: boolean) {
  await confirm(yes)
  // Stepping back returns to the evidence board with the same pins, ready to change or cancel.
  if (!yes && game.value?.status === 'active') dialog.value = 'board'
}
async function newCase() {
  forget()
  selected.value = { kind: '', id: '' }
  dialog.value = ''
  said.value = null
  reaction.value = null
  filesResult.value = ''
  for (const key of Object.keys(roomResult)) delete roomResult[key]
  pick.suspect = ''
  pick.weapon = ''
  scene.value?.flyHome()
  await start()
}

// A finished reply stays in its speaker's bubble (until closed or replaced).
watch(() => game.value?.history?.length ?? 0, (now, before) => {
  if (!before || now <= before || !game.value) return
  const line = game.value.history[now - 1]
  const speaker = line && suspectByName(line.who)
  if (speaker) said.value = { id: speaker.id, text: line.text }
})
// Verdict: celebrated only when it ARRIVES while this page is open, and once (never on resume or a remount).
watch(() => game.value?.status, async (now, before) => {
  if (!game.value || !['won', 'lost'].includes(now) || !['active', 'confirming'].includes(before ?? '')) return
  if (!firstTime(`mystery:${game.value.id}:${now}`)) return
  selected.value = { kind: '', id: '' }
  if (now === 'won') {
    play('cheer')
    setTimeout(() => play('fanfare'), 500)
  } else {
    play('gunshot')
    setTimeout(() => play('groan'), 700)
  }
  reaction.value = { key: `${game.value.id}:${now}`, kind: now, accused: accusedLocal.value }
  setTimeout(() => board.value?.load(), 800)
  setTimeout(() => { dialog.value = 'verdict' }, reducedMotion.value ? 0 : 1600) // after the reaction, skippable
})
// A case reopened after it ended simply shows the verdict, quietly.
watch(finished, (now) => { if (now && !reaction.value) dialog.value = 'verdict' }, { immediate: true })
watch(confirming, async (now) => {
  if (!now) return
  await nextTick()
  confirmSafe.value?.focus()
})
watch(dialog, async (now) => {
  if (now === 'verdict') { await nextTick(); verdictBox.value?.focus() }
})

// Escape closes the open dialog or card (wherever focus is; fields may be disabled while a reply streams).
function onEscape(event: KeyboardEvent) {
  if (event.key !== 'Escape' || event.defaultPrevented) return
  if (dialog.value && !confirming.value) { dialog.value = ''; event.preventDefault() }
  else if (selected.value.kind) { closeCard(); event.preventDefault() }
  else if (said.value) said.value = null
}
onMounted(() => window.addEventListener('keydown', onEscape))
onBeforeUnmount(() => window.removeEventListener('keydown', onEscape))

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
                 :reduced-motion="reducedMotion" label="Ravensworth Manor: suspects, rooms, the case-file desk, the notebook and the evidence board"
                 :hint="sceneReady ? sceneHint : ''" :walk="!dialog && !confirming" @hover="hovered = $event"
                 @walk="onWalk" @pick="onPick" @ready="sceneReady = true" @failed="onSceneFailed">
        <template #overlay="{ at }">
          <!-- The reply, streaming in above the speaker's head. -->
          <div v-if="streamingFor && (streaming || pending === 'ask')" class="scene-bubble" :class="{ thinking: !streaming }"
               :style="at('suspect', streamingFor, 0.25, 'above').style" aria-live="off">
            <span class="who">{{ suspectOf(streamingFor)?.name }}</span>{{ streaming || 'Thinking…' }}
          </div>
          <div v-else-if="said" class="scene-bubble" :style="at('suspect', said.id, 0.25, 'above').style">
            <button type="button" class="close" style="position:absolute;top:.2rem;right:.3rem;min-height:0;padding:0 .35rem;background:transparent;border:0;color:#7a5a2a"
                    aria-label="Close the speech bubble" @click="said = null">×</button>
            <span class="who">{{ suspectOf(said.id)?.name }}</span>{{ said.text }}
          </div>

          <!-- Question card under the chosen suspect. -->
          <form v-if="selected.kind === 'suspect' && !finished && !confirming" class="scene-card"
                :style="at('suspect', selected.id, -1.5, 'below').style" @submit.prevent="sendQuestion">
            <button type="button" class="close" aria-label="Close" @click="closeCard">×</button>
            <h3>{{ suspectOf(selected.id)?.name }} <span class="muted small">· {{ suspectOf(selected.id)?.role }}</span></h3>
            <p class="muted small">{{ suspectOf(selected.id)?.alibi }}</p>
            <div class="row">
              <input ref="questionBox" v-model="question" maxlength="200" style="flex:1; min-width:0"
                     :placeholder="game.questions_left ? 'Ask a question, then Enter' : 'No questions left'"
                     :disabled="locked || game.questions_left === 0" :aria-label="`Question for ${suspectOf(selected.id)?.name}`">
              <button class="primary" :disabled="locked || !question.trim() || game.questions_left === 0">Ask</button>
            </div>
            <p class="small muted" style="margin:.4rem 0 0">{{ game.questions_left }} questions left<span v-if="pending === 'ask'" class="dots"> · listening</span></p>
          </form>

          <!-- Room card. -->
          <div v-if="selected.kind === 'room'" class="scene-card" :style="at('room', selected.id, 0.6, 'above').style"
               role="group" :aria-label="roomOf(selected.id)?.name">
            <button type="button" class="close" aria-label="Close" @click="closeCard">×</button>
            <h3>{{ roomOf(selected.id)?.name }}</h3>
            <p v-if="roomResult[selected.id]" class="small">{{ roomResult[selected.id] }}</p>
            <p v-else-if="roomOf(selected.id)?.searched" class="small muted">Already searched: its clue is in your notebook.</p>
            <button v-if="!roomOf(selected.id)?.searched" class="primary" :disabled="locked" @click="searchRoom(selected.id)">
              {{ searchingRoom === selected.id ? 'Searching…' : `Search the ${roomOf(selected.id)?.name}` }}</button>
            <button v-else type="button" class="small" @click="openDialog('notebook')">Open the notebook</button>
          </div>

          <!-- Case files desk. -->
          <form v-if="selected.kind === 'desk'" class="scene-card" :style="at('files', 'desk', 0.3, 'above').style"
                @submit.prevent="sendQuery">
            <button type="button" class="close" aria-label="Close" @click="closeCard">×</button>
            <h3>Case files</h3>
            <p class="small muted">Police notes, the coroner's report and the ledger.</p>
            <div class="row">
              <input ref="filesBox" v-model="query" maxlength="200" style="flex:1; min-width:0" placeholder="Search the files, then Enter"
                     :disabled="locked" aria-label="Case file search">
              <button class="primary" :disabled="locked || !query.trim()">{{ pending === 'files' ? 'Reading…' : 'Consult' }}</button>
            </div>
            <p v-if="filesResult" class="small" style="margin:.5rem 0 0">{{ filesResult }}</p>
          </form>

          <div v-if="finished && dialog !== 'verdict'" class="scene-actions">
            <button type="button" class="primary" @click="openDialog('verdict')">Show the verdict</button>
          </div>
        </template>
      </GameScene>
      <p v-else-if="opening" class="stage-wait muted dots">Opening the case</p>
      <div v-else class="stage-wait"><div style="text-align:center"><p>The case could not be opened.</p>
        <button class="primary" :disabled="busy" @click="newCase">Try again</button></div></div>
    </template>

    <!-- In-stage dialogs. -->
    <div v-if="game && dialog === 'notebook'" class="scene-dialog" role="dialog" aria-modal="true" aria-labelledby="nb-title">
      <button type="button" class="close small" @click="closeDialog">Close</button>
      <h2 id="nb-title">Notebook: {{ game.title }}</h2>
      <p class="muted small">{{ game.intro }}</p>
      <p class="small"><strong>Objective:</strong> find who did it and with what. One accusation only.</p>
      <h3>Clues found ({{ game.clues.length }})</h3>
      <p v-if="!game.clues.length" class="muted small">None yet: search the rooms.</p>
      <ol class="small" style="padding-left:1.3rem"><li v-for="(clue, i) in game.clues" :key="i">{{ clue }}</li></ol>
      <h3>Rooms</h3>
      <ul class="small notebook-rooms"><li v-for="r in game.rooms" :key="r.id">{{ r.searched ? '✓' : '○' }} {{ r.name }}
        <span class="muted">{{ r.searched ? 'searched' : 'not searched yet' }}</span></li></ul>
      <h3>Suspects</h3>
      <div v-for="s in game.suspects" :key="s.id" class="small" style="margin-bottom:.4rem">
        <strong>{{ s.name }}</strong> <span class="muted">· {{ s.role }}</span><br><span class="muted">{{ s.alibi }}</span></div>
      <h3>Transcript</h3>
      <p v-if="!game.history.length" class="muted small">No questions asked yet.</p>
      <div class="chat" tabindex="0" aria-label="Transcript">
        <div v-for="(line, index) in game.history" :key="index" :class="['bubble', kind(line.who)]">
          <span class="who">{{ line.who }}</span>{{ line.text }}</div>
      </div>
    </div>

    <form v-if="game && dialog === 'board'" class="scene-dialog" role="dialog" aria-modal="true" aria-labelledby="eb-title"
          @submit.prevent="makeAccusation">
      <button type="button" class="close small" @click="closeDialog">Cancel</button>
      <h2 id="eb-title">Evidence board</h2>
      <p class="muted small">Pin who did it and with what. You will be asked to confirm; a wrong accusation ends the case.</p>
      <h3>Who?</h3>
      <div class="options">
        <button v-for="(s, i) in game.suspects" :key="s.id" :ref="el => { if (i === 0) boardFirst = el as HTMLButtonElement }" type="button"
                :class="{ chosen: pick.suspect === s.id }" :aria-pressed="pick.suspect === s.id" @click="pick.suspect = s.id; play('click')">
          <strong>{{ s.name }}</strong>&nbsp;<span class="muted small">{{ s.role }}</span></button>
      </div>
      <h3>With what?</h3>
      <div class="options">
        <button v-for="w in game.weapons" :key="w.id" type="button" :class="{ chosen: pick.weapon === w.id }"
                :aria-pressed="pick.weapon === w.id" @click="pick.weapon = w.id; play('click')">{{ w.name }}</button>
      </div>
      <p v-if="pick.suspect && pick.weapon" class="small review" role="status">
        You will accuse <strong>{{ suspectOf(pick.suspect)?.name }}</strong> with <strong>{{ weaponName(pick.weapon) }}</strong>.</p>
      <div class="row" style="margin-top:.8rem">
        <button class="danger" :disabled="busy || !pick.suspect || !pick.weapon">Accuse</button>
        <button type="button" @click="closeDialog">Cancel</button>
      </div>
    </form>

    <div v-if="confirming && game?.pending" class="scene-dialog" role="alertdialog" aria-modal="true" aria-labelledby="confirm-title"
         style="width:min(460px, calc(100% - 20px))">
      <h2 id="confirm-title">Are you sure?</h2>
      <p>{{ game.pending.question }}</p>
      <div class="row">
        <button class="danger" :disabled="busy" @click="answerConfirm(true)">Yes, accuse</button>
        <button ref="confirmSafe" :disabled="busy" @click="answerConfirm(false)">No, step back</button>
      </div>
    </div>

    <div v-if="game && finished && dialog === 'verdict'" ref="verdictBox" tabindex="-1" class="scene-dialog" role="dialog"
         aria-labelledby="verdict-title">
      <button type="button" class="close small" @click="closeDialog">Look at the scene</button>
      <h2 id="verdict-title" :style="{ color: game.status === 'won' ? 'var(--good)' : 'var(--bad)' }">
        {{ game.status === 'won' ? 'Case solved!' : 'The killer walks free.' }}</h2>
      <p>{{ game.history[game.history.length - 1]?.text }}</p>
      <p class="small muted">Questions used: {{ game.questions_used }}. The result was sent to the leaderboard.</p>
      <LeaderboardTable ref="board" game="mystery" compact />
      <div class="row" style="margin-top:.8rem">
        <button class="primary" :disabled="busy" @click="newCase">Start a new case</button>
        <NuxtLink to="/games/mystery/leaderboard">Full leaderboard</NuxtLink>
      </div>
    </div>
  </GameShell>
</template>
