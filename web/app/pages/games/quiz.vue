<script setup lang="ts">
// Quiz Showdown. One controller (useQuiz) drives both views; the 3D answer pads and the HTML buttons call the same
// guarded answer with the server's original option index. Correct/incorrect, contestant picks and scores are
// shown only from the server's reveal.
const { game, busy, pending, pendingChoice, secondsLeft, resume, start, next, answer, finish, forget } = useQuiz()
const { prefs, reducedMotion, failure, reportFailure } = useGraphics()
const scene = ref<{ resetCamera: () => void } | null>(null)
const sceneReady = ref(false)
const hovered = ref<{ kind: string, id: string, label: string, disabled?: boolean } | null>(null)
const topic = ref('General Knowledge')
const TOPICS = ['General Knowledge', 'World History', 'Science', 'Geography', 'Sport', 'Music', 'Films', 'Food']
const board = ref<{ load: () => void } | null>(null)
const NAMES: Record<string, string> = { player: 'You', rookie: 'Rookie', professor: 'Professor', joker: 'Joker' }

onMounted(resume)
const last = computed(() => game.value?.history?.[game.value.history.length - 1])
const showingReveal = computed(() => game.value?.phase === 'ready' && last.value)
const finished = computed(() => game.value?.status === 'finished')
watch(finished, (now) => { if (now) setTimeout(() => board.value?.load(), 800) })
const go = (work: () => Promise<any>) => work().catch(() => {})
const asking = computed(() => game.value?.phase === 'asking' && !!game.value?.question)
const canAnswer = computed(() => asking.value && !busy.value && !game.value?.answered)
// A timed round is requested only once the studio is drawn, or the 3D stage has failed (the HTML panel then
// plays the game, so a failure never blocks play). Loading never requests a round by itself.
const viewReady = computed(() => sceneReady.value || !!failure.value)
const focus = computed(() => ({ canAnswer: canAnswer.value, pendingChoice: pendingChoice.value,
  hover: hovered.value ? `${hovered.value.kind}:${hovered.value.id}` : '' }))
const sceneHint = computed(() => {
  if (hovered.value?.kind === 'answer' && asking.value) {
    const i = Number(hovered.value.id)
    return canAnswer.value ? `Click to answer ${'ABCD'[i]}: ${game.value.question.options[i]}` : 'Your answer is locked in'
  }
  if (!game.value) return 'Choose a topic below'
  if (asking.value) return game.value.answered ? `Locked in: ${'ABCD'[game.value.player_choice]}` : 'Step on a pad (or use the buttons) to answer'
  return game.value.status === 'finished' ? 'Game over' : `Round ${game.value.round} of ${game.value.rounds}`
})
watch(failure, (now) => { if (now) sceneReady.value = false })
function onSceneFailed(reason: string) {
  sceneReady.value = false
  reportFailure(reason)
}
function onPick(pick: { kind: string, id: string }) {
  if (pick.kind === 'answer' && canAnswer.value) go(() => answer(Number(pick.id)))
}

function optionClass(index: number) {
  if (!showingReveal.value) return game.value?.player_choice === index ? 'chosen' : ''
  if (index === last.value.correct) return 'right'
  return last.value.player_choice === index ? 'wrong' : ''
}
</script>

