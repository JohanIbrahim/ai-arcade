<script setup lang="ts">
const { user } = useAuth()
const { health, load } = useHealth()
const games = Object.entries(GAME_INFO) as [GameName, (typeof GAME_INFO)[GameName]][]
onMounted(load)
const available = (game: string) => health.value?.games?.[game]?.available
</script>

<template>
  <div>
    <h1>Pick a game</h1>
    <p class="muted">Signed in as {{ user?.username }} ({{ user?.game_id }}). Each game has its own leaderboard.</p>
    <div class="grid grid-3">
      <article v-for="[id, info] in games" :key="id" :class="['card', 'game-card', id]">
        <div class="row spread">
          <h2>{{ info.name }}</h2>
          <span :class="['badge', id]">{{ info.framework }}</span>
        </div>
        <p>{{ info.rules }}</p>
        <p class="small">
          <span v-if="available(id) === true" class="badge good">online</span>
          <span v-else-if="available(id) === false" class="badge bad">offline right now</span>
          <span v-else class="badge">checking</span>
        </p>
        <div class="grow">
          <LeaderboardTable :game="id" compact />
        </div>
        <div class="row">
          <NuxtLink :to="`/games/${id}`" class="button primary">Play</NuxtLink>
          <NuxtLink :to="`/games/${id}/leaderboard`" class="button">Full leaderboard</NuxtLink>
        </div>
      </article>
    </div>
  </div>
</template>
