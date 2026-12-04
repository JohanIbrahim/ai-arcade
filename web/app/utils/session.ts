// What this browser remembers about the signed-in player's games, and how it is forgotten.
//
// Each game keeps its public state in Nuxt state (one per tab) and its game id in localStorage, so a reload can
// resume through the game's own authorised GET. That memory belongs to ONE account: on sign-out, and when a
// different account signs in on the same browser, it is dropped, any command still in flight loses its right to
// update the page (gate reset = new epoch), and nothing of the previous player stays visible. The server still
// checks ownership of every id; this only stops the page from showing or reusing another player's data.
export const SAVED_GAME_KEYS = ['arcade.mystery.game', 'arcade.kitchen.order', 'arcade.quiz.game'] as const
const OWNER_KEY = 'arcade.owner'
const STATE_RESETS: Record<string, unknown> = {
  'mystery-game': null, 'mystery-streaming': '', 'mystery-streaming-for': '',
  'kitchen-order': null, 'kitchen-uncertain': false, 'kitchen-stalled': false, 'kitchen-checks': 0,
  'quiz-game': null, 'quiz-deadline': 0, 'quiz-pending-choice': null,
  'mystery-pending': null, 'kitchen-pending': null, 'quiz-pending': null,
}

/** Must run inside the Nuxt app context (use nuxtApp.runWithContext after an await). */
export function forgetPlayerGames() {
  const app = useNuxtApp() as any
  for (const gate of Object.values(app._arcadeGates ?? {}) as Gate[]) gate.reset()
  for (const [key, value] of Object.entries(STATE_RESETS)) useState(key).value = value
  if (!import.meta.client) return
  try {
    for (const key of SAVED_GAME_KEYS) localStorage.removeItem(key)
    localStorage.removeItem(OWNER_KEY)
  } catch { /* storage blocked: nothing was saved there either */ }
}

/** Called whenever the signed-in account is known: a different account than last time starts clean. */
export function claimBrowserFor(gameId: string) {
  if (!import.meta.client) return
  let owner: string | null = null
  try { owner = localStorage.getItem(OWNER_KEY) } catch { return }
  if (owner && owner !== gameId) forgetPlayerGames()
  try { localStorage.setItem(OWNER_KEY, gameId) } catch { /* ignore */ }
}
