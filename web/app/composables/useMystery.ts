// Midnight Mansion: one game at a time. The game id is kept in localStorage so a reload resumes it;
// it is not a secret (the gateway checks the game belongs to the signed-in player).
const KEY = 'arcade.mystery.game'

export function useMystery() {
  const game = useState<any>('mystery-game', () => null)
  const busy = ref(false)
  const streaming = ref('')

  function remember(view: any) {
    game.value = view
    if (view?.id && import.meta.client) localStorage.setItem(KEY, view.id)
  }

  async function resume() {
    const id = import.meta.client ? localStorage.getItem(KEY) : null
    if (!id) return null
    try {
      remember(await api(`/api/games/mystery/games/${id}`, { quiet: true }))
    } catch {
      localStorage.removeItem(KEY)
      game.value = null
    }
    return game.value
  }

  async function act(path: string, body: any = {}) {
    if (!game.value) return
    busy.value = true
    try {
      remember(await api(`/api/games/mystery/games/${game.value.id}/${path}`, { method: 'POST', body }))
    } finally {
      busy.value = false
    }
  }

  async function start() {
    busy.value = true
    try {
      remember(await api('/api/games/mystery/games', { method: 'POST', body: {} }))
    } finally {
      busy.value = false
    }
  }

  // Ask with a streamed reply: tokens arrive as server-sent events, then the saved game.
  async function ask(suspect: string, question: string) {
    if (!game.value) return
    busy.value = true
    streaming.value = ''
    try {
      const reply = await fetch(`/api/games/mystery/games/${game.value.id}/ask/stream`, {
        method: 'POST', headers: { 'content-type': 'application/json', accept: 'text/event-stream' },
        body: JSON.stringify({ suspect, question }),
      })
      if (!reply.ok || !reply.body) {
        const data = await reply.json().catch(() => ({}))
        if (reply.status === 401) return await act('ask', { suspect, question })
        showProblem({ status: reply.status, message: data.message || 'The house falls silent. Try again.',
          code: data.code || 'error', retryAfter: Number(data.retry_after) || Number(reply.headers.get('retry-after')) || undefined })
        return
      }
      const reader = reply.body.getReader()
      const decoder = new TextDecoder()
      let buffer = ''
      while (true) {
        const { value, done } = await reader.read()
        if (done) break
        buffer += decoder.decode(value, { stream: true })
        const events = buffer.split('\n\n')
        buffer = events.pop() || ''
        for (const block of events) {
          const line = block.split('\n').find(part => part.startsWith('data: '))
          if (!line) continue
          const data = JSON.parse(line.slice(6))
          if (data.type === 'token') streaming.value += data.text
          else if (data.type === 'done') remember(data.game)
          else if (data.type === 'error') showProblem({ status: 503, message: data.message, code: data.code })
        }
      }
    } catch {
      showProblem({ status: 0, message: 'The connection dropped. Try again.', code: 'network' })
    } finally {
      streaming.value = ''
      busy.value = false
    }
  }

  const search = (room: string) => act('search', { room })
  const files = (query: string) => act('files', { query })
  const accuse = (suspect: string, weapon: string) => act('accuse', { suspect, weapon })
  const confirm = (confirmed: boolean) => act('confirm', { confirmed })
  function forget() {
    if (import.meta.client) localStorage.removeItem(KEY)
    game.value = null
  }

  return { game, busy, streaming, resume, start, ask, search, files, accuse, confirm, forget }
}
