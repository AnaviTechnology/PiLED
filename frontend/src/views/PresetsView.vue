<script setup lang="ts">
import { computed, ref } from 'vue'
import { store, user, savePreset, loadPreset, deletePreset } from '../store'

const name = ref('')
const quick = ref('')
const isAdmin = computed(() => user.value?.role === 'admin')

async function save() {
  if (!name.value) return
  await savePreset(name.value, quick.value)
  name.value = ''
  quick.value = ''
}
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
</template>
