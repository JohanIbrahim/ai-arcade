// The one request gate of a game (see utils/gate.ts), shared by everything on the page: the 3D scene, the Classic
// panels, buttons, Enter keys and touch. It lives on the Nuxt app instance (one per browser tab), not in a
// component, so switching 3D/Classic, changing quality or remounting the canvas never resets it or loses a
// pending command. `pending` is the name of the command in flight (null when idle) for the UI to show.
export function useGameGate(game: 'mystery' | 'kitchen' | 'quiz') {
  const pending = useState<string | null>(`${game}-pending`, () => null)
  const app = useNuxtApp() as any
  app._arcadeGates ??= {}
  const gate: Gate = app._arcadeGates[game] ??= createGate((value) => { pending.value = value })
  const busy = computed(() => pending.value !== null)
  return { gate, pending, busy }
}
