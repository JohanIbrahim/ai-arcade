// The player's graphics preferences for every game page, shared app-wide (one copy in useState).
// Defaults are used until the browser's saved choice is read on mount, so the first paint never depends on
// localStorage. Changing a preference never touches game state: the game controllers live elsewhere.
export function useGraphics() {
  const prefs = useState<GraphicsPrefs>('graphics-prefs', () => ({ ...DEFAULT_PREFS }))
  const loaded = useState<boolean>('graphics-loaded', () => false)
  const systemReduced = useState<boolean>('graphics-system-reduced', () => false)
  // Why 3D is off right now, when it was switched off for the player (unsupported, failed, context lost).
  const fallbackReason = useState<string>('graphics-fallback', () => '')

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
  const show3d = computed(() => prefs.value.view === '3d' && !fallbackReason.value)

  function useClassic(reason: string) {
    fallbackReason.value = reason
  }
  function retry3d() {
    fallbackReason.value = ''
    prefs.value.view = '3d'
  }

  return { prefs, reducedMotion, show3d, fallbackReason, useClassic, retry3d }
}
