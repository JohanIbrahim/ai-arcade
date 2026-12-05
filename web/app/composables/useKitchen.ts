// Fridge Wars: the one controller for an order, shared by the 3D kitchen and the HTML panel.
// Send one order, then poll the job until it is served, refused or failed.
//
// Polling (one GET at a time, never overlapping): every 1.5 s for the first 20 checks, then every 3 s; a 429
// waits for Retry-After; network errors back off (3, 6, 12 s ...) and stop after 6 in a row with "Check again".
// Hidden tab: polling pauses and re-reads once on return. At most 300 checks per page visit. The gateway allows
// 120 reads a minute per player, so even the fastest pace (40 a minute) leaves room for the leaderboard.
//
// Order creation is never retried. If its reply is lost (network, 502, 504) we cannot know whether the kitchen
// took it: the service has no "list my orders" endpoint, so the page says so instead of sending it again. If it
// did take it, a second Cook press while that dish cooks gets the service's 409 ("still cooking").
//
// Timed rounds (Decision 126): a round holds the theme, the server's 60-second timer and the latest saved basket.
// The page opens (or resumes) the round, says "ready" once the scene can be used (the timer starts then, on the
// server), saves the basket as it changes (plain code, no model call; throttled to stay well under the per-minute
// action limit), and submits at the counter. At the deadline the server submits the saved basket itself; the page
// only re-reads the round. A refresh reads the same round: the timer never restarts and no second order is made.
const KEY = 'arcade.kitchen.order'
const ROUND_KEY = 'arcade.kitchen.round'
const SAVE_GAP_MS = 2500 // at most one basket save per 2.5 s (24 a minute, under the 30-a-minute action limit)
const DONE = ['served', 'refused', 'failed']
const UNCERTAIN = [0, 502, 504]
export const ALLERGIES = ['peanut', 'tree_nut', 'dairy', 'egg', 'gluten', 'shellfish']
export const MAX_INGREDIENTS = 12
const FAST_MS = 1500
const SLOW_MS = 3000
const FAST_CHECKS = 20
const MAX_CHECKS = 300
const MAX_FAILURES = 6

