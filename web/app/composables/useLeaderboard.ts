export interface BoardRow { rank: number, username: string, game_id: string, score: number, games_played: number, effort: number }
export interface Board { game: string, rule: string, top: BoardRow[], me: BoardRow | null }

export const GAME_INFO = {
  mystery: { name: 'Midnight Mansion', framework: 'LangChain + LangGraph', score: 'Cases solved', effort: 'Questions',
    rules: 'Question five suspects, search the rooms, read the files, then accuse the killer and the weapon.' },
  kitchen: { name: 'Fridge Wars', framework: 'CrewAI', score: 'Critic points', effort: 'Redos',
    rules: 'List what is in your fridge; a crew of AI chefs cooks, checks allergies and a critic scores the dish.' },
  quiz: { name: 'Quiz Showdown', framework: 'Google ADK', score: 'Points', effort: 'Rounds',
    rules: 'Five rounds, 30 seconds each, against three AI contestants. Pick one of four answers.' },
} as const
export type GameName = keyof typeof GAME_INFO

export function useLeaderboard(game: GameName) {
  const board = ref<Board | null>(null)
  const loading = ref(false)
  async function load() {
    loading.value = true
    try {
      board.value = await api<Board>(`/api/leaderboard/${game}`, { quiet: true })
    } catch {
      board.value = null
    } finally {
      loading.value = false
    }
  }
  return { board, loading, load }
}

export function useHealth() {
  const health = useState<any>('health', () => null)
  async function load() {
    try {
      health.value = await $fetch('/api/health')
    } catch (error: any) {
      health.value = error?.data && typeof error.data === 'object' ? error.data : { status: 'down', games: {} }
    }
    return health.value
  }
  return { health, load }
}
