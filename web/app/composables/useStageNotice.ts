// The last problem (useNotice: an error, or "try again in N seconds" for a 429), as a line for an in-world surface
// (Decision 129). On game pages the screen-fixed banner is hidden; the page draws this line on its board, notebook
// or screen instead, and the screen-reader mirror announces it. The countdown ticks once a second and the notice
// clears itself when the wait is over.
import type { SurfaceLine } from '~/utils/surfaces'
import { INK } from '~/utils/surfaces'

export function useStageNotice() {
  const notice = useNotice()
  const now = ref(Date.now())
  let timer: ReturnType<typeof setInterval> | null = null
  onMounted(() => { timer = setInterval(() => { now.value = Date.now() }, 1000) })
  onBeforeUnmount(() => { if (timer) clearInterval(timer) })
  const secondsLeft = computed(() => notice.value?.until ? Math.max(0, Math.ceil((notice.value.until - now.value) / 1000)) : 0)
  watch(secondsLeft, (left) => { if (notice.value?.kind === 'wait' && left === 0) notice.value = null })
  const text = computed(() => {
    if (!notice.value) return ''
    if (notice.value.kind === 'wait') return notice.value.text.replace(/Try again in \d+ seconds\./, `Try again in ${secondsLeft.value} seconds.`)
    return notice.value.text
  })
  /** The notice as the first line of a surface (null when there is none). */
  const line = computed<SurfaceLine | null>(() => text.value
    ? { text: `⚠ ${text.value}`, color: notice.value?.kind === 'wait' ? INK.warn : INK.bad, bold: true, size: 0.9 }
    : null)
  function dismiss() { notice.value = null }
  return { text, line, dismiss, notice }
}
