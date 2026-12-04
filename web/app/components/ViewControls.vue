<script setup lang="ts">
// The graphics bar above a game: 3D or Classic view, quality, motion, and Reset camera. Changing any of these
// changes only how the game is drawn, never the game itself (the controller and the form state stay put).
defineProps<{ canReset: boolean }>()
const emit = defineEmits<{ reset: [] }>()
const { prefs, show3d, fallbackReason, retry3d } = useGraphics()

function choose(view: GameView) {
  if (view === '3d' && fallbackReason.value) retry3d()
  else prefs.value.view = view
}
</script>

<template>
  <div class="view-controls">
    <div class="segmented" role="group" aria-label="View">
      <button type="button" :aria-pressed="show3d" :class="{ chosen: show3d }" @click="choose('3d')">3D view</button>
      <button type="button" :aria-pressed="!show3d" :class="{ chosen: !show3d }" @click="choose('classic')">Classic view</button>
    </div>
    <template v-if="show3d">
      <label class="small inline">Quality
        <select v-model="prefs.quality" aria-label="Graphics quality">
          <option value="low">Low</option><option value="medium">Medium</option><option value="high">High</option>
        </select>
      </label>
      <label class="small inline">Motion
        <select v-model="prefs.motion" aria-label="Motion">
          <option value="auto">System setting</option><option value="reduce">Reduced</option><option value="full">Full</option>
        </select>
      </label>
      <button type="button" class="small" :disabled="!canReset" @click="emit('reset')">Reset camera</button>
    </template>
    <p v-if="fallbackReason" class="small fallback" role="status">
      3D is off: {{ fallbackReason }} The game continues in Classic view.
      <button type="button" class="small" @click="retry3d">Try 3D again</button>
    </p>
  </div>
</template>