export function useKitchen() {
  const order = useState<any>('kitchen-order', () => null)
  const uncertain = useState<boolean>('kitchen-uncertain', () => false)
  const stalled = useState<boolean>('kitchen-stalled', () => false)
  const checks = useState<number>('kitchen-checks', () => 0)
  const { gate, pending, busy } = useGameGate('kitchen')
  const round = useState<any>('kitchen-round', () => null)
  /** When the round's timer ends, in this browser's clock (from the server's seconds_left). */
  const deadline = useState<number>('kitchen-deadline', () => 0)
  const saving = ref(false)
  let timer: ReturnType<typeof setTimeout> | null = null
  let inFlight = false
  let failures = 0
  let pausedId = ''

  const cooking = computed(() => !!order.value && !DONE.includes(order.value.status))

  function stop() {
    if (timer) clearTimeout(timer)
    timer = null
  }

  function schedule(id: string, ms: number) {
    stop()
    timer = setTimeout(() => poll(id), ms)
  }

  async function poll(id: string) {
    if (inFlight) return
    if (import.meta.client && document.hidden) { pausedId = id; return } // read again when the tab is back
    const epoch = gate.epoch
    inFlight = true
    let delay = checks.value < FAST_CHECKS ? FAST_MS : SLOW_MS
    try {
      const view = await api(`/api/games/kitchen/orders/${id}`, { quiet: true })
      if (epoch !== gate.epoch) return // a new order started meanwhile: drop this answer
      order.value = view
      failures = 0
      stalled.value = false
    } catch (error: any) {
      if (epoch !== gate.epoch) return
      if (error?.status === 404) {
        if (import.meta.client) localStorage.removeItem(KEY)
        order.value = null
        return
      }
      if (error?.status === 429) delay = Math.max(delay, (error.retryAfter ?? 10) * 1000)
      else {
        failures += 1
        if (failures >= MAX_FAILURES) { stalled.value = true; return }
        delay = Math.min(30000, 1500 * 2 ** failures)
      }
    } finally {
      inFlight = false
    }
    checks.value += 1
    if (order.value && !DONE.includes(order.value.status)) {
      if (checks.value >= MAX_CHECKS) stalled.value = true
      else schedule(id, delay)
    }
  }

  function onVisible() {
    if (!document.hidden && pausedId) {
      const id = pausedId
      pausedId = ''
      poll(id)
    }
  }
  if (import.meta.client) {
    onMounted(() => document.addEventListener('visibilitychange', onVisible))
    onBeforeUnmount(() => { document.removeEventListener('visibilitychange', onVisible); stop() })
  }

  /** Read the saved order (GET only). Never creates one. */
  async function resume() {
    const id = order.value?.id ?? (import.meta.client ? localStorage.getItem(KEY) : null)
    if (!id) return
    checks.value = 0
    failures = 0
    await poll(id)
  }

  /** "Check again" after polling stopped: one fresh GET, then normal polling. */
  async function checkAgain() {
    stalled.value = false
    checks.value = 0
    failures = 0
    if (order.value?.id) await poll(order.value.id)
  }

  async function submit(ingredients: string[], allergies: string[], servings: number) {
    uncertain.value = false
    try {
      return await gate.run('order', () => api<{ id: string, status: string }>('/api/games/kitchen/orders', {
        method: 'POST', body: { ingredients, allergies, servings } }), (made) => {
        if (import.meta.client) localStorage.setItem(KEY, made.id)
        order.value = { id: made.id, status: made.status, stage: 'queued', request: { ingredients, allergies, servings } }
        checks.value = 0
        failures = 0
        stalled.value = false
        poll(made.id)
      })
    } catch (error: any) {
      if (UNCERTAIN.includes(error?.status)) uncertain.value = true
      return 'failed' // api() has already shown the message (including the 409 "still cooking")
    }
  }

  function clear() {
    stop()
    gate.reset()
    pausedId = ''
    uncertain.value = false
    stalled.value = false
    if (import.meta.client) localStorage.removeItem(KEY)
    order.value = null
  }

  // ---- rounds ----
  let roundTimer: ReturnType<typeof setTimeout> | null = null
  let saveTimer: ReturnType<typeof setTimeout> | null = null
  let lastSave = 0
  let queued: { ingredients: string[], allergies: string[], servings: number } | null = null
  let saveChain: Promise<unknown> = Promise.resolve()

  function adopt(view: any) {
    if (!view) return
    round.value = view
    if (import.meta.client) localStorage.setItem(ROUND_KEY, view.id)
    deadline.value = view.seconds_left == null ? 0 : Date.now() + view.seconds_left * 1000
    if (view.order && (!order.value || order.value.id !== view.order.id)) {
      if (import.meta.client) localStorage.setItem(KEY, view.order.id)
      order.value = view.order
      checks.value = 0
      failures = 0
      if (!DONE.includes(view.order.status)) poll(view.order.id)
    }
    watchDeadline()
  }
  /** While the timer runs, re-read the round just after the deadline (the server submits or ends it). */
  function watchDeadline() {
    if (roundTimer) clearTimeout(roundTimer)
    roundTimer = null
    if (round.value?.status !== 'selecting' || !deadline.value) return
    roundTimer = setTimeout(() => readRound(0), Math.max(300, deadline.value - Date.now() + 400))
  }
  async function readRound(tries = 0) {
    const id = round.value?.id
    if (!id) return
    const epoch = gate.epoch
    try {
      const view = await api(`/api/games/kitchen/rounds/${id}`, { quiet: true })
      if (epoch !== gate.epoch) return
      adopt(view)
      if (view.status === 'selecting' && Date.now() >= deadline.value && tries < 10) {
        roundTimer = setTimeout(() => readRound(tries + 1), 1000)
      }
    } catch (error: any) {
      if (epoch !== gate.epoch) return
      if (error?.status === 404) { forgetRound(); return }
      if (tries < 10) roundTimer = setTimeout(() => readRound(tries + 1), 2000)
    }
  }
  /** Resume the saved round (GET), else open one (POST: the server returns an open round if there is one). */
  async function openRound(fresh = false) {
    const id = !fresh && import.meta.client ? localStorage.getItem(ROUND_KEY) : null
    if (id) {
      try {
        adopt(await api(`/api/games/kitchen/rounds/${id}`, { quiet: true }))
        return 'done'
      } catch (error: any) {
        if (error?.status !== 404) return 'failed'
        forgetRound()
      }
    }
    try {
      return await gate.run('round', () => api('/api/games/kitchen/rounds', { method: 'POST', body: {} }), adopt)
    } catch {
      return 'failed'
    }
  }
  /** The scene and its controls are usable: start the server timer (once; repeating it changes nothing). */
  async function ready() {
    const id = round.value?.id
    if (!id || round.value.status !== 'waiting') return
    try { adopt(await api(`/api/games/kitchen/rounds/${id}/ready`, { method: 'POST', body: {} })) } catch { /* shown */ }
  }
  /** Save the basket soon (throttled). The last change always gets saved; a submit flushes it first. */
  function saveBasket(ingredients: string[], allergies: string[], servings: number) {
    if (round.value?.status !== 'selecting') return
    queued = { ingredients: [...ingredients], allergies: [...allergies], servings }
    if (saveTimer) return
    saveTimer = setTimeout(flush, Math.max(400, lastSave + SAVE_GAP_MS - Date.now()))
  }
  function flush() {
    if (saveTimer) clearTimeout(saveTimer)
    saveTimer = null
    const body = queued
    const id = round.value?.id
    queued = null
    if (!body || !id) return saveChain
    lastSave = Date.now()
    const epoch = gate.epoch
    saving.value = true
    saveChain = saveChain.then(() => api(`/api/games/kitchen/rounds/${id}/basket`, { method: 'POST', body, quiet: true })
      .then((view: any) => { if (epoch === gate.epoch && round.value?.id === id) adopt(view) })
      .catch((error: any) => { if (error?.status === 409 && epoch === gate.epoch) readRound(0) })
      .finally(() => { saving.value = false }))
    return saveChain
  }
  /** Serve early at the counter: save the latest basket, then submit (idempotent on the server). */
  async function submitRound() {
    const id = round.value?.id
    if (!id) return 'failed'
    await flush()
    try {
      return await gate.run('order', () => api(`/api/games/kitchen/rounds/${id}/submit`, { method: 'POST', body: {} }), adopt)
    } catch (error: any) {
      if (UNCERTAIN.includes(error?.status)) await readRound(0) // never resend: read what happened
      return 'failed'
    }
  }
  function forgetRound() {
    if (roundTimer) clearTimeout(roundTimer)
    if (saveTimer) clearTimeout(saveTimer)
    roundTimer = null
    saveTimer = null
    queued = null
    round.value = null
    deadline.value = 0
    if (import.meta.client) localStorage.removeItem(ROUND_KEY)
  }
  /** A new round after a finished or empty one. */
  async function newRound() {
    clear()
    forgetRound()
    return openRound(true)
  }
  // Leaving the page saves the last basket change at once (never lost to the throttle) and stops the timers.
  if (import.meta.client) onBeforeUnmount(() => { if (roundTimer) clearTimeout(roundTimer); if (queued) flush() })

  return { order, busy, pending, cooking, uncertain, stalled, checks, resume, checkAgain, submit, clear, stop,
    round, deadline, saving, openRound, ready, saveBasket, submitRound, newRound, readRound }
}
