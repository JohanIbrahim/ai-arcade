<script setup lang="ts">
// The rules are shown before typing and tick live. The gateway checks them again (and the common-password list).
const props = defineProps<{ password: string, again: string, email?: string, username?: string }>()
const rules = computed(() => {
  const password = props.password
  const lower = password.toLowerCase()
  return [
    { text: 'At least 10 characters', met: password.length >= 10 },
    { text: 'At most 256 characters', met: password.length > 0 && password.length <= 256 },
    { text: 'Not the same as your email or username', met: password.length > 0
        && lower !== (props.email || '').trim().toLowerCase() && lower !== (props.username || '').trim().toLowerCase() },
    { text: 'Both passwords match', met: password.length > 0 && password === props.again },
  ]
})
const allMet = computed(() => rules.value.every(rule => rule.met))
defineExpose({ allMet })
</script>

<template>
  <ul class="checklist" aria-live="polite">
    <li v-for="rule in rules" :key="rule.text" :class="{ met: rule.met }">{{ rule.text }}</li>
    <li class="small">Common passwords such as "password123" are refused.</li>
  </ul>
</template>
