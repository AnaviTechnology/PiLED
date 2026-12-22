<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { store, setSegments, SegmentState } from '../store'

const s = computed(() => store.s)
const addrOutputs = computed(() => s.value?.outputs.filter((o) => o.kind === 'addressable') ?? [])
const sel = ref('')
watch(addrOutputs, (l) => { if (l.length && !sel.value) sel.value = l[0].id }, { immediate: true })
const output = computed(() => addrOutputs.value.find((o) => o.id === sel.value))
const segs = ref<SegmentState[]>([])
watch(output, (o) => {
  segs.value = o ? o.segments.map((seg) => ({ ...seg, colors: seg.colors.map((c) => [...c]) })) : []
}, { immediate: true })

function addSeg() {
  if (!output.value) return
  const n = output.value.length
  const last = segs.value[segs.value.length - 1]
  const start = last ? last.stop : 0
  segs.value.push({ id: Date.now() % 100000, name: `Seg ${segs.value.length}`, start, stop: n, on: true, brightness: 100, colors: [[255, 255, 255], [0, 0, 0], [0, 0, 0]], effect: 'solid', speed: 128, intensity: 128, palette: null, reverse: false, group: 1, spacing: 0 })
}
async function save() { if (output.value) await setSegments(output.value.id, segs.value) }
async function remove(id: number) {
  if (!output.value) return
  segs.value = segs.value.filter((x) => x.id !== id)
  await save()
}
</script>

<template>
  <div v-if="s">
    <div class="panel" v-if="addrOutputs.length">
      <div class="row">
        <label>Output</label>
        <select v-model="sel" style="width:240px">
          <option v-for="o in addrOutputs" :key="o.id" :value="o.id">{{ o.name }} ({{ o.length }} LEDs)</option>
        </select>
        <button class="btn" @click="addSeg">+ Add segment</button>
        <button class="btn primary" @click="save">Save</button>
      </div>
    </div>
    <div class="panel" v-if="output">
      <h2>Segments of {{ output.name }}</h2>
      <table v-if="segs.length">
        <tr><th>id</th><th>name</th><th>start</th><th>stop</th><th>on</th><th>bri %</th><th>effect</th><th>rev</th><th></th></tr>
        <tr v-for="seg in segs" :key="seg.id">
          <td>{{ seg.id }}</td>
          <td><input type="text" v-model="seg.name" /></td>
          <td><input type="number" v-model.number="seg.start" min="0" :max="output.length" style="width:80px" /></td>
          <td><input type="number" v-model.number="seg.stop" min="1" :max="output.length" style="width:80px" /></td>
          <td><input type="checkbox" v-model="seg.on" /></td>
          <td><input type="range" min="0" max="100" v-model.number="seg.brightness" style="width:90px" /> {{ seg.brightness }}%</td>
          <td>
            <select v-model="seg.effect" style="width:140px">
              <option v-for="e in store.effects" :key="e.id" :value="e.id">{{ e.name }}</option>
            </select>
          </td>
          <td><input type="checkbox" v-model="seg.reverse" /></td>
          <td><button class="btn danger" @click="remove(seg.id)">✕</button></td>
        </tr>
      </table>
      <div class="muted" v-else>No segments — the whole output acts as one implicit segment.</div>
    </div>
    <div class="panel" v-else>
      <h2>Segments</h2>
      <p class="muted">No addressable outputs configured. Add one in Settings. Analog outputs are controlled as single logical outputs.</p>
    </div>
  </div>
</template>
