<script setup lang="ts">
import { ref } from 'vue'
import { login } from '../store'

const username = ref('')
const password = ref('')
const error = ref('')
const busy = ref(false)

async function submit() {
  busy.value = true
  error.value = ''
  try {
    await login(username.value, password.value)
  } catch (e: any) {
    error.value = e.message.includes('401') ? 'Invalid username or password' : e.message
  }
  busy.value = false
}
</script>

<template>
  <div class="panel" style="max-width: 340px; margin: 80px auto">
    <h1 style="color: var(--accent); margin-top: 0">PiLED</h1>
    <h2>Sign in</h2>
    <div class="col">
      <input type="text" v-model="username" placeholder="username" autocomplete="username" />
      <input type="password" v-model="password" placeholder="password" autocomplete="current-password" @keyup.enter="submit" />
      <button class="btn primary" :disabled="busy" @click="submit">Sign in</button>
      <span v-if="error" style="color: #ff6b6b; font-size: 13px">{{ error }}</span>
    </div>
  </div>
</template>
