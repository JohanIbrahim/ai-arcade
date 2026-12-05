<script setup lang="ts">
// Quiz Showdown, played inside the studio with in-world text (Decision 129). One controller (useQuiz) holds the game
// and the server's deadlines.
// - The main screen: the topic picker, each question with its options and the server-based countdown, the reveal
//   (after a 2 s suspense beat), the Final Wager and the final scoreboard. Its buttons sit in a band under it.
// - The four answer pads and your podium screen: click one (or press 1-4 / A-D) to answer with its ORIGINAL index.
// - The podium screens: each contestant thinking, buzzing in, their bet and the result. In the Final Wager your
//   podium holds the bet controls (Decision 127); bets stay hidden until every bet is locked.
// - The scoreboard: the standings; click a contestant after a reveal to see their reasoning there.
// Reactions (audience, confetti, camera cuts) start only after a server reveal arrives while the page is open,
// once each (utils/fx.ts). They never delay input, touch a deadline or hint at answers.
import { LETTERS, podiumContent, scoreboardContent, screenContent } from '~/utils/quizBoards'
import { surfaceText } from '~/utils/surfaces'

const { game, busy, pending, pendingChoice, secondsLeft, wagerSecondsLeft, resume, reconcile, start, next, answer, wager, finish,
  forget } = useQuiz()
const { prefs, reducedMotion, failure, reportFailure } = useGraphics()
const { play, ambience } = useArcadeAudio()
const stageNotice = useStageNotice()
const scene = ref<any>(null)
const sceneReady = ref(false)
const hovered = ref<{ kind: string, id: string, label: string, disabled?: boolean } | null>(null)
const topic = ref('General Knowledge')
const TOPICS = ['General Knowledge', 'World History', 'Science', 'Geography', 'Sport', 'Music', 'Films', 'Food']
const reasonFor = ref('')
const audienceFx = ref<{ key: string, mood: 'cheer' | 'groan' } | null>(null)
const celebrateFx = ref<{ key: string, winners: string[] } | null>(null)
const suspense = ref(false)
const help = ref(false)
const bet = ref(0)
const firstControl = ref<HTMLElement | null>(null)
const timers: ReturnType<typeof setTimeout>[] = []
const later = (fn: () => void, ms: number) => { timers.push(setTimeout(fn, ms)) }

onMounted(() => { ambience('studio'); resume() })
onBeforeUnmount(() => { for (const t of timers) clearTimeout(t); ambience(null) })
const last = computed(() => game.value?.history?.[game.value.history.length - 1])
const finished = computed(() => game.value?.status === 'finished')
const asking = computed(() => game.value?.phase === 'asking' && !!game.value?.question)
const wagering = computed(() => game.value?.phase === 'wager')
const revealed = computed(() => game.value?.phase === 'ready' && !!last.value && !suspense.value)
const canAnswer = computed(() => asking.value && !busy.value && !game.value?.answered)
const go = (work: () => Promise<any>) => work().catch(() => {})
// A timed round is requested only once the studio is drawn (or the 3D stage has failed and shows Retry).
const viewReady = computed(() => sceneReady.value || !!failure.value)

// How long the panel has been "thinking" about the current question (presentation only).
const clock = ref(performance.now())
const askedAt = ref(0)
let ticker: ReturnType<typeof setInterval> | null = null
onMounted(() => { ticker = setInterval(() => { clock.value = performance.now() }, 200) })
onBeforeUnmount(() => { if (ticker) clearInterval(ticker) })
const thinking = ref<{ key: string, ms: Record<string, number> } | null>(null)
watch(() => [game.value?.id, game.value?.round, game.value?.phase] as const, ([id, round, phase]) => {
  if (phase !== 'asking' || !id) return
  const key = `${id}:${round}`
  if (thinking.value?.key === key) return
  askedAt.value = performance.now()
  thinking.value = { key, ms: Object.fromEntries(Object.entries(game.value.profiles ?? {}).map(([n, p]: [string, any]) => [n, p.think_ms])) }
}, { immediate: true })
const thinkingMs = computed(() => asking.value ? clock.value - askedAt.value : 0)

