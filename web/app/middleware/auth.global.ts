// Comfort only: sends signed-out visitors to /login and signed-in players away from it.
// The gateway refuses every protected call by itself, whatever the page does.
export default defineNuxtRouteMiddleware(async (to) => {
  const { load } = useAuth()
  const user = await load()
  const open = to.path === '/login' || to.path === '/reset'
  if (!user && !open) return navigateTo('/login')
  if (user && to.path === '/login') return navigateTo('/')
})
