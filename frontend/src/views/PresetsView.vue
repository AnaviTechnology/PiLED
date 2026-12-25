<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { store, user, savePreset, loadPreset, deletePreset, playlistAction, loadMeta } from '../store'
import { get, post, put } from '../api/client'

const name = ref('')
const quick = ref('')
const isAdmin = computed(() => user.value?.role === 'admin')

async function save() {
  if (!name.value) return
  await savePreset(name.value, quick.value)
  name.value = ''
  quick.value = ''
}

// Playlists (AI-generated)
const playlists = ref<any[]>([])
const defaultDuration = ref(0)
const playlistErr = ref('')
const emptyForm = () => ({ id: null as number | null, name: '', items: [] as any[], repeat: 0, shuffle: false, end: null as number | null })
const form = ref(emptyForm())
const playing = computed(() => store.s?.playlist ?? -1)

async function loadPlaylists() {
  const r = await get('/api/playlists')
  playlists.value = r.playlists
  defaultDuration.value = r.default_duration
}

function addItem() {
  form.value.items.push({ preset: store.presets[0].id, duration: defaultDuration.value })
}

function edit(p: any) {
  form.value = { id: p.id, name: p.name, items: p.items.map((i: any) => ({ ...i })), repeat: p.repeat, shuffle: p.shuffle, end: p.end }
}

async function savePlaylist() {
  playlistErr.value = ''
  const { id, ...body } = form.value
  try {
    if (id === null) await post('/api/playlists', body)
    else await put(`/api/playlists/${id}`, body)
    form.value = emptyForm()
    await loadPlaylists()
  } catch (e: any) {
    playlistErr.value = e.message
  }
}

async function removePlaylist(id: number) {
  await deletePreset(id)
  await loadPlaylists()
}

const presetName = (id: number) => store.presets.find((p) => p.id === id)?.name ?? '(deleted)'
const summary = (p: any) => p.items.map((i: any) => `${presetName(i.preset)} ${i.duration}s`).join(', ')

onMounted(async () => {
  await loadMeta()
  await loadPlaylists()
})
</script>

<template>
  <div class="panel" v-if="isAdmin">
    <h2>Save current state as preset</h2>
    <div class="row">
      <input type="text" v-model="name" placeholder="Preset name" style="max-width:240px" />
      <input type="text" v-model="quick" placeholder="Quick label" style="max-width:100px" />
      <button class="btn primary" @click="save">Save preset</button>
    </div>
  </div>
  <div class="panel">
    <h2>Presets ({{ store.presets.length }})</h2>
    <table v-if="store.presets.length">
      <tr><th>id</th><th>name</th><th>quick</th><th></th></tr>
      <tr v-for="p in store.presets" :key="p.id">
        <td>{{ p.id }}</td>
        <td>{{ p.name }}</td>
        <td>{{ p.quick }}</td>
        <td class="row">
          <button class="btn primary" @click="loadPreset(p.id)">Load</button>
          <button class="btn danger" v-if="isAdmin" @click="deletePreset(p.id)">Delete</button>
        </td>
      </tr>
    </table>
    <p class="muted" v-else>No presets yet.</p>
  </div>
  <div class="panel">
    <h2>Playlists ({{ playlists.length }})</h2>
    <table v-if="playlists.length">
      <tr><th>id</th><th>name</th><th>presets</th><th></th></tr>
      <tr v-for="p in playlists" :key="p.id">
        <td>{{ p.id }}</td>
        <td>{{ p.name }} <span class="badge ok" v-if="playing === p.id">playing</span></td>
        <td>{{ summary(p) }}</td>
        <td class="row">
          <template v-if="playing === p.id">
            <button class="btn" @click="playlistAction('next')">Next</button>
            <button class="btn" @click="playlistAction('stop')">Stop</button>
          </template>
          <button class="btn primary" v-else @click="loadPreset(p.id)">Play</button>
          <button class="btn" v-if="isAdmin" @click="edit(p)">Edit</button>
          <button class="btn danger" v-if="isAdmin" @click="removePlaylist(p.id)">Delete</button>
        </td>
      </tr>
    </table>
    <p class="muted" v-else>No playlists yet.</p>
  </div>
  <div class="panel" v-if="isAdmin">
    <h2>{{ form.id === null ? 'New playlist' : 'Edit playlist' }}</h2>
    <p class="muted" v-if="!store.presets.length">Save at least one preset first.</p>
    <div class="col" v-else>
      <input type="text" v-model="form.name" placeholder="Playlist name" style="max-width:240px" />
      <div class="row" v-for="(item, n) in form.items" :key="n">
        <span>{{ n + 1 }}.</span>
        <select v-model="item.preset" style="width:200px">
          <option v-for="p in store.presets" :key="p.id" :value="p.id">{{ p.name }}</option>
        </select>
        <input type="number" v-model.number="item.duration" min="0.5" step="0.5" style="width:90px" /> seconds
        <button class="btn danger" @click="form.items.splice(n, 1)">Remove</button>
      </div>
      <div class="row"><button class="btn" @click="addItem">Add preset</button></div>
      <div class="row" style="align-items:flex-end">
        <div><label>repeat (0 = forever)</label><input type="number" v-model.number="form.repeat" min="0" style="width:90px" /></div>
        <div><label><input type="checkbox" v-model="form.shuffle" /> shuffle</label></div>
        <div v-if="form.repeat > 0"><label>then show</label>
          <select v-model="form.end" style="width:200px">
            <option :value="null">last entry</option>
            <option v-for="p in store.presets" :key="p.id" :value="p.id">{{ p.name }}</option>
          </select>
        </div>
      </div>
      <div class="row">
        <button class="btn primary" :disabled="!form.name || !form.items.length" @click="savePlaylist">Save playlist</button>
        <button class="btn" @click="form = emptyForm()">Clear</button>
        <span v-if="playlistErr" style="color: var(--danger)">{{ playlistErr }}</span>
      </div>
    </div>
  </div>
</template>
