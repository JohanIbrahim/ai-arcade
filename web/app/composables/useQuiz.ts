// Quiz Showdown: the server holds the clock and the answer key; the page only shows seconds left.
const KEY = 'arcade.quiz.game'

export function useQuiz() {
  const game = useState<any>('quiz-game', () => null)
  const busy = ref(false)
  const secondsLeft = ref(0)
  let ticker: ReturnType<typeof setInterval> | null = null

  function tick() {
    if (ticker) clearInterval(ticker)
    secondsLeft.value = game.value?.seconds_left ?? 0
    if (game.value?.phase !== 'asking') return
    ticker = setInterval(() => {
      secondsLeft.value = Math.max(0, secondsLeft.value - 1)
      if (secondsLeft.value === 0 && ticker) clearInterval(ticker)
    }, 1000)
  }

  function remember(view: any) {
    game.value = view
    if (view?.id && import.meta.client) localStorage.setItem(KEY, view.id)
    tick()
  }

  async function resume() {
    const id = import.meta.client ? localStorage.getItem(KEY) : null
    if (!id) return
    try {
      remember(await api(`/api/games/quiz/games/${id}`, { quiet: true }))
    } catch {
      localStorage.removeItem(KEY)
      game.value = null
    }
  }

  async function run(call: () => Promise<any>) {
    busy.value = true
    try {
      remember(await call())
    } finally {
      busy.value = false
    }
  }

  const start = (topic: string) => run(() => api('/api/games/quiz/games', { method: 'POST', body: { topic } }))
  const next = () => run(() => api(`/api/games/quiz/games/${game.value.id}/next`, { method: 'POST', body: {} }))
  const answer = (choice: number) => run(() => api(`/api/games/quiz/games/${game.value.id}/answer`,
    { method: 'POST', body: { choice } }))
  const finish = () => run(() => api(`/api/games/quiz/games/${game.value.id}/finish`, { method: 'POST', body: {} }))

  function forget() {
    if (ticker) clearInterval(ticker)
    if (import.meta.client) localStorage.removeItem(KEY)
    game.value = null
  }

  return { game, busy, secondsLeft, resume, start, next, answer, finish, forget }
}
