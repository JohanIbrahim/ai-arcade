<script setup lang="ts">
// One game's board: top 10 (username and Game ID, never an email) and the player's own rank.
const props = defineProps<{ game: GameName, compact?: boolean }>()
const { board, loading, load } = useLeaderboard(props.game)
const { user } = useAuth()
const info = GAME_INFO[props.game]
onMounted(load)
defineExpose({ load })
</script>

<template>
  <div>
    <div class="row spread">
      <h3>{{ info.name }} leaderboard</h3>
      <button class="small" :disabled="loading" @click="load">Refresh</button>
    </div>
    <p v-if="board && !compact" class="muted small">{{ board.rule }}</p>
    <p v-if="loading && !board" class="muted dots">Loading</p>
    <p v-else-if="!board" class="muted">The leaderboard is not available right now.</p>
    <p v-else-if="!board.top.length" class="muted">No finished games yet. Be the first.</p>
    <table v-else>
      <thead>
        <tr><th>#</th><th>Player</th><th>{{ info.score }}</th><th v-if="!compact">Games</th><th v-if="!compact">{{ info.effort }}</th></tr>
      </thead>
      <tbody>
        <tr v-for="row in (compact ? board.top.slice(0, 5) : board.top)" :key="row.game_id" :class="{ me: row.game_id === user?.game_id }">
          <td>{{ row.rank }}</td>
          <td>{{ row.username }} <span class="muted small">{{ row.game_id }}</span></td>
          <td>{{ row.score }}</td>
          <td v-if="!compact">{{ row.games_played }}</td>
          <td v-if="!compact">{{ row.effort }}</td>
        </tr>
      </tbody>
    </table>
    <p v-if="board?.me" class="small" style="margin-top:.6rem">
      Your rank: <strong>#{{ board.me.rank }}</strong> with {{ board.me.score }} ({{ board.me.games_played }} games)
    </p>
    <p v-else-if="board" class="small muted" style="margin-top:.6rem">Finish a game to get a rank.</p>
  </div>
</template>
