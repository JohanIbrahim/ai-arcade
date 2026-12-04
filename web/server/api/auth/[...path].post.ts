// POST /api/auth/<action> -> gateway /auth/<action>. Only these actions are forwarded.
const ACTIONS = new Set([
  'register', 'login', 'logout', 'logout-all', 'refresh', 'forgot', 'reset', 'change-password', 'change-username',
])

export default defineEventHandler((event) => {
  const action = getRouterParam(event, 'path') || ''
  if (!ACTIONS.has(action)) return problem(event, 404, 'Not found.', 'not_found')
  return forward(event, `/auth/${action}`)
})