<template>
  <GameShell game="quiz" title="Quiz Showdown" :can-reset="sceneReady" @reset="scene?.resetCamera()">
    <template #hud>
      <template v-if="game">
        <span class="badge">Round {{ game.round }}/{{ game.rounds }}</span>
        <span v-if="asking" :class="['badge', 'hud-timer', { bad: secondsLeft <= 5 }]" aria-hidden="true">{{ secondsLeft }}s</span>
        <span class="badge">You {{ game.scores?.player ?? 0 }}</span>
        <span v-if="pending" class="badge dots">{{ pending === 'answer' ? 'Sending' : 'Working' }}</span>
      </template>
    </template>
    <template #stage>
      <GameScene ref="scene" game="quiz" :state="game" :focus="focus" :quality="prefs.quality"
                 :reduced-motion="reducedMotion" label="The quiz studio: host, stage screen, four podiums and the four answer pads"
                 :hint="sceneReady ? sceneHint : ''" @hover="hovered = $event"
                 @pick="onPick" @ready="sceneReady = true" @failed="onSceneFailed" />
    </template>
    <template #panel>
        <form v-if="!game" class="card" @submit.prevent="go(() => start(topic))">
          <h2>Choose a topic</h2>
          <p class="muted small">Five rounds against Rookie, the Professor and the Joker. 30 seconds per question, 10 points per right answer.</p>
          <div class="row">
            <select v-model="topic" style="width:auto" aria-label="Topic"><option v-for="t in TOPICS" :key="t">{{ t }}</option></select>
            <input v-model="topic" maxlength="40" placeholder="or type your own" style="flex:1" aria-label="Custom topic">
            <button class="primary" :disabled="busy || !topic.trim()">{{ pending === 'start' ? 'Starting…' : 'Start' }}</button>
          </div>
        </form>

        <template v-else>
          <div class="card">
            <div class="row spread">
              <span><strong>{{ game.topic }}</strong> · round {{ game.round }} of {{ game.rounds }}</span>
              <span class="steps"><span v-for="n in game.rounds" :key="n" :class="n < game.round || (n === game.round && game.phase === 'ready') ? 'done' : n === game.round ? 'now' : ''">{{ n }}</span></span>
            </div>
          </div>

          <div v-if="game.phase === 'asking' && game.question" class="card">
            <div class="row spread small"><span>Time left</span><span>{{ secondsLeft }}s</span></div>
            <div class="timer" role="progressbar" :aria-valuenow="secondsLeft" aria-valuemin="0" :aria-valuemax="game.answer_seconds">
              <div :style="{ width: `${(secondsLeft / game.answer_seconds) * 100}%` }" />
            </div>
            <h2 style="margin-top:1rem">{{ game.question.question }}</h2>
            <div class="options">
              <button v-for="(option, index) in game.question.options" :key="index" :class="optionClass(index)"
                      :disabled="!canAnswer" :aria-pressed="game.answered ? game.player_choice === index : pendingChoice === index"
                      @click="go(() => answer(index))">
                <strong>{{ 'ABCD'[index] }}</strong>&nbsp; {{ option }}
              </button>
            </div>
            <p v-if="pending === 'answer'" class="small muted dots" role="status" style="margin-top:.6rem">Sending answer {{ 'ABCD'[pendingChoice ?? 0] }}</p>
            <p v-else-if="game.answered" class="small" role="status" style="margin-top:.6rem">Answer{{ (game.player_choice ?? null) !== null ? ` ${'ABCD'[game.player_choice]}` : '' }} locked in{{ game.late ? ' (too late, it scores 0)' : '' }}. The result comes with the reveal.</p>
            <p v-else-if="secondsLeft === 0" class="small muted" style="margin-top:.6rem">Time is up.</p>
            <button class="primary" style="margin-top:.8rem" :disabled="busy" @click="go(finish)">
              {{ pending === 'finish' ? 'The panel is answering…' : 'Reveal the answer' }}</button>
          </div>

          <div v-if="showingReveal" class="card">
            <p class="muted"><em>{{ last.host }}</em></p>
            <h2>{{ last.question }}</h2>
            <div class="options">
              <button v-for="(option, index) in last.options" :key="index" :class="optionClass(index)" disabled>
                <strong>{{ 'ABCD'[index] }}</strong>&nbsp; {{ option }}</button>
            </div>
            <table style="margin-top:.8rem">
              <thead><tr><th>Contestant</th><th>Pick</th><th>Why</th></tr></thead>
              <tbody>
                <tr><td>You</td><td>{{ last.player_choice === null ? '–' : 'ABCD'[last.player_choice] }}{{ last.late ? ' (late)' : '' }}</td><td></td></tr>
                <tr v-for="(pick, name) in last.contestants" :key="name">
                  <td>{{ NAMES[name] ?? name }}</td><td :class="pick.choice === last.correct ? 'right' : ''">{{ 'ABCD'[pick.choice] }}</td>
                  <td class="small">{{ pick.reason }}</td>
                </tr>
              </tbody>
            </table>
            <div class="row" style="margin-top:.8rem">
              <button v-if="!finished" class="primary" :disabled="busy || !viewReady" @click="go(next)">
                {{ pending === 'next' ? 'Writing the next question…' : !viewReady ? 'Preparing the studio…' : 'Next question' }}</button>
              <template v-else>
                <strong>Game over.</strong>
                <button class="primary" @click="forget">Play again</button>
              </template>
            </div>
          </div>

          <div v-if="game.phase === 'ready' && game.round === 0" class="card">
            <button class="primary" :disabled="busy || !viewReady" @click="go(next)">
              {{ pending === 'next' ? 'Writing the question…' : !viewReady ? 'Preparing the studio…' : 'First question' }}</button>
          </div>
        </template>
        <div v-if="game" class="card">
          <h3>Scoreboard</h3>
          <table><tbody>
            <tr v-for="(points, name) in game.scores" :key="name" :class="{ me: name === 'player' }">
              <td>{{ NAMES[name] ?? name }}</td><td>{{ points }}</td></tr>
          </tbody></table>
        </div>
        <div class="card"><LeaderboardTable ref="board" game="quiz" compact /></div>
    </template>
  </GameShell>
</template>
