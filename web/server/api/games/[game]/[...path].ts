// /api/games/<game>/<path> -> gateway /games/<game>/<path>. GET and POST only; the gateway checks the
// allow-list again. Server-sent events (the mystery interrogation) are streamed straight through.
const SAFE_PATH = /^[A-Za-z0-9_\-/]{1,200}$/

export default defineEventHandler((event) => {
  const game = getRouterParam(event, 'game') || ''
  const path = getRouterParam(event, 'path') || ''
  const method = event.method.toUpperCase()
  if (!isGame(game) || !SAFE_PATH.test(path) || path.includes('//')) {
    return problem(event, 404, 'Not found.', 'not_found')
  }
  if (method !== 'GET' && method !== 'POST') return problem(event, 405, 'Not allowed.', 'not_allowed')
  const stream = path.endsWith('/stream') || (getRequestHeader(event, 'accept') || '').includes('text/event-stream')
  return forward(event, `/games/${game}/${path}`, { stream })
})
