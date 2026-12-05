<script setup lang="ts">
const { user, logout } = useAuth()
const { health, load } = useHealth()
onMounted(load)
const route = useRoute()
// Game pages use the full width: the 3D stage is the main surface and the header stays compact.
const playing = computed(() => /^\/games\/(mystery|kitchen|quiz)\/?$/.test(route.path))
const status = computed(() => {
  if (!health.value) return { text: 'checking', kind: '' }
  // games_provider is what the game services report they are really running (checked on every health call).
  const model = health.value.model?.games_provider ?? health.value.model?.provider
  const practice = model === 'fake'
  if (health.value.status === 'ok') {
    if (model === 'mixed') return { text: 'model: mixed', kind: 'bad' }
    return { text: practice ? 'Practice model' : `Real model: ${model ?? 'online'}`, kind: 'good' }
  }
  if (health.value.status === 'degraded') return { text: 'some games offline', kind: 'bad' }
  return { text: 'server offline', kind: 'bad' }
})
</script>

<template>
  <div :class="{ playing }">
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
    <main :class="['page', { wide: playing }]">
      <!-- On a game page the notice is written on the game's own in-world surface instead (Decision 129). -->
      <NoticeBanner v-if="!playing" />
      <slot />
    </main>
  </div>
</template>
