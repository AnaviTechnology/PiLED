<script setup lang="ts">
import { computed, ref } from 'vue'
import { store, setState } from '../store'

const q = ref('')
const effects = computed(() => {
  const list = store.effects
  if (!q.value) return list
  const needle = q.value.toLowerCase()
  return list.filter((e: any) => e.id.includes(needle) || e.name.toLowerCase().includes(needle))
})
const s = computed(() => store.s)
</script>

<template>
  <div v-if="s">
    <div class="panel">
      <div class="row">
        <input type="text" v-model="q" placeholder="Search effects…" style="max-width:280px" />
        <label>Speed {{ s.speed }}</label>
        <input type="range" min="0" max="255" :value="s.speed" style="width:160px" @input="setState({ speed: +($event.target as HTMLInputElement).value })" />
        <label>Intensity {{ s.intensity }}</label>
        <input type="range" min="0" max="255" :value="s.intensity" style="width:160px" @input="setState({ intensity: +($event.target as HTMLInputElement).value })" />
        <label>Palette</label>
        <select :value="s.palette ?? ''" @change="setState({ palette: ($event.target as HTMLSelectElement).value || null })" style="width:160px">
          <option value="">none</option>
          <option v-for="p in store.palettes" :key="p.id" :value="p.id">{{ p.name }}</option>
        </select>
      </div>
    </div>
    <div class="panel">
      <h2>Effects ({{ effects.length }})</h2>
      <div class="effect-item" v-for="e in effects" :key="e.id" :class="{ active: s.effect === e.id }" @click="setState({ effect: e.id })">
        <b>{{ e.name }}</b>
        <span class="badge sim" v-if="e.analog" style="margin-left:6px">analog</span>
        <span class="badge sim" v-if="e.supports_palette" style="margin-left:6px">palette</span>
        <div class="desc">{{ e.description }}</div>
      </div>
    </div>
  </div>
</template>
