<script setup lang="ts">
const { user, logoutAll } = useAuth()
const notice = useNotice()
const message = ref('')
const names = reactive({ username: '', current: '' })
const passwords = reactive({ current: '', password: '', again: '' })
const removal = reactive({ password: '', sure: false })
const rules = ref<{ allMet: boolean } | null>(null)
const busy = ref(false)

async function run(work: () => Promise<string>) {
  busy.value = true
  message.value = ''
  notice.value = null
  try {
    message.value = await work()
  } catch {
    // banner shows it
  } finally {
    busy.value = false
  }
}

const changeUsername = () => run(async () => {
  const me = await api<Player>('/api/auth/change-username', { method: 'POST',
    body: { current_password: names.current, username: names.username } })
  user.value = { username: me.username, game_id: me.game_id }
  names.current = ''
  return `Your username is now ${me.username}.`
})

const changePassword = () => run(async () => {
  const reply = await api<{ message: string }>('/api/auth/change-password', { method: 'POST',
    body: { current_password: passwords.current, new_password: passwords.password, new_password_again: passwords.again } })
  passwords.current = passwords.password = passwords.again = ''
  return reply.message
})

const deleteAccount = () => run(async () => {
  await api('/api/auth/account', { method: 'DELETE', body: { password: removal.password } })
  user.value = null
  if (import.meta.client) ['arcade.mystery.game', 'arcade.kitchen.order', 'arcade.quiz.game'].forEach(key => localStorage.removeItem(key))
  await navigateTo('/login')
  return ''
})
</script>

<template>
  <div style="max-width: 620px">
    <NuxtLink to="/">← Back to games</NuxtLink>
    <h1 style="margin-top:.6rem">Account</h1>
    <p class="muted">{{ user?.username }} · Game ID {{ user?.game_id }}. Your Game ID is what other players see on the boards, never your email.</p>
    <div v-if="message" class="notice ok">{{ message }}</div>

    <form class="card" @submit.prevent="changeUsername">
      <h2>Change username</h2>
      <div class="field"><label for="new-name">New username</label>
        <input id="new-name" v-model="names.username" maxlength="20" pattern="[A-Za-z0-9_]{3,20}" required></div>
      <div class="field"><label for="name-pass">Current password</label>
        <input id="name-pass" v-model="names.current" type="password" autocomplete="current-password" required></div>
      <button class="primary" style="margin-top:.8rem" :disabled="busy">Change username</button>
    </form>

    <form class="card" @submit.prevent="changePassword">
      <h2>Change password</h2>
      <div class="field"><label for="old-pass">Current password</label>
        <input id="old-pass" v-model="passwords.current" type="password" autocomplete="current-password" required></div>
      <div class="field"><label for="new-pass">New password</label>
        <input id="new-pass" v-model="passwords.password" type="password" autocomplete="new-password" maxlength="256" required></div>
      <div class="field"><label for="new-again">Type it again</label>
        <input id="new-again" v-model="passwords.again" type="password" autocomplete="new-password" maxlength="256" required>
        <PasswordRules ref="rules" :password="passwords.password" :again="passwords.again" :username="user?.username" /></div>
      <button class="primary" style="margin-top:.8rem" :disabled="busy || !rules?.allMet">Change password</button>
      <p class="small muted" style="margin-top:.6rem">Other devices are signed out when your password changes.</p>
    </form>

    <div class="card">
      <h2>Sign out everywhere</h2>
      <p class="muted">Ends every session of this account, on every device.</p>
      <button :disabled="busy" @click="logoutAll">Sign out everywhere</button>
    </div>

    <form class="card" @submit.prevent="deleteAccount">
      <h2>Delete account</h2>
      <p class="muted">Removes your account, your games and your places on every leaderboard. This cannot be undone.</p>
      <div class="field"><label for="del-pass">Password</label>
        <input id="del-pass" v-model="removal.password" type="password" autocomplete="current-password" required></div>
      <label class="row small" style="margin-top:.6rem"><input v-model="removal.sure" type="checkbox" style="width:auto"> I understand this is permanent</label>
      <button class="danger" style="margin-top:.8rem" :disabled="busy || !removal.sure || !removal.password">Delete my account</button>
    </form>
  </div>
</template>
