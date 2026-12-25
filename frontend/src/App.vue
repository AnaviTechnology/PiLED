<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import DashboardView from './views/DashboardView.vue'
import EffectsView from './views/EffectsView.vue'
import SegmentsView from './views/SegmentsView.vue'
import PresetsView from './views/PresetsView.vue'
import UsersView from './views/UsersView.vue'
import SettingsView from './views/SettingsView.vue'
import LoginView from './views/LoginView.vue'
import { store, user, theme, setTheme, applyTheme, initRealtime, loadMe, refresh, loadMeta, logout, changePassword } from './store'

const allTabs = [
  { id: 'dashboard', label: 'Dashboard' },
  { id: 'effects', label: 'Effects' },
  { id: 'segments', label: 'Segments' },
  { id: 'presets', label: 'Presets' },
  { id: 'settings', label: 'Settings' },
]
const isAdmin = computed(() => !user.value || user.value.role === 'admin')
// analog (PWM) strips have no pixels, so no segments
const analogOnly = computed(() => !!store.s?.outputs.length && store.s.outputs.every((o) => o.kind === 'analog'))
const tabs = computed(() => {
  const list = allTabs.filter((t) => t.id !== 'segments' || !analogOnly.value)
  if (isAdmin.value) return list
  return list.filter((t) => ['dashboard', 'effects', 'presets'].includes(t.id))
})
const active = ref('dashboard')
watch(tabs, (t) => { if (!t.some((x) => x.id === active.value)) active.value = 'dashboard' })

const ready = ref(false)
const showLogin = computed(() => ready.value && !user.value)

const showMenu = ref(false)
const showPw = ref(false)
const oldPw = ref('')
const newPw = ref('')
const pwMsg = ref('')
const pwErr = ref('')

function toggleTheme() { setTheme(theme.value === 'dark' ? 'light' : 'dark') }
function openUsers() { active.value = 'users'; showMenu.value = false }

onMounted(async () => {
  applyTheme()
  initRealtime()
  await loadMe()
  if (user.value) {
    refresh().catch(() => {})
    loadMeta().catch(() => {})
  }
  ready.value = true
})

async function doLogout() { showMenu.value = false; await logout() }
async function doChangePw() {
  pwErr.value = ''
  pwMsg.value = ''
  try {
    await changePassword(oldPw.value, newPw.value)
    pwMsg.value = 'Password changed — please sign in again.'
    oldPw.value = ''
    newPw.value = ''
    await logout()
  } catch (e: any) {
    pwErr.value = e.message
  }
}
</script>

<template>
  <LoginView v-if="showLogin" />
  <template v-else>
    <header class="top">
      <h1>PiLED</h1>
      <span class="fps" v-if="store.s">v{{ store.s.version }}</span>
      <button class="btn" @click="toggleTheme">{{ theme === 'dark' ? 'Light mode' : 'Dark mode' }}</button>
      <div class="menu-wrap">
        <button class="btn burger" aria-label="menu" @click="showMenu = !showMenu; showPw = false">☰</button>
        <div v-if="showMenu" class="overlay" @click="showMenu = false"></div>
        <div v-if="showMenu" class="menu panel">
          <div class="menu-user">{{ user?.username }}</div>
          <button class="menu-item" @click="showPw = !showPw">Change password</button>
          <div v-if="showPw" class="pw-form">
            <input type="password" v-model="oldPw" placeholder="current password" />
            <input type="password" v-model="newPw" placeholder="new password (min 8 chars)" />
            <button class="btn primary" @click="doChangePw">Change</button>
            <span class="muted" v-if="pwMsg">{{ pwMsg }}</span>
            <span v-if="pwErr" style="color: var(--danger); font-size: 13px">{{ pwErr }}</span>
          </div>
          <button v-if="isAdmin" class="menu-item" @click="openUsers">Manage users</button>
          <button class="menu-item danger" @click="doLogout">Logout</button>
        </div>
      </div>
    </header>

    <nav class="tabs">
      <button v-for="t in tabs" :key="t.id" :class="{ active: active === t.id }" @click="active = t.id">
        {{ t.label }}
      </button>
    </nav>
    <DashboardView v-if="active === 'dashboard'" />
    <EffectsView v-else-if="active === 'effects'" />
    <SegmentsView v-else-if="active === 'segments'" />
    <PresetsView v-else-if="active === 'presets'" />
    <UsersView v-else-if="active === 'users'" />
    <SettingsView v-else />
  </template>
</template>
