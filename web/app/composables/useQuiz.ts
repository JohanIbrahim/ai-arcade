// Quiz Showdown: the one controller for a game, shared by the 3D studio and the HTML panel.
// The server holds the clock and the answer key; the page only shows how long is left.
//
// Timing contract (quiz/engine.py): every game view carries `seconds_left` (whole seconds, rounded, computed by
// the server when it answered) and `answer_seconds`. The server alone decides whether an answer is in time (with
// a 2 s grace). The page turns `seconds_left` into a local DEADLINE on the browser's monotonic clock the moment the
// reply arrives, so the countdown never depends on the computer's wall clock, never restarts on a remount, a
// 3D retry, a quality change or a resize, and does not drift while the tab is throttled. When the tab comes
// back, the page re-reads the game (GET) and takes the server's figure again. The countdown can be up to half a
// second off because the server rounds; the grace period covers that.
//
// Every command goes through the game's gate: one at a time, no double answers or double reveals, nothing retried.
// If a command's reply is lost, the page re-reads the game instead of sending it again.
const KEY = 'arcade.quiz.game'
const UNCERTAIN = [0, 502, 504]

export function useQuiz() {
  const game = useState<any>('quiz-game', () => null)
  const deadline = useState<number>('quiz-deadline', () => 0) // performance.now() value when time runs out
  // The final wager's 15-second window (Decision 127), from the server's wager.seconds_left, like the answer clock.
  const wagerDeadline = useState<number>('quiz-wager-deadline', () => 0)
  const now = ref(0)
  const pendingChoice = useState<number | null>('quiz-pending-choice', () => null)
  const { gate, pending, busy } = useGameGate('quiz')
  let ticker: ReturnType<typeof setInterval> | null = null

  const secondsLeft = computed(() => {
    if (game.value?.phase !== 'asking') return 0
    return remainingSeconds(deadline.value, now.value)
  })

  const wagerSecondsLeft = computed(() => game.value?.phase === 'wager' ? remainingSeconds(wagerDeadline.value, now.value) : 0)

  function startTicker() {
    if (!import.meta.client) return
    if (ticker) clearInterval(ticker)
    now.value = performance.now()
    ticker = setInterval(() => { now.value = performance.now() }, 250)
  }

  function remember(view: any) {
    game.value = view
    if (view?.id && import.meta.client) localStorage.setItem(KEY, view.id)
    // A new deadline only from a server reply, never from a remount or an animation.
    deadline.value = view?.phase === 'asking' && import.meta.client ? deadlineFrom(view.seconds_left, performance.now()) : 0
    wagerDeadline.value = view?.phase === 'wager' && import.meta.client ? deadlineFrom(view.wager?.seconds_left, performance.now()) : 0
    now.value = import.meta.client ? performance.now() : 0
  }

  /** Safe read (GET): resume after a reload, and reconcile after a hidden tab or a lost reply. */
  async function reconcile() {
    const id = game.value?.id ?? (import.meta.client ? localStorage.getItem(KEY) : null)
    if (!id) return
    const epoch = gate.epoch
    try {
      const view = await api(`/api/games/quiz/games/${id}`, { quiet: true })
      if (epoch === gate.epoch) remember(view)
    } catch (error: any) {
      if (epoch === gate.epoch && error?.status === 404) {
        if (import.meta.client) localStorage.removeItem(KEY)
        game.value = null
      }
    }
  }
  const resume = reconcile

  async function command(name: string, call: () => Promise<any>) {
    const epoch = gate.epoch
    try {
      return await gate.run(name, call, remember)
    } catch (error: any) {
      if (UNCERTAIN.includes(error?.status) && epoch === gate.epoch) {
        await reconcile()
        showProblem({ status: 0, code: 'network', message: 'The connection dropped. The game below is up to date: '
          + 'check it before trying again.' })
      }
      return 'failed'
    }
  }

  const start = (topic: string) => command('start', () => api('/api/games/quiz/games', { method: 'POST', body: { topic } }))
  const next = () => command('next', () => api(`/api/games/quiz/games/${game.value.id}/next`, { method: 'POST', body: {} }))
  async function answer(choice: number) {
    if (!game.value || game.value.answered || game.value.phase !== 'asking') return 'busy'
    pendingChoice.value = choice
    try {
      return await command('answer', () => api(`/api/games/quiz/games/${game.value.id}/answer`, { method: 'POST', body: { choice } }))
    } finally {
      pendingChoice.value = null
    }
  }
  /** Lock the final wager (0 up to the player's points; the server checks it). */
  const wager = (amount: number) => command('wager', () => api(`/api/games/quiz/games/${game.value.id}/wager`, { method: 'POST', body: { amount } }))
  const finish = () => command('finish', () => api(`/api/games/quiz/games/${game.value.id}/finish`, { method: 'POST', body: {} }))

  function onVisible() {
    if (!document.hidden && ['asking', 'wager'].includes(game.value?.phase)) reconcile() // server time did not pause
  }
  if (import.meta.client) {
    onMounted(() => { startTicker(); document.addEventListener('visibilitychange', onVisible) })
    onBeforeUnmount(() => { if (ticker) clearInterval(ticker); document.removeEventListener('visibilitychange', onVisible) })
  }

  function forget() {
    gate.reset()
    deadline.value = 0
    wagerDeadline.value = 0
    pendingChoice.value = null
    if (import.meta.client) localStorage.removeItem(KEY)
    game.value = null
  }

  return { game, busy, pending, pendingChoice, secondsLeft, wagerSecondsLeft, resume, reconcile, start, next, answer, wager,
    finish, forget }
}