// ---- surfaces ----
const screen = computed(() => screenContent({ game: game.value, secondsLeft: secondsLeft.value, wagerSecondsLeft: wagerSecondsLeft.value,
  suspense: suspense.value, help: help.value, notice: stageNotice.line.value, controls: true }))
const names = computed(() => Object.keys(game.value?.scores ?? { player: 0, rookie: 0, professor: 0, joker: 0 }))
const podiums = computed(() => Object.fromEntries(names.value.map(name => [`podium:${name}`, podiumContent({ game: game.value, name,
  suspense: suspense.value, thinkingMs: thinkingMs.value, controls: name === 'player' && wagering.value && !game.value?.wager?.locked })])))
const board = computed(() => scoreboardContent(game.value, revealed.value || finished.value ? reasonFor.value : ''))
const focus = computed(() => ({ canAnswer: canAnswer.value, pendingChoice: pendingChoice.value,
  hover: hovered.value ? `${hovered.value.kind}:${hovered.value.id}` : '', audience: audienceFx.value, celebrate: celebrateFx.value,
  suspense: suspense.value, thinking: thinking.value,
  surfaces: { screen: screen.value, scoreboard: board.value, ...podiums.value } }))
const mirror = computed(() => [...surfaceText(screen.value), ...(wagering.value ? surfaceText(podiums.value['podium:player']) : [])])

const sceneHint = computed(() => {
  const h = hovered.value
  if (h?.kind === 'answer' && asking.value) {
    const i = Number(h.id)
    return canAnswer.value ? `Answer ${LETTERS[i]}: ${game.value.question.options[i]}` : 'Your answer is locked in'
  }
  if (h?.kind === 'contestant') return revealed.value || finished.value ? `${h.label}: click to see their pick on the scoreboard` : h.label
  if (!game.value) return 'Choose a topic on the main screen'
  if (asking.value) return game.value.answered ? 'Locked in: reveal it on the main screen' : 'Click an answer pad or press 1-4'
  if (wagering.value) return 'Final Wager: place your bet on your podium'
  return ''
})

function onPick(pick: { kind: string, id: string }) {
  if (pick.kind === 'answer') {
    if (canAnswer.value) { play('click'); go(() => answer(Number(pick.id))) }
    return
  }
  if (pick.kind === 'host' || pick.kind === 'screen') { play('click'); help.value = false; nextTick(() => firstControl.value?.focus({ preventScroll: true })); return }
  if (pick.kind === 'contestant' && (revealed.value || finished.value)) {
    play('click')
    reasonFor.value = reasonFor.value === pick.id ? '' : pick.id
  }
}
// Keyboard answers: 1-4 or A-D while a question is open (never while typing in a field).
function onKey(event: KeyboardEvent) {
  if (event.key === 'Escape' && suspense.value) { endSuspense(); return }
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
  help.value = false
  await go(() => start(topic.value))
}
function nextRound() {
  reasonFor.value = ''
  play('whoosh')
  scene.value?.flyHome()
  go(next)
}
function reveal() {
  play('drumroll')
  go(finish)
}
async function placeBet(amount: number) {
  const most = game.value?.wager?.max ?? 0
  const value = Math.max(0, Math.min(most, Math.round(Number(amount) || 0)))
  if (await wager(value) === 'done') play('lock')
}
function playAgain() {
  for (const t of timers) clearTimeout(t)
  celebrateFx.value = null
  audienceFx.value = null
  reasonFor.value = ''
  suspense.value = false
  scene.value?.flyHome()
  forget()
}

