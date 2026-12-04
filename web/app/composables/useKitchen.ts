// Fridge Wars: the one controller for an order, shared by the 3D kitchen and the Classic panels.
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
const KEY = 'arcade.kitchen.order'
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

  return { order, busy, pending, cooking, uncertain, stalled, checks, resume, checkAgain, submit, clear, stop }
}
