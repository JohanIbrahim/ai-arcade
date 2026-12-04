<script setup lang="ts">
// Quiz Showdown, played inside the studio. One controller (useQuiz) holds the game and the server's deadline.
// - The host: click them for the topic and Start, then "First / Next question" and "Reveal the answer".
// - The four answer displays: click one (or press 1-4 / A-D) to answer with its ORIGINAL option index.
// - A contestant: click to see what they picked and why (after the reveal).
// Reactions (cheer/groan, the audience, confetti) start only after the server's reveal or final standings arrive
// while the page is open, once each (utils/fx.ts). They never delay input, touch the deadline or hint at answers.
const { game, busy, pending, pendingChoice, secondsLeft, resume, start, next, answer, finish, forget } = useQuiz()
const { prefs, reducedMotion, failure, reportFailure } = useGraphics()
const { play } = useArcadeAudio()
const scene = ref<any>(null)
const sceneReady = ref(false)
const hovered = ref<{ kind: string, id: string, label: string, disabled?: boolean } | null>(null)
const topic = ref('General Knowledge')
const TOPICS = ['General Knowledge', 'World History', 'Science', 'Geography', 'Sport', 'Music', 'Films', 'Food']
const NAMES: Record<string, string> = { player: 'You', rookie: 'Rookie', professor: 'Professor', joker: 'Joker' }
const hostOpen = ref(true)
const reasonFor = ref('')
const audienceFx = ref<{ key: string, mood: 'cheer' | 'groan' } | null>(null)
const celebrateFx = ref<{ key: string, winners: string[] } | null>(null)
const standingsOpen = ref(false)
const board = ref<{ load: () => void } | null>(null)
const hostFirst = ref<HTMLElement | null>(null)

onMounted(resume)
const last = computed(() => game.value?.history?.[game.value.history.length - 1])
const revealed = computed(() => game.value?.phase === 'ready' && !!last.value)
const finished = computed(() => game.value?.status === 'finished')
const asking = computed(() => game.value?.phase === 'asking' && !!game.value?.question)
const canAnswer = computed(() => asking.value && !busy.value && !game.value?.answered)
const go = (work: () => Promise<any>) => work().catch(() => {})
// A timed round is requested only once the studio is drawn (or the 3D stage has failed and shows Retry), so the
// first seconds of a round are never spent loading. Loading never requests a round by itself.
const viewReady = computed(() => sceneReady.value || !!failure.value)
const focus = computed(() => ({ canAnswer: canAnswer.value, pendingChoice: pendingChoice.value,
  hover: hovered.value ? `${hovered.value.kind}:${hovered.value.id}` : '', audience: audienceFx.value, celebrate: celebrateFx.value }))
const sceneHint = computed(() => {
  const h = hovered.value
  if (h?.kind === 'answer' && asking.value) {
    const i = Number(h.id)
    return canAnswer.value ? `Answer ${'ABCD'[i]}: ${game.value.question.options[i]}` : 'Your answer is locked in'
  }
  if (h?.kind === 'host') return 'The host: click for the next step'
  if (h?.kind === 'contestant') return revealed.value ? `${h.label}: click to see their pick` : h.label
  if (!game.value) return 'Click the host to choose a topic'
  if (asking.value) return game.value.answered ? `Locked in: ${'ABCD'[game.value.player_choice] ?? '–'} · click the host to reveal` : 'Click an answer display or press 1-4'
  if (finished.value) return 'Final standings'
  return 'Click the host for the next question'
})
const standings = computed(() => {
  const scores: Record<string, number> = game.value?.scores ?? {}
  return Object.entries(scores).sort((a, b) => b[1] - a[1])
})
const winners = computed(() => {
  const top = standings.value[0]?.[1]
  return standings.value.filter(([, points]) => points === top).map(([name]) => name)
})

function onPick(pick: { kind: string, id: string }) {
  if (pick.kind === 'answer') {
    if (canAnswer.value) { play('click'); go(() => answer(Number(pick.id))) }
    return
  }
  if (pick.kind === 'host') {
    play('click')
    hostOpen.value = true
    nextTick(() => hostFirst.value?.focus?.({ preventScroll: true }))
    return
  }
  if (pick.kind === 'contestant' && revealed.value) {
    play('click')
    reasonFor.value = reasonFor.value === pick.id ? '' : pick.id
  }
}
// Keyboard answers: 1-4 or A-D while a question is open (never while typing in a field).
function onKey(event: KeyboardEvent) {
  if (!canAnswer.value || event.ctrlKey || event.metaKey || event.altKey) return
  if ((event.target as HTMLElement | null)?.closest?.('input, select, textarea')) return
  const index = '1234'.indexOf(event.key) >= 0 ? '1234'.indexOf(event.key) : 'abcd'.indexOf(event.key.toLowerCase())
  if (index < 0 || !game.value.question.options[index]) return
  event.preventDefault()
  play('click')
  go(() => answer(index))
}
onMounted(() => window.addEventListener('keydown', onKey))
onBeforeUnmount(() => window.removeEventListener('keydown', onKey))