// ---- a NEW reveal (the same game moved from asking to ready or finished while the page watched) ----
// A 2 s suspense beat (skippable), then the pads and podiums show the result, the audience reacts and the camera cuts
// to the podiums for a moment. Once per round (a resume, a remount or polling never qualifies).
let pendingReveal: { key: string, right: boolean } | null = null
function endSuspense() {
  if (!suspense.value) return
  suspense.value = false
  const fx = pendingReveal
  pendingReveal = null
  if (!fx) return
  play(fx.right ? 'cheer' : 'groan')
  audienceFx.value = { key: fx.key, mood: fx.right ? 'cheer' : 'groan' }
  if (!reducedMotion.value && !finished.value) {
    scene.value?.flyTo('contestant', 'player', 9.5, 3.2, { drop: 0.6, front: true })
    later(() => scene.value?.flyHome(), 2400)
  }
  if (finished.value) celebrate()
}
watch(() => [game.value?.id, game.value?.phase, game.value?.history?.length ?? 0] as const, ([id, phase, length], [oldId, oldPhase, oldLength]) => {
  if (!game.value || !id || id !== oldId || oldPhase !== 'asking' || phase !== 'ready' || length <= oldLength) return
  const key = `${game.value.id}:${game.value.round}`
  if (!firstTime(`quiz:${key}`)) return
  const right = !!last.value && last.value.player_choice === last.value.correct
  pendingReveal = { key, right }
  if (reducedMotion.value) { suspense.value = true; endSuspense(); return }
  suspense.value = true
  later(endSuspense, 2000)
})
// Final standings: confetti and spotlights on the champions (joint champions on a tie). Once, live only.
function celebrate() {
  const id = game.value?.id
  if (!id || !firstTime(`quiz:${id}:final`)) return
  const champions: string[] = game.value.champions ?? []
  celebrateFx.value = { key: `${id}:final`, winners: champions }
  later(() => play(champions.includes('player') ? 'fanfare' : 'bell'), 300)
}
// The Final Wager: when every bet is in (or the deadline and its grace have passed), ask for the final question.
let wagerNextFor = ''
watch(() => [game.value?.phase, !!game.value?.wager?.wagers, wagerSecondsLeft.value] as const, ([phase, all, left]) => {
  if (phase !== 'wager' || busy.value) return
  const key = `${game.value.id}:wager`
  if (all && wagerNextFor !== key) {
    wagerNextFor = key
    later(() => go(next), reducedMotion.value ? 0 : 1200) // a beat to read the bets
  } else if (!all && left === 0 && wagerNextFor !== `${key}:read`) {
    wagerNextFor = `${key}:read`
    later(() => go(reconcile), 2400) // after the server's grace: re-read, then the branch above asks for the question
  }
})
watch(() => game.value?.wager?.max, (most) => { if (typeof most === 'number') bet.value = Math.min(bet.value, most) })
// Ticks: the last five seconds of a question or a wager (sound only; deadlines are the server's).
watch(secondsLeft, (now, before) => {
  if (asking.value && !game.value?.answered && now <= 5 && now > 0 && now !== before) play('tick')
})
watch(wagerSecondsLeft, (now, before) => {
  if (wagering.value && !game.value?.wager?.locked && now <= 5 && now > 0 && now !== before) play('urgent')
})
watch(() => game.value?.phase, (now, before) => { if (now === 'wager' && before && before !== 'wager') play('drumroll') })

function onHelp() { help.value = true }
watch(failure, (now) => { if (now) sceneReady.value = false })
function onSceneFailed(reason: string) {
  sceneReady.value = false
  reportFailure(reason)
}
const docked = { left: '1%', width: '98%', top: 'auto', bottom: '.5rem', height: '9rem' }
</script>

