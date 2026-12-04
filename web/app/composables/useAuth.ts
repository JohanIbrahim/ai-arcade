// The signed-in player. The session itself is an HttpOnly cookie the page cannot read;
// this only keeps the public part (username and Game ID) for the header and the pages.
export interface Player { username: string, game_id: string }

export function useAuth() {
  const user = useState<Player | null>('user', () => null)
  const checked = useState<boolean>('user-checked', () => false)

  async function load(force = false) {
    if (checked.value && !force) return user.value
    try {
      const me = await api<Player>('/api/me', { quiet: true })
      user.value = { username: me.username, game_id: me.game_id }
    } catch {
      user.value = null
    }
    checked.value = true
    return user.value
  }

  async function login(email: string, password: string) {
    const me = await api<Player>('/api/auth/login', { method: 'POST', body: { email, password }, noRefresh: true })
    user.value = { username: me.username, game_id: me.game_id }
    checked.value = true
    useNotice().value = null
    return user.value
  }

  async function register(email: string, username: string, password: string, passwordAgain: string) {
    return api<Player>('/api/auth/register', { method: 'POST', noRefresh: true,
      body: { email, username, password, password_again: passwordAgain } })
  }

  async function logout() {
    try { await api('/api/auth/logout', { method: 'POST', quiet: true, noRefresh: true }) } catch {}
    user.value = null
    await navigateTo('/login')
  }

  async function logoutAll() {
    await api('/api/auth/logout-all', { method: 'POST' })
    user.value = null
    await navigateTo('/login')
  }

  const forgot = (email: string) => api<{ message: string }>('/api/auth/forgot', { method: 'POST', body: { email }, noRefresh: true })
  const reset = (token: string, password: string, passwordAgain: string) => api<{ message: string }>(
    '/api/auth/reset', { method: 'POST', body: { token, password, password_again: passwordAgain }, noRefresh: true })
  const refresh = () => api<Player>('/api/auth/refresh', { method: 'POST', noRefresh: true, quiet: true })

  return { user, checked, load, login, register, logout, logoutAll, forgot, reset, refresh }
}
