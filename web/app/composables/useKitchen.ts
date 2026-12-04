// Fridge Wars: send one order, then poll the job until it is served, refused or failed.
const KEY = 'arcade.kitchen.order'
const DONE = ['served', 'refused', 'failed']
export const ALLERGIES = ['peanut', 'tree_nut', 'dairy', 'egg', 'gluten', 'shellfish']

export function useKitchen() {
  const order = useState<any>('kitchen-order', () => null)
  const busy = ref(false)
  let timer: ReturnType<typeof setTimeout> | null = null

  const cooking = computed(() => !!order.value && !DONE.includes(order.value.status))

  function stop() {
    if (timer) clearTimeout(timer)
    timer = null
  }

  async function poll(id: string) {
    stop()
    try {
      order.value = await api(`/api/games/kitchen/orders/${id}`, { quiet: true })
    } catch (error: any) {
      if (error?.status === 404) {
        if (import.meta.client) localStorage.removeItem(KEY)
        order.value = null
        return
      }
    }
    if (order.value && !DONE.includes(order.value.status)) timer = setTimeout(() => poll(id), 1200)
  }

  async function resume() {
    const id = import.meta.client ? localStorage.getItem(KEY) : null
    if (id) await poll(id)
  }

  async function submit(ingredients: string[], allergies: string[], servings: number) {
    busy.value = true
    try {
      const made = await api<{ id: string, status: string }>('/api/games/kitchen/orders', {
        method: 'POST', body: { ingredients, allergies, servings } })
      if (import.meta.client) localStorage.setItem(KEY, made.id)
      order.value = { id: made.id, status: made.status, stage: 'queued', request: { ingredients, allergies, servings } }
      await poll(made.id)
    } finally {
      busy.value = false
    }
  }

  function clear() {
    stop()
    if (import.meta.client) localStorage.removeItem(KEY)
    order.value = null
  }

  return { order, busy, cooking, resume, submit, clear, stop }
}
