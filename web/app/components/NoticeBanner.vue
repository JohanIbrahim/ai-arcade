<script setup lang="ts">
// Shows the last problem: "Try again in N seconds" for a 429 (counting down), or a plain error.
const notice = useNotice()
const now = ref(Date.now())
let timer: ReturnType<typeof setInterval> | null = null
onMounted(() => { timer = setInterval(() => { now.value = Date.now() }, 1000) })
onBeforeUnmount(() => { if (timer) clearInterval(timer) })
const secondsLeft = computed(() => notice.value?.until ? Math.max(0, Math.ceil((notice.value.until - now.value) / 1000)) : 0)
watch(secondsLeft, (left) => { if (notice.value?.kind === 'wait' && left === 0) notice.value = null })
const text = computed(() => {
  if (!notice.value) return ''
  if (notice.value.kind === 'wait') return notice.value.text.replace(/Try again in \d+ seconds\./, `Try again in ${secondsLeft.value} seconds.`)
  return notice.value.text
})
</script>

<template>
  <div v-if="notice" :class="['notice', notice.kind]" role="alert">
    <div class="row spread">
      <span>{{ text }}</span>
      <button class="small" aria-label="Close message" @click="notice = null">×</button>
    </div>
  </div>
</template>
