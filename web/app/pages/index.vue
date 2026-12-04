<script setup lang="ts">
// The lobby: one card per game with a capture of its 3D scene, what you do in it, and Play or Resume.
// Resume only means this browser remembers a game id (the same key the game page resumes from); the game page
// still asks the server, and starts fresh if that game is gone.
const { user } = useAuth()
const { health, load } = useHealth()
const games = Object.entries(GAME_INFO) as [GameName, (typeof GAME_INFO)[GameName]][]
const SAVED_KEY: Record<GameName, string> = { mystery: 'arcade.mystery.game', kitchen: 'arcade.kitchen.order', quiz: 'arcade.quiz.game' }
const PITCH: Record<GameName, string> = {
  mystery: 'Walk the manor, question the suspects in the hall and search each room before you name the killer.',
  kitchen: 'Load the fridge, then watch the AI chefs cook, check allergies and face the critic.',
  quiz: 'Step onto your podium in the studio and race three AI contestants against the clock.',
}
const saved = ref<Record<string, boolean>>({})
onMounted(() => {
  load()
  try {
    saved.value = Object.fromEntries(games.map(([id]) => [id, !!localStorage.getItem(SAVED_KEY[id])]))
  } catch { /* storage blocked: every card simply offers Play */ }
})
const available = (game: string) => health.value?.games?.[game]?.available
</script>

<template>
  <div>
    <header class="lobby-head">
      <h1>Pick a game</h1>
      <p class="muted">Signed in as {{ user?.username }} ({{ user?.game_id }}). Three AI games, each played in 3D, each
        with its own leaderboard.</p>
    </header>
    <div class="grid grid-3">
      <article v-for="[id, info] in games" :key="id" :class="['card', 'game-card', id]">
        <div class="shot">
          <img :src="`/images/${id}.jpg`" :alt="`${info.name}: the 3D scene`" width="562" height="316" loading="lazy">
          <span :class="['badge', id]">{{ info.framework }}</span>
          <div class="title"><h2>{{ info.name }}</h2></div>
        </div>
        <div class="body">
          <p>{{ PITCH[id] }}</p>
          <p class="muted small">{{ info.rules }}</p>
          <p class="small">
            <span v-if="available(id) === true" class="badge good">online</span>
            <span v-else-if="available(id) === false" class="badge bad">offline right now</span>
            <span v-else class="badge">checking</span>
          </p>
          <div class="grow">
            <LeaderboardTable :game="id" compact />
          </div>
          <div class="actions">
            <NuxtLink :to="`/games/${id}`" class="button primary play">{{ saved[id] ? 'Resume' : 'Play' }}</NuxtLink>
            <NuxtLink :to="`/games/${id}/leaderboard`" class="button">Leaderboard</NuxtLink>
          </div>
        </div>
      </article>
    </div>
  </div>
</template>
