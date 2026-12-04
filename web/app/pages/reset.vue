<script setup lang="ts">
// The emailed link is /reset#token=...  The fragment never reaches any server. Read it once, keep it in
// memory, wipe it from the address bar and history, then show the "new password" form.
const token = useState<string>('reset-token', () => '')
onMounted(async () => {
  const hash = window.location.hash
  if (hash.startsWith('#token=')) token.value = decodeURIComponent(hash.slice('#token='.length))
  history.replaceState(null, '', '/reset')
  await navigateTo('/login', { replace: true })
})
</script>

<template>
  <p class="muted dots">Opening the reset form</p>
</template>
