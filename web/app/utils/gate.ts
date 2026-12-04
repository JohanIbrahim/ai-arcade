// One pending command per game, shared by every view (3D scene, Classic panels, keyboard, touch).
// - A second command while one is pending is refused ('busy'), so a click and an Enter key cannot both send.
// - Each command remembers the "epoch" it started in. reset() (new game, sign-out, leaving the page) starts a new
//   epoch: a late answer from the old one is dropped ('stale') instead of overwriting the new game.
// - Nothing is retried here. A failed or uncertain command is reported to the caller, which reconciles with a
//   safe GET before offering the player another try (docs/3D_UPGRADE_RULES.md, rule 6).
export type GateResult = 'done' | 'busy' | 'stale' | 'failed'

export interface Gate {
  readonly pending: string | null
  readonly epoch: number
  run<T>(name: string, work: () => Promise<T>, apply: (value: T) => void): Promise<GateResult>
  reset(): void
}

export function createGate(onChange: (pending: string | null) => void = () => {}): Gate {
  let pending: string | null = null
  let epoch = 0

  function set(value: string | null) {
    pending = value
    onChange(value)
  }

  return {
    get pending() { return pending },
    get epoch() { return epoch },
    async run(name, work, apply) {
      if (pending) return 'busy'
      const mine = epoch
      set(name)
      try {
        const value = await work()
        if (mine !== epoch) return 'stale'
        apply(value)
        return 'done'
      } catch (error) {
        if (mine !== epoch) return 'stale'
        throw error
      } finally {
        if (mine === epoch) set(null)
      }
    },
    reset() {
      epoch += 1
      if (pending) set(null)
    },
  }
}
