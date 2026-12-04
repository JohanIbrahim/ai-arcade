// One way for pages to call the server. It sends cookies (same origin), refreshes an expired
// session once on 401, shows "Try again in N seconds" on 429, and turns every failure into a
// friendly message with the gateway's {message, code, retry_after} shape.
export interface ApiError { status: number, message: string, code: string, retryAfter?: number }

export interface Notice { kind: 'error' | 'wait' | 'ok', text: string, until?: number }

export const useNotice = () => useState<Notice | null>('notice', () => null)

let refreshing: Promise<boolean> | null = null

async function refreshSession(): Promise<boolean> {
  if (!refreshing) {
    refreshing = $fetch('/api/auth/refresh', { method: 'POST' }).then(() => true).catch(() => false)
      .finally(() => { setTimeout(() => { refreshing = null }, 0) })
  }
  return refreshing
}

export function toApiError(error: any): ApiError {
  const status = error?.response?.status ?? error?.statusCode ?? 0
  const data = error?.data ?? error?.response?._data ?? {}
  const header = Number(error?.response?.headers?.get?.('retry-after'))
  const retryAfter = Number(data?.retry_after) || (Number.isFinite(header) && header > 0 ? header : undefined)
  let message = typeof data?.message === 'string' ? data.message : ''
  if (!message) {
    message = status === 0 ? 'The arcade cannot be reached. Check your connection and try again.'
      : status >= 500 ? 'The game had a problem. Try again in a moment.' : 'That did not work. Try again.'
  }
  return { status, message, code: typeof data?.code === 'string' ? data.code : 'error', retryAfter }
}

export function showProblem(error: ApiError) {
  const notice = useNotice()
  if (error.status === 429) {
    const seconds = error.retryAfter ?? 30
    notice.value = { kind: 'wait', text: `${error.message} Try again in ${seconds} seconds.`, until: Date.now() + seconds * 1000 }
  } else {
    notice.value = { kind: 'error', text: error.message }
  }
}

export async function api<T = any>(path: string, options: { method?: string, body?: any, quiet?: boolean,
  noRefresh?: boolean } = {}): Promise<T> {
  const call = () => $fetch<T>(path, { method: (options.method || 'GET') as any, body: options.body })
  try {
    return await call()
  } catch (raw: any) {
    let error = toApiError(raw)
    if (error.status === 401 && !options.noRefresh && await refreshSession()) {
      try {
        return await call()
      } catch (again: any) {
        error = toApiError(again)
      }
    }
    if (error.status === 401 && !options.noRefresh) {
      useState('user').value = null
      if (useRoute().path !== '/login') await navigateTo('/login')
    }
    if (!options.quiet) showProblem(error)
    throw error
  }
}
