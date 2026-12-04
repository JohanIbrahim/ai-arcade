<script setup lang="ts">
// Sign in, create account, forgot password and reset password.
// The reset token arrives in the URL fragment (#token=...), never the query string: it is read once,
// kept in memory, sent in the request body, and the fragment is removed from the address bar at once.
const { login, register, forgot, reset } = useAuth()
const { health, load: loadHealth } = useHealth()
// The Player build without email: say so instead of offering a link that never arrives.
const resetOff = computed(() => health.value?.password_reset === false)
const notice = useNotice()
const route = useRoute()
type Tab = 'signin' | 'register' | 'forgot' | 'reset'
const resetToken = useState<string>('reset-token', () => '')
const tab = ref<Tab>(resetToken.value ? 'reset' : (route.query.tab === 'register' ? 'register' : 'signin'))
const busy = ref(false)
const done = ref('')
const form = reactive({ email: '', username: '', password: '', again: '' })
const rules = ref<{ allMet: boolean } | null>(null)

onMounted(() => {
  if (!health.value) loadHealth()
  const hash = window.location.hash
  if (hash.startsWith('#token=')) {
    resetToken.value = decodeURIComponent(hash.slice('#token='.length))
    history.replaceState(null, '', window.location.pathname)
    tab.value = 'reset'
  }
})

function choose(next: Tab) {
  tab.value = next
  done.value = ''
  notice.value = null
  form.password = ''
  form.again = ''
}

async function submit() {
  busy.value = true
  done.value = ''
  try {
    if (tab.value === 'signin') {
      await login(form.email, form.password)
      await navigateTo('/')
    } else if (tab.value === 'register') {
      await register(form.email, form.username, form.password, form.again)
      await login(form.email, form.password)
      await navigateTo('/')
    } else if (tab.value === 'forgot') {
      done.value = (await forgot(form.email)).message
    } else {
      done.value = (await reset(resetToken.value, form.password, form.again)).message
      resetToken.value = ''
      tab.value = 'signin'
    }
  } catch {
    // the banner shows the message
  } finally {
    busy.value = false
    if (tab.value !== 'reset') form.password = tab.value === 'signin' ? form.password : ''
  }
}

const canSubmit = computed(() => {
  if (busy.value) return false
  if (tab.value === 'signin') return !!form.email && !!form.password
  if (tab.value === 'forgot') return !!form.email && !resetOff.value
  if (tab.value === 'reset') return !!resetToken.value && !!rules.value?.allMet
  return !!form.email && !!form.username && !!rules.value?.allMet
})
</script>

<template>
  <div style="max-width: 460px; margin: 2rem auto">
    <h1>Welcome to the AI Arcade</h1>
    <p class="muted">Three games, one account. Sign in to play.</p>
    <div class="tabs" role="tablist">
      <button :class="{ active: tab === 'signin' }" role="tab" @click="choose('signin')">Sign in</button>
      <button :class="{ active: tab === 'register' }" role="tab" @click="choose('register')">Create account</button>
      <button :class="{ active: tab === 'forgot' }" role="tab" @click="choose('forgot')">Forgot password</button>
      <button v-if="resetToken" :class="{ active: tab === 'reset' }" role="tab" @click="choose('reset')">New password</button>
    </div>
    <div v-if="done" class="notice ok">{{ done }}</div>
    <div v-if="tab === 'forgot' && resetOff" class="notice">
      Password reset is off. The person who installed the arcade can add an email in "Model settings" to turn it on.
    </div>
    <form class="card" @submit.prevent="submit">
      <div v-if="tab !== 'reset'" class="field">
        <label for="email">Email</label>
        <input id="email" v-model="form.email" type="email" autocomplete="email" maxlength="320" required>
      </div>
      <div v-if="tab === 'register'" class="field">
        <label for="username">Username (3 to 20 letters, numbers or _)</label>
        <input id="username" v-model="form.username" autocomplete="username" maxlength="20" pattern="[A-Za-z0-9_]{3,20}" required>
      </div>
      <p v-if="tab === 'reset' && !resetToken" class="muted">Open the link from your email to set a new password.</p>
      <div v-if="tab !== 'forgot'" class="field">
        <label for="password">{{ tab === 'reset' ? 'New password' : 'Password' }}</label>
        <input id="password" v-model="form.password" type="password" maxlength="256"
               :autocomplete="tab === 'signin' ? 'current-password' : 'new-password'" required>
      </div>
      <div v-if="tab === 'register' || tab === 'reset'" class="field">
        <label for="again">Type the password again</label>
        <input id="again" v-model="form.again" type="password" maxlength="256" autocomplete="new-password" required>
        <PasswordRules ref="rules" :password="form.password" :again="form.again" :email="form.email" :username="form.username" />
      </div>
      <div class="row" style="margin-top: 1rem">
        <button class="primary" type="submit" :disabled="!canSubmit">
          {{ { signin: 'Sign in', register: 'Create account', forgot: 'Send reset link', reset: 'Set new password' }[tab] }}
        </button>
        <span v-if="busy" class="muted dots">Working</span>
      </div>
      <p v-if="tab === 'forgot' && !resetOff" class="small muted" style="margin-top:.8rem">
        If that email has an account, a link is on its way. It works once, for 30 minutes.
      </p>
    </form>
  </div>
</template>
