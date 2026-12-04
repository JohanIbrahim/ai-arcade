<script setup lang="ts">
const route = useRoute()
const game = computed(() => String(route.params.game) as GameName)
const known = computed(() => game.value in GAME_INFO)
</script>

<template>
  <div style="max-width: 760px">
    <div class="row spread">
      <NuxtLink to="/">← Back to games</NuxtLink>
      <NuxtLink v-if="known" :to="`/games/${game}`">Play {{ GAME_INFO[game].name }}</NuxtLink>
    </div>
    <div v-if="known" class="card" style="margin-top:1rem">
      <LeaderboardTable :key="game" :game="game" />
    </div>
    <div v-else class="card" style="margin-top:1rem">
      <h2>No such game</h2>
      <p class="muted">There are three boards: Midnight Mansion, Fridge Wars and Quiz Showdown.</p>
    </div>
  </div>
</template>
