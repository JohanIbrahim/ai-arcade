// Fullscreen or windowed play for one element (the game frame). Shared by every game page through GameShell.vue.
//
// Two separate things:
// - prefs.fullscreen: the player's saved wish (the graphics settings in localStorage). Only the explicit buttons
//   change it. Browsers allow fullscreen only from a click, so a saved wish is never applied on page load: the
//   page offers an "Enter fullscreen" button instead.
// - active: the ACTUAL mode, read only from document.fullscreenElement and the fullscreenchange event. It turns
//   true only after the browser really went fullscreen; a refused request, an unsupported browser, Escape or any
//   other exit is picked up from the browser itself.
// Switching mode only resizes the page: the 3D canvas follows through its ResizeObserver, and no game request is
// ever sent from here.
import type { Ref } from 'vue'

export function useFullscreen(target: Ref<HTMLElement | null>, toggle?: Ref<HTMLElement | null>) {
  const { prefs } = useGraphics()
  const active = ref(false)
  const message = ref('')

  function supported() {
    return import.meta.client && !!document.fullscreenEnabled && typeof target.value?.requestFullscreen === 'function'
  }

  function sync() {
    const was = active.value
    active.value = import.meta.client && !!target.value && document.fullscreenElement === target.value
    if (was && !active.value) {
      // Left fullscreen (our button, Escape or the browser): if focus was lost, put it back on the toggle.
      nextTick(() => {
        const current = document.activeElement
        if (!current || current === document.body || !current.isConnected) toggle?.value?.focus({ preventScroll: true })
      })
    }
  }

  function refused() {
    message.value = 'The browser did not allow fullscreen. You can keep playing in the window.'
    sync()
  }

  /** Must be called directly from the player's click, before any await: browsers require that user gesture. */
  function enter() {
    message.value = ''
    if (!supported()) {
      message.value = 'Fullscreen is not available in this browser. You can keep playing in the window.'
      return
    }
    let request: Promise<void> | undefined
    try {
      request = target.value!.requestFullscreen({ navigationUI: 'hide' })
    } catch {
      refused()
      return
    }
    Promise.resolve(request).then(() => {
      sync()
      if (active.value) prefs.value.fullscreen = true // remembered only once it really worked
    }).catch(refused)
    // Some embedded browsers never answer the request at all: say so instead of leaving the player guessing.
    clearTimeout(waiting)
    waiting = setTimeout(() => {
      if (!active.value && !message.value) message.value = 'Fullscreen did not start here. You can keep playing in the window.'
    }, 3000)
  }
  let waiting: ReturnType<typeof setTimeout> | undefined

  function exit() {
    message.value = ''
    prefs.value.fullscreen = false // the player chose the window
    if (import.meta.client && document.fullscreenElement) {
      document.exitFullscreen().catch(() => {}).finally(sync)
    }
  }

  onMounted(() => {
    document.addEventListener('fullscreenchange', sync)
    document.addEventListener('fullscreenerror', refused)
    sync()
  })
  onBeforeUnmount(() => {
    clearTimeout(waiting)
    document.removeEventListener('fullscreenchange', sync)
    document.removeEventListener('fullscreenerror', refused)
    // Leaving the page while fullscreen: return to the normal window (the saved wish stays as it is).
    if (active.value && document.fullscreenElement === target.value) document.exitFullscreen().catch(() => {})
  })

  const preferred = computed(() => prefs.value.fullscreen)
  return { active, preferred, message, enter, exit }
}
