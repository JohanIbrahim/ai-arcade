<script setup lang="ts">
const { user, logout } = useAuth()
const { health, load } = useHealth()
onMounted(load)
const status = computed(() => {
  if (!health.value) return { text: 'checking', kind: '' }
  const model = health.value.model?.provider
  const practice = model === 'fake'
  if (health.value.status === 'ok') return { text: practice ? 'practice model' : `model: ${model ?? 'online'}`, kind: 'good' }
  if (health.value.status === 'degraded') return { text: 'some games offline', kind: 'bad' }
  return { text: 'server offline', kind: 'bad' }
})
</script>

<template>
  <div>
    <header class="top">
      <div class="inner">
        <NuxtLink to="/" class="logo">AI <span>Arcade</span></NuxtLink>
        <span :class="['badge', status.kind]" title="Server status">{{ status.text }}</span>
        <span class="spacer" />
        <template v-if="user">
          <span class="small">{{ user.username }} <span class="muted">{{ user.game_id }}</span></span>
          <NuxtLink to="/account" class="button small">Account</NuxtLink>
          <button class="small" @click="logout">Sign out</button>
        </template>
        <NuxtLink v-else to="/login" class="button small">Sign in</NuxtLink>
      </div>
    </header>
    <main class="page">
      <NoticeBanner />
      <slot />
    </main>
  </div>
</template>
