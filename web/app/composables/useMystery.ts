// Midnight Mansion: the one controller for the case, shared by the 3D scene and the HTML panel.
// One game at a time. The game id is kept in localStorage so a reload resumes it; it is not a secret (the
// gateway checks the game belongs to the signed-in player).
//
// Every command goes through the game's gate (useGameGate): one at a time, no double sends from click + Enter,
// and a late answer for an old game is dropped. Nothing is retried blindly: if a command's outcome is unknown
// (the connection dropped), the controller re-reads the game with a GET and shows what really happened.
const KEY = 'arcade.mystery.game'
const UNCERTAIN = [0, 502, 504] // the request may or may not have reached the game

export function useMystery() {
  const game = useState<any>('mystery-game', () => null)
  const streaming = useState<string>('mystery-streaming', () => '')
  const streamingFor = useState<string>('mystery-streaming-for', () => '')
  const { gate, pending, busy } = useGameGate('mystery')

  function remember(view: any) {
    game.value = view
    if (view?.id && import.meta.client) localStorage.setItem(KEY, view.id)
  }

  /** A safe read of the current case (GET). Used to resume and to reconcile after an uncertain command. */
  async function reconcile() {
    const id = game.value?.id ?? (import.meta.client ? localStorage.getItem(KEY) : null)
    if (!id) return null
    const epoch = gate.epoch
    try {
      const view = await api(`/api/games/mystery/games/${id}`, { quiet: true })
      if (epoch === gate.epoch) remember(view)
    } catch (error: any) {
      if (epoch === gate.epoch && error?.status === 404) {
        if (import.meta.client) localStorage.removeItem(KEY)
        game.value = null
      }
    }
    return game.value
  }

  const resume = reconcile

  async function act(path: string, body: any = {}) {
    if (!game.value) return 'failed'
    const id = game.value.id
    const epoch = gate.epoch
    try {
      return await gate.run(path, () => api(`/api/games/mystery/games/${id}/${path}`, { method: 'POST', body }), remember)
    } catch (error: any) {
      // api() has already shown the player what went wrong. If we cannot know whether the server did it (the
      // connection dropped or the gateway timed out), read the case instead of guessing or sending it again.
      if (UNCERTAIN.includes(error?.status) && epoch === gate.epoch) {
        await reconcile()
        showProblem({ status: 0, code: 'network', message: 'The connection dropped. The case below is up to date: '
          + 'check it before trying again.' })
      }
      return 'failed'
    }
  }

  async function start() {
    try {
      return await gate.run('start', () => api('/api/games/mystery/games', { method: 'POST', body: {} }), remember)
    } catch {
      return 'failed'
    }
  }

  // Ask with a streamed reply: tokens arrive as server-sent events, then the saved game.
  async function ask(suspect: string, question: string) {
    if (!game.value) return 'failed'
    const id = game.value.id
    const epoch = gate.epoch
    let uncertain = false
    try {
      return await gate.run('ask', async () => {
        streaming.value = ''
        streamingFor.value = suspect
        const reply = await fetch(`/api/games/mystery/games/${id}/ask/stream`, {
          method: 'POST', headers: { 'content-type': 'application/json', accept: 'text/event-stream' },
          body: JSON.stringify({ suspect, question }),
        }).catch(() => { uncertain = true; throw new Error('network') })
        if (!reply.ok || !reply.body) {
          const data = await reply.json().catch(() => ({}))
          // 401 before the stream started: the question was not asked. Refresh once through api().
          if (reply.status === 401) return api(`/api/games/mystery/games/${id}/ask`, { method: 'POST', body: { suspect, question } })
          showProblem({ status: reply.status, message: data.message || 'The house falls silent. Try again.',
            code: data.code || 'error', retryAfter: Number(data.retry_after) || Number(reply.headers.get('retry-after')) || undefined })
          throw new Error('refused')
        }
        const reader = reply.body.getReader()
        const decoder = new TextDecoder()
        let buffer = ''
        let finalGame: any = null
        try {
          while (true) {
            if (epoch !== gate.epoch) { await reader.cancel(); break } // a new case started: stop reading
            const { value, done } = await reader.read()
            if (done) break
            buffer += decoder.decode(value, { stream: true })
            const events = buffer.split('\n\n')
            buffer = events.pop() || ''
            for (const block of events) {
              const line = block.split('\n').find(part => part.startsWith('data: '))
              if (!line) continue
              const data = JSON.parse(line.slice(6))
              if (data.type === 'token' && epoch === gate.epoch) streaming.value += data.text
              else if (data.type === 'done') finalGame = data.game
              else if (data.type === 'error') showProblem({ status: 503, message: data.message, code: data.code })
            }
          }
        } catch {
          uncertain = true
        }
        if (!finalGame) uncertain = true
        if (uncertain) throw new Error('uncertain')
        return finalGame
      }, remember)
    } catch {
      if (uncertain && epoch === gate.epoch) {
        // We do not know whether the question was asked. Never resend it: read the case and show the truth.
        await reconcile()
        showProblem({ status: 0, code: 'network', message: 'The connection dropped during the answer. The case below '
          + 'is up to date: check the transcript before asking again.' })
      }
      return 'failed'
    } finally {
      if (epoch === gate.epoch) {
        streaming.value = ''
        streamingFor.value = ''
      }
    }
  }

  const search = (room: string) => act('search', { room })
  const files = (query: string) => act('files', { query })
  const accuse = (suspect: string, weapon: string) => act('accuse', { suspect, weapon })
  const confirm = (confirmed: boolean) => act('confirm', { confirmed })
  /** Show a found clue against a statement. The server's authored rules decide the ruling (Decision 125). */
  const present = (clue: string, statement: string) => act('present', { clue, statement })

  /** Leave this case: drop any late answer for it and forget it. */
  function forget() {
    gate.reset()
    streaming.value = ''
    streamingFor.value = ''
    if (import.meta.client) localStorage.removeItem(KEY)
    game.value = null
  }

  return { game, busy, pending, streaming, streamingFor, resume, reconcile, start, ask, search, files, accuse, confirm, present, forget }
}