async function begin() {
  if (!topic.value.trim()) return
  play('click')
  await go(() => start(topic.value))
}
function nextRound() {
  reasonFor.value = ''
  play('whoosh')
  go(next)
}
function reveal() {
  play('drumroll')
  go(finish)
}
function playAgain() {
  standingsOpen.value = false
  celebrateFx.value = null
  audienceFx.value = null
  reasonFor.value = ''
  hostOpen.value = true
  forget()
}

// A NEW reveal: the same game moved from asking to ready while the page watched. Cheer for a right answer, groan
// otherwise. Once (a resume, a remount or polling never qualifies).
watch(() => [game.value?.id, game.value?.phase, game.value?.history?.length ?? 0] as const, ([id, phase, length], [oldId, oldPhase, oldLength]) => {
  if (!game.value || !id || id !== oldId || oldPhase !== 'asking' || phase !== 'ready' || length <= oldLength) return
  const key = `${game.value.game_id ?? game.value.id ?? ''}:${game.value.round}`
  if (!firstTime(`quiz:${key}`)) return
  const right = last.value && last.value.player_choice === last.value.correct
  play(right ? 'cheer' : 'groan')
  audienceFx.value = { key, mood: right ? 'cheer' : 'groan' }
})
// The NEW final standings (the same game turned finished while watched): celebrate a player win; a tie at the top
// is a shared win. Once. A game reopened after it ended just shows the standings.
watch(() => [game.value?.id, game.value?.status] as const, ([id, status], old) => {
  const [oldId, oldStatus] = old ?? []
  if (status !== 'finished' || !game.value) return
  standingsOpen.value = true
  if (id !== oldId || oldStatus === 'finished' || !firstTime(`quiz:${id}:final`)) return
  setTimeout(() => board.value?.load(), 800)
  if (winners.value.includes('player')) {
    celebrateFx.value = { key: `${id}:final`, winners: winners.value }
    setTimeout(() => play('fanfare'), 900)
  }
}, { immediate: true })
// The last five seconds tick (sound only; the deadline is the server's).
watch(secondsLeft, (now, before) => {
  if (asking.value && !game.value?.answered && now <= 5 && now > 0 && now !== before) play('tick')
})

watch(failure, (now) => { if (now) sceneReady.value = false })
function onSceneFailed(reason: string) {
  sceneReady.value = false
  reportFailure(reason)
}
const pickOf = (name: string) => name === 'player' ? last.value?.player_choice : last.value?.contestants?.[name]?.choice
</script>

