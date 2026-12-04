// "Play this celebration once": every sound or reaction for a game event is keyed by that event (game id +
// round, order id + outcome, ...). A key fires at most once per browser tab session, so polling, a resize, a 3D
// retry, a remount or reopening a finished game never replays it. Pages also only call this from watchers that
// saw the state CHANGE while they were open, so restored history is never celebrated.
const KEY = 'arcade.fx'
const MAX = 200
let memory: string[] | null = null

function load(): string[] {
  if (memory) return memory
  try { memory = JSON.parse(sessionStorage.getItem(KEY) || '[]') } catch { memory = [] }
  if (!Array.isArray(memory)) memory = []
  return memory
}

/** True the first time `key` is seen in this tab (then never again). */
export function firstTime(key: string): boolean {
  if (!import.meta.client || !key) return false
  const seen = load()
  if (seen.includes(key)) return false
  seen.push(key)
  if (seen.length > MAX) seen.splice(0, seen.length - MAX)
  try { sessionStorage.setItem(KEY, JSON.stringify(seen)) } catch { /* memory only */ }
  return true
}
