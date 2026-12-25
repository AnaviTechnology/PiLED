import { reactive, ref } from 'vue'
import { get, post, put, del, unauthorized } from './api/client'
import { connectWs, sendState } from './api/ws'

export interface SegmentState {
  // brightness is 0-100 %
  id: number; name: string; start: number; stop: number; on: boolean; brightness: number
  colors: number[][]; effect: string; speed: number; intensity: number
  palette: string | null; reverse: boolean; group: number; spacing: number
}

export interface OutputState {
  // brightness is 0-100 %
  id: string; name: string; kind: string; enabled: boolean; brightness: number
  start_index: number; length: number; channels: number; config: any
  segments: SegmentState[]
  driver: { ok: boolean; error: string; fps: number; detail: string; hardware: boolean; protocol: string }
}

export interface AppState {
  // brightness is 0-100 % (100% == 255)
  playlist: number
  on: boolean; brightness: number; color: number[]; white: number; kelvin: number
  effect: string; speed: number; intensity: number; palette: string | null
  outputs: OutputState[]; power: any; address_space: any; fps: number; version: string
}

export interface Me {
  username: string; role: string; authenticated: boolean; auth_enabled: boolean; theme?: string
}

export type ThemeMode = 'light' | 'dark'
export const theme = ref<ThemeMode>(
  (localStorage.getItem('piled-theme') as ThemeMode) || 'dark'
)

export function applyTheme(): void {
  document.documentElement.dataset.theme = theme.value
}

export async function setTheme(t: ThemeMode): Promise<void> {
  theme.value = t
  localStorage.setItem('piled-theme', t)
  applyTheme()
  if (user.value?.authenticated) {
    try { await put('/api/auth/me/theme', { theme: t }) } catch { /* offline: local only */ }
  }
}

export const store = reactive<{
  s: AppState | null
  preview: Record<string, any>
  effects: any[]
  palettes: any[]
  presets: any[]
  connected: boolean
}>({ s: null, preview: {}, effects: [], palettes: [], presets: [], connected: false })

export const user = ref<Me | null>(null)

export async function refresh(): Promise<void> {
  store.s = await get('/api/state')
}

export async function loadMeta(): Promise<void> {
  const [fx, pal, pre] = await Promise.all([
    get('/api/effects'), get('/api/palettes'), get('/api/presets'),
  ])
  store.effects = fx.effects
  store.palettes = pal.palettes
  store.presets = pre.presets
}

export function setState(patch: Record<string, unknown>): void {
  sendState(patch)
  if (store.s) {
    for (const k of Object.keys(patch)) (store.s as any)[k] = (patch as any)[k]
    // keep ON/OFF and brightness in sync locally too (the server enforces the
    // same rule: brightness 0% <=> OFF; ON restores the last non-zero brightness)
    if ('brightness' in patch) (store.s as any).on = Number(patch.brightness) > 0
    if (patch.on === false) (store.s as any).brightness = 0
  }
}

export async function createOutput(cfg: any): Promise<void> {
  await post('/api/outputs', cfg)
  await refresh()
  await loadMeta() // the available effects depend on the strip type
}
export async function updateOutput(id: string, cfg: any): Promise<void> {
  await put(`/api/outputs/${id}`, cfg)
  await refresh()
}
export async function deleteOutput(id: string): Promise<void> {
  await del(`/api/outputs/${id}`)
  await refresh()
  await loadMeta() // the available effects depend on the strip type
}
export async function setSegments(id: string, segments: SegmentState[]): Promise<void> {
  await put(`/api/outputs/${id}/segments`, { segments })
  await refresh()
}
export async function setPowerSettings(body: any): Promise<void> {
  await put('/api/power/settings', body)
}
export async function savePreset(name: string, quick = ''): Promise<void> {
  await post('/api/presets', { name, quick })
  await loadMeta()
}
export async function loadPreset(id: number): Promise<void> {
  await post(`/api/presets/${id}/load`, {})
  await refresh()
}
export async function playlistAction(action: 'stop' | 'next'): Promise<void> {
  await post(`/api/playlists/${action}`, {})
  await refresh()
}
export async function deletePreset(id: number): Promise<void> {
  await del(`/api/presets/${id}`)
  await loadMeta()
}

export async function loadMe(): Promise<void> {
  try {
    const me: Me = await get('/api/auth/me')
    user.value = me
    unauthorized.value = false
    if (me.authenticated && me.theme) {
      theme.value = me.theme as ThemeMode
      localStorage.setItem('piled-theme', theme.value)
    }
    applyTheme()
  } catch {
    user.value = null
  }
}

export async function login(username: string, password: string): Promise<void> {
  await post('/api/auth/login', { username, password })
  await loadMe()
  if (user.value) {
    await refresh()
    await loadMeta()
  }
}

export async function logout(): Promise<void> {
  try { await post('/api/auth/logout', {}) } catch { /* ignore */ }
  user.value = null
  store.s = null
  unauthorized.value = true
}

export async function changePassword(oldPw: string, newPw: string): Promise<void> {
  await post('/api/auth/change-password', { old_password: oldPw, new_password: newPw })
}

export async function loadAuthSettings(): Promise<{ enabled: boolean }> {
  return get('/api/auth/settings')
}
export async function setAuthEnabled(enabled: boolean): Promise<any> {
  return put('/api/auth/settings', { enabled })
}
export async function loadUsers(): Promise<any[]> {
  return (await get('/api/auth/users')).users
}
export async function addUser(username: string, password: string, role: string): Promise<any> {
  return post('/api/auth/users', { username, password, role })
}
export async function updateUser(name: string, patch: Record<string, unknown>): Promise<any> {
  return put(`/api/auth/users/${name}`, patch)
}
export async function deleteUser(name: string): Promise<any> {
  return del(`/api/auth/users/${name}`)
}

export function initRealtime(): void {
  connectWs((msg) => {
    if (msg.type === 'state') {
      store.s = msg.state
      store.preview = msg.preview || {}
      store.connected = true
    }
  })
}