<template>
  <GameShell game="quiz" title="Quiz Showdown" :can-reset="sceneReady" @reset="scene?.resetCamera()">
    <template #hud>
      <template v-if="game">
        <span class="badge">{{ game.topic }}</span>
        <span class="badge">Round {{ game.round }}/{{ game.rounds }}</span>
        <span class="badge">You {{ game.scores?.player ?? 0 }}</span>
        <span v-if="pending" class="badge dots">{{ pending === 'answer' ? 'Sending' : 'Working' }}</span>
      </template>
    </template>
    <template #stage>
      <GameScene ref="scene" game="quiz" :state="game" :focus="focus" :quality="prefs.quality"
                 :reduced-motion="reducedMotion" label="The quiz studio: the host, the question screen, four podiums and four answer displays"
                 :hint="sceneReady ? sceneHint : ''" @hover="hovered = $event"
                 @pick="onPick" @ready="sceneReady = true" @failed="onSceneFailed">
        <template #overlay="{ at }">
          <!-- The question, centred and readable, with the server-based countdown. -->
          <div v-if="asking" class="quiz-banner" role="group" aria-label="Question">
            <div class="row spread small"><span>Round {{ game.round }} of {{ game.rounds }}</span>
              <span :class="['hud-timer', { bad: secondsLeft <= 5 }]" aria-hidden="true">{{ secondsLeft }}s</span></div>
            <div class="timer" role="progressbar" :aria-valuenow="secondsLeft" aria-valuemin="0" :aria-valuemax="game.answer_seconds" aria-label="Time left">
              <div :style="{ width: `${(secondsLeft / game.answer_seconds) * 100}%` }" /></div>
            <h2>{{ game.question.question }}</h2>
            <ol class="quiz-legend" aria-label="Options (answer on the displays or with keys 1 to 4)">
              <li v-for="(option, index) in game.question.options" :key="index"
                  :class="{ chosen: (game.answered ? game.player_choice : pendingChoice) === index }"><strong>{{ 'ABCD'[index] }}</strong> {{ option }}</li>
            </ol>
            <p v-if="game.answered" class="small" role="status" style="margin:.3rem 0 0">Answer {{ 'ABCD'[game.player_choice] ?? '' }} locked in{{ game.late ? ' (too late, it scores 0)' : '' }}.</p>
            <p v-else-if="secondsLeft === 0" class="small muted" style="margin:.3rem 0 0">Time is up.</p>
          </div>

          <!-- The host's card: every next step of the show. -->
          <div v-if="hostOpen" class="scene-card" :style="at('host', 'host', 0.2, 'above').style" style="width:min(320px, calc(100% - 16px))"
               role="group" aria-label="The host">
            <button type="button" class="close" aria-label="Close the host card" @click="hostOpen = false">×</button>
            <form v-if="!game" @submit.prevent="begin">
              <h3>Welcome to Quiz Showdown!</h3>
              <p class="small muted">Five rounds against Rookie, the Professor and the Joker. 30 seconds a question, 10 points per right answer.</p>
              <div class="row">
                <select v-model="topic" style="flex:1; min-width:0" aria-label="Topic"><option v-for="t in TOPICS" :key="t">{{ t }}</option></select>
              </div>
              <div class="row" style="margin-top:.4rem">
                <input v-model="topic" maxlength="40" placeholder="or type your own" style="flex:1; min-width:0" aria-label="Custom topic">
                <button ref="hostFirst" class="primary" :disabled="busy || !topic.trim()">{{ pending === 'start' ? 'Starting…' : 'Start' }}</button>
              </div>
            </form>
            <template v-else-if="asking">
              <p class="small" style="margin-bottom:.4rem">{{ game.answered ? 'Shall we see if you are right?' : 'Take your time… but not too much!' }}</p>
              <button ref="hostFirst" class="primary" :disabled="busy" @click="reveal">{{ pending === 'finish' ? 'The panel is answering…' : 'Reveal the answer' }}</button>
            </template>
            <template v-else-if="finished">
              <p class="small"><em>{{ last?.host }}</em></p>
              <p v-if="last" class="small">The last answer: <strong>{{ 'ABCD'[last.correct] }}: {{ last.options[last.correct] }}</strong>.</p>
              <button ref="hostFirst" class="primary" @click="standingsOpen = true">Final standings</button>
            </template>
            <template v-else-if="revealed">
              <p class="small"><em>{{ last.host }}</em></p>
              <p class="small">The answer: <strong>{{ 'ABCD'[last.correct] }}: {{ last.options[last.correct] }}</strong>.
                You chose {{ last.player_choice === null || last.player_choice === undefined ? 'nothing' : 'ABCD'[last.player_choice] }}{{ last.late ? ' (late)' : '' }}.</p>
              <button ref="hostFirst" class="primary" :disabled="busy || !viewReady" @click="nextRound">
                {{ pending === 'next' ? 'Writing the next question…' : !viewReady ? 'Preparing the studio…' : 'Next question' }}</button>
              <p class="small muted" style="margin:.4rem 0 0">Click a contestant to see what they picked and why.</p>
            </template>
            <template v-else>
              <h3>{{ game.topic }}</h3>
              <button ref="hostFirst" class="primary" :disabled="busy || !viewReady" @click="nextRound">
                {{ pending === 'next' ? 'Writing the question…' : !viewReady ? 'Preparing the studio…' : 'First question' }}</button>
            </template>
          </div>

          <!-- A contestant's pick and reason, after the reveal. -->
          <div v-if="reasonFor && revealed" class="scene-bubble" :style="at('contestant', reasonFor, 0.6, 'above').style">
            <button type="button" class="close" style="position:absolute;top:.2rem;right:.3rem;min-height:0;padding:0 .35rem;background:transparent;border:0;color:#7a5a2a"
                    aria-label="Close" @click="reasonFor = ''">×</button>
            <span class="who">{{ NAMES[reasonFor] ?? reasonFor }} picked {{ pickOf(reasonFor) === null || pickOf(reasonFor) === undefined ? 'nothing' : 'ABCD'[pickOf(reasonFor)] }}</span>
            {{ reasonFor === 'player' ? (pickOf('player') === last.correct ? 'Right!' : 'Not this time.') : last.contestants?.[reasonFor]?.reason }}
          </div>

          <!-- Final standings: compact, at the bottom, so the celebration stays visible. -->
          <div v-if="finished && standingsOpen" class="scene-actions" style="bottom:.6rem">
            <div class="scene-card" style="position:static; width:min(420px, calc(100vw - 32px))" role="group" aria-labelledby="final-title">
              <button type="button" class="close" aria-label="Close the standings" @click="standingsOpen = false">×</button>
              <h3 id="final-title">{{ winners.includes('player') ? (winners.length > 1 ? 'A shared win!' : 'You win!') : `${winners.map(w => NAMES[w] ?? w).join(' and ')} ${winners.length > 1 ? 'share the win' : 'wins'}` }}</h3>
              <table class="small"><tbody>
                <tr v-for="([name, points], i) in standings" :key="name" :class="{ me: name === 'player' }">
                  <td>{{ i + 1 }}.</td><td>{{ NAMES[name] ?? name }}</td><td>{{ points }}</td></tr>
              </tbody></table>
              <LeaderboardTable ref="board" game="quiz" compact />
              <div class="row" style="margin-top:.5rem">
                <button class="primary" @click="playAgain">Play again</button>
                <NuxtLink to="/games/quiz/leaderboard">Full leaderboard</NuxtLink>
              </div>
            </div>
          </div>
          <div v-else-if="!hostOpen" class="scene-actions">
            <button type="button" class="small" @click="hostOpen = true">Talk to the host</button>
          </div>
        </template>
      </GameScene>
    </template>
  </GameShell>
</template>
