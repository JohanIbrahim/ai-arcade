// The player's graphics preferences for every game page, shared app-wide (one copy in useState).
// Defaults are used until the browser's saved choice is read on mount, so the first paint never depends on
// localStorage. Changing a preference never touches game state: the game controllers live elsewhere.
//
// There is one interface: the 3D stage with its HTML panel. If graphics fail (no WebGL 2, renderer error, lost
// context, a scene that never finishes loading), `failure` holds the reason; the game shell shows it with Retry
// inside the stage, and the HTML panel keeps working. Retry only rebuilds the scene: the game is untouched.
export function useGraphics() {
  const prefs = useState<GraphicsPrefs>('graphics-prefs', () => ({ ...DEFAULT_PREFS }))
  const loaded = useState<boolean>('graphics-loaded', () => false)
  const systemReduced = useState<boolean>('graphics-system-reduced', () => false)
  const failure = useState<string>('graphics-failure', () => '')
  const attempt = useState<number>('graphics-attempt', () => 0) // bump to rebuild the scene

  if (import.meta.client && !loaded.value) {
    loaded.value = true
    let saved: string | null = null
    try { saved = localStorage.getItem(GRAPHICS_KEY) } catch { /* storage blocked: use the defaults */ }
    prefs.value = parsePrefs(saved)
    const query = window.matchMedia?.('(prefers-reduced-motion: reduce)')
    systemReduced.value = !!query?.matches
    query?.addEventListener?.('change', (event) => { systemReduced.value = event.matches })
    watch(prefs, (value) => {
      try { localStorage.setItem(GRAPHICS_KEY, JSON.stringify(value)) } catch { /* private mode: keep in memory */ }
    }, { deep: true })
  }

  const reducedMotion = computed(() => wantsReducedMotion(prefs.value.motion, systemReduced.value))

  function reportFailure(reason: string) {
    failure.value = reason
  }
  function retry() {
    failure.value = ''
    attempt.value += 1
  }

  return { prefs, reducedMotion, failure, attempt, reportFailure, retry }
}
