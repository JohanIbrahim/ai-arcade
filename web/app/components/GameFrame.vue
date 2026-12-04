<script setup lang="ts">
// The frame around one game page: everything inside it (HUD, 3D or Classic view, panels, dialogs, messages) goes
// fullscreen together. Windowed is the normal page. Switching never remounts the game: the same elements stay,
// only their size changes.
const frame = ref<HTMLElement | null>(null)
const toggle = ref<HTMLButtonElement | null>(null)
const { active, preferred, message, enter, exit } = useFullscreen(frame, toggle)
</script>

<template>
  <div ref="frame" :class="['game-frame', { 'is-fullscreen': active }]">
    <div class="frame-bar">
      <button ref="toggle" type="button" :class="['small', { primary: preferred && !active }]" :aria-pressed="active"
              @click="active ? exit() : enter()">
        {{ active ? 'Exit fullscreen' : 'Enter fullscreen' }}
      </button>
      <span v-if="active" class="small muted">Esc also returns to the window.</span>
      <span v-else-if="preferred && !message" class="small muted">You played fullscreen last time.</span>
      <span v-if="message" class="small fallback-note" role="status">{{ message }}</span>
    </div>
    <!-- The page's message banner lives outside this frame, so show it here too while fullscreen. -->
    <NoticeBanner v-if="active" />
    <slot />
  </div>
</template>
