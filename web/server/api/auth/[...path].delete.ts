// DELETE /api/auth/account -> gateway DELETE /auth/account (needs the password in the body).
export default defineEventHandler((event) => {
  if (getRouterParam(event, 'path') !== 'account') return problem(event, 404, 'Not found.', 'not_found')
  return forward(event, '/auth/account')
})