<template>
  <GameShell game="quiz" title="Quiz Showdown" :can-reset="sceneReady" :mirror="mirror" @help="onHelp" @reset="scene?.resetCamera()">
    <template #hud>
      <template v-if="game">
        <span class="badge">{{ game.topic }}</span>
        <span class="badge">{{ wagering ? 'Final wager' : `Round ${game.round}/${game.rounds}` }}</span>
        <span class="badge">You {{ game.scores?.player ?? 0 }}</span>
        <span v-if="pending" class="badge dots">{{ pending === 'answer' ? 'Sending' : 'Working' }}</span>
      </template>
    </template>
    <template #stage>
      <GameScene ref="scene" game="quiz" :state="game" :focus="focus" :quality="prefs.quality"
                 :reduced-motion="reducedMotion" label="The quiz studio: the main screen, the scoreboard, four podiums with screens and four answer pads"
                 :hint="sceneReady ? sceneHint : ''" @hover="hovered = $event"
                 @pick="onPick" @ready="sceneReady = true" @failed="onSceneFailed">
        <template #overlay="{ surfaceAt }">
          <!-- The main screen's buttons, in the band under its text. -->
          <template v-for="sc in [surfaceAt('screen', 320)]" :key="'sc'">
            <div class="surface-ui" :style="sc.shown ? sc.style : docked">
              <div v-if="help" class="surface-controls">
                <button :ref="el => { firstControl = el as HTMLElement }" type="button" class="primary small" @click="help = false">Got it</button>
              </div>
              <form v-else-if="!game" class="surface-controls" @submit.prevent="begin">
                <select v-model="topic" aria-label="Topic" style="flex:0 1 12rem"><option v-for="t in TOPICS" :key="t">{{ t }}</option></select>
                <input v-model="topic" maxlength="40" placeholder="or type your own" aria-label="Custom topic">
                <button :ref="el => { firstControl = el as HTMLElement }" class="primary" :disabled="busy || !topic.trim()">{{ pending === 'start' ? 'Starting…' : 'Start' }}</button>
              </form>
              <div v-else-if="asking" class="surface-controls">
                <button v-for="(option, i) in game.question.options" :key="i" type="button" class="small"
                        :aria-pressed="(game.answered ? game.player_choice : pendingChoice) === i" :disabled="!canAnswer"
                        :aria-label="`Answer ${LETTERS[i]}: ${option}`" @click="play('click'); go(() => answer(i))">{{ LETTERS[i] }}</button>
                <button :ref="el => { firstControl = el as HTMLElement }" type="button" class="primary" :disabled="busy" @click="reveal">
                  {{ pending === 'finish' ? 'The panel is answering…' : 'Reveal the answer' }}</button>
              </div>
              <div v-else-if="suspense" class="surface-controls">
                <button type="button" class="small" @click="endSuspense">Skip</button>
              </div>
              <div v-else-if="finished" class="surface-controls">
                <button :ref="el => { firstControl = el as HTMLElement }" type="button" class="primary" @click="playAgain">Play again</button>
                <NuxtLink to="/games/quiz/leaderboard" class="button small">Leaderboard</NuxtLink>
              </div>
              <div v-else-if="wagering" class="surface-controls">
                <p class="status">{{ game.wager?.wagers ? 'All bets are in.' : game.wager?.locked ? 'Waiting for the other bets…' : 'Bet on your podium below.' }}</p>
                <!-- If writing the final question failed, the bets stay saved and unsettled: asking again is safe. -->
                <button v-if="game.wager?.wagers" type="button" class="primary small" :disabled="busy" @click="go(next)">
                  {{ pending === 'next' ? 'Writing the final question…' : 'Final question' }}</button>
              </div>
              <div v-else class="surface-controls">
                <button :ref="el => { firstControl = el as HTMLElement }" type="button" class="primary" :disabled="busy || !viewReady" @click="nextRound">
                  {{ pending === 'next' ? 'Writing the question…' : !viewReady ? 'Preparing the studio…' : last ? (game.round + 1 === game.rounds ? 'To the Final Wager' : 'Next question') : 'First question' }}</button>
              </div>
            </div>
          </template>

          <!-- Your podium during the Final Wager: the bet controls, aligned on its screen. -->
          <template v-for="pd in (wagering && !game.wager?.locked && !game.wager?.wagers ? [surfaceAt('podium:player', 120)] : [])" :key="'pd'">
            <form class="surface-ui" :style="pd.shown ? { ...pd.style, minWidth: '16rem' } : docked" @submit.prevent="placeBet(bet)">
              <div class="surface-controls" :style="pd.shown ? { bottom: 'auto', top: 'calc(100% + .3rem)' } : {}">
                <label class="small">Bet <input v-model.number="bet" type="number" min="0" :max="game.wager?.max ?? 0" step="5"
                                              inputmode="numeric" aria-label="Your bet" style="width:6rem; flex:0 0 auto"></label>
                <button type="button" class="small" @click="bet = 0">0</button>
                <button type="button" class="small" @click="bet = Math.floor((game.wager?.max ?? 0) / 2)">Half</button>
                <button type="button" class="small" @click="bet = game.wager?.max ?? 0">All</button>
                <button class="primary" :disabled="busy">Lock bet ({{ wagerSecondsLeft }}s)</button>
              </div>
            </form>
          </template>
        </template>
      </GameScene>
    </template>
  </GameShell>
</template>
