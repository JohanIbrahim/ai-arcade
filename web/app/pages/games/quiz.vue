<script setup lang="ts">
const { game, busy, secondsLeft, resume, start, next, answer, finish, forget } = useQuiz()
const topic = ref('General Knowledge')
const TOPICS = ['General Knowledge', 'World History', 'Science', 'Geography', 'Sport', 'Music', 'Films', 'Food']
const board = ref<{ load: () => void } | null>(null)
const NAMES: Record<string, string> = { player: 'You', rookie: 'Rookie', professor: 'Professor', joker: 'Joker' }

onMounted(resume)
const last = computed(() => game.value?.history?.[game.value.history.length - 1])
const showingReveal = computed(() => game.value?.phase === 'ready' && last.value)
const finished = computed(() => game.value?.status === 'finished')
watch(finished, (now) => { if (now) setTimeout(() => board.value?.load(), 800) })
const go = (work: () => Promise<any>) => work().catch(() => {})

function optionClass(index: number) {
  if (!showingReveal.value) return game.value?.player_choice === index ? 'chosen' : ''
  if (index === last.value.correct) return 'right'
  return last.value.player_choice === index ? 'wrong' : ''
}
</script>

<template>
  <GameFrame>
    <div class="row spread">
      <NuxtLink to="/">← Back to games</NuxtLink>
      <NuxtLink to="/games/quiz/leaderboard">Full leaderboard</NuxtLink>
    </div>
    <h1 style="margin-top:.6rem">Quiz Showdown</h1>
    <div class="game-layout">
      <section class="stack">
        <form v-if="!game" class="card" @submit.prevent="go(() => start(topic))">
          <h2>Choose a topic</h2>
          <p class="muted small">Five rounds against Rookie, the Professor and the Joker. 30 seconds per question, 10 points per right answer.</p>
          <div class="row">
            <select v-model="topic" style="width:auto" aria-label="Topic"><option v-for="t in TOPICS" :key="t">{{ t }}</option></select>
            <input v-model="topic" maxlength="40" placeholder="or type your own" style="flex:1" aria-label="Custom topic">
            <button class="primary" :disabled="busy || !topic.trim()">Start</button>
          </div>
        </form>

        <template v-else>
          <div class="card">
            <div class="row spread">
              <span><strong>{{ game.topic }}</strong> · round {{ game.round }} of {{ game.rounds }}</span>
              <span class="steps"><span v-for="n in game.rounds" :key="n" :class="n < game.round || (n === game.round && game.phase === 'ready') ? 'done' : n === game.round ? 'now' : ''">{{ n }}</span></span>
            </div>
          </div>

          <div v-if="game.phase === 'asking' && game.question" class="card">
            <div class="row spread small"><span>Time left</span><span>{{ secondsLeft }}s</span></div>
            <div class="timer" role="progressbar" :aria-valuenow="secondsLeft" aria-valuemin="0" :aria-valuemax="game.answer_seconds">
              <div :style="{ width: `${(secondsLeft / game.answer_seconds) * 100}%` }" />
            </div>
            <h2 style="margin-top:1rem">{{ game.question.question }}</h2>
            <div class="options">
              <button v-for="(option, index) in game.question.options" :key="index" :class="optionClass(index)"
                      :disabled="busy || game.answered" @click="go(() => answer(index))">
                <strong>{{ 'ABCD'[index] }}</strong>&nbsp; {{ option }}
              </button>
            </div>
            <p v-if="game.answered" class="small muted" style="margin-top:.6rem">Answer locked in{{ game.late ? ' (too late, it scores 0)' : '' }}.</p>
            <p v-else-if="secondsLeft === 0" class="small muted" style="margin-top:.6rem">Time is up.</p>
            <button class="primary" style="margin-top:.8rem" :disabled="busy" @click="go(finish)">
              {{ busy ? 'The panel is answering…' : 'Reveal the answer' }}</button>
          </div>

          <div v-if="showingReveal" class="card">
            <p class="muted"><em>{{ last.host }}</em></p>
            <h2>{{ last.question }}</h2>
            <div class="options">
              <button v-for="(option, index) in last.options" :key="index" :class="optionClass(index)" disabled>
                <strong>{{ 'ABCD'[index] }}</strong>&nbsp; {{ option }}</button>
            </div>
            <table style="margin-top:.8rem">
              <thead><tr><th>Contestant</th><th>Pick</th><th>Why</th></tr></thead>
              <tbody>
                <tr><td>You</td><td>{{ last.player_choice === null ? '–' : 'ABCD'[last.player_choice] }}{{ last.late ? ' (late)' : '' }}</td><td></td></tr>
                <tr v-for="(pick, name) in last.contestants" :key="name">
                  <td>{{ NAMES[name] ?? name }}</td><td :class="pick.choice === last.correct ? 'right' : ''">{{ 'ABCD'[pick.choice] }}</td>
                  <td class="small">{{ pick.reason }}</td>
                </tr>
              </tbody>
            </table>
            <div class="row" style="margin-top:.8rem">
              <button v-if="!finished" class="primary" :disabled="busy" @click="go(next)">
                {{ busy ? 'Writing the next question…' : 'Next question' }}</button>
              <template v-else>
                <strong>Game over.</strong>
                <button class="primary" @click="forget">Play again</button>
              </template>
            </div>
          </div>

          <div v-if="game.phase === 'ready' && game.round === 0" class="card">
            <button class="primary" :disabled="busy" @click="go(next)">{{ busy ? 'Writing the question…' : 'First question' }}</button>
          </div>
        </template>
      </section>

      <aside class="stack">
        <div v-if="game" class="card">
          <h3>Scoreboard</h3>
          <table><tbody>
            <tr v-for="(points, name) in game.scores" :key="name" :class="{ me: name === 'player' }">
              <td>{{ NAMES[name] ?? name }}</td><td>{{ points }}</td></tr>
          </tbody></table>
        </div>
        <div class="card"><LeaderboardTable ref="board" game="quiz" compact /></div>
      </aside>
    </div>
  </GameFrame>
</template>
