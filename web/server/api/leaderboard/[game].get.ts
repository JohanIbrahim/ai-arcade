export default defineEventHandler((event) => {
  const game = getRouterParam(event, 'game') || ''
  if (!isGame(game)) return problem(event, 404, 'Not found.', 'not_found')
  return forward(event, `/leaderboard/${game}`)
})
