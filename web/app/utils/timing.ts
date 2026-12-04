// Quiz countdown arithmetic (pure, tested). The server sends whole `seconds_left`; the page turns it into a
// deadline on a monotonic clock (performance.now()) when the reply arrives and counts down to it.
export function deadlineFrom(secondsLeft: number | undefined | null, receivedAt: number): number {
  return receivedAt + Math.max(0, Number(secondsLeft) || 0) * 1000
}

/** Whole seconds still shown (rounded up, never below 0). 0 when there is no deadline. */
export function remainingSeconds(deadline: number, now: number): number {
  if (!deadline) return 0
  return Math.max(0, Math.ceil((deadline - now) / 1000))
}
