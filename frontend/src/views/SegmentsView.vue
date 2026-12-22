<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { store, setSegments, SegmentState } from '../store'

const s = computed(() => store.s)
const addrOutputs = computed(() => s.value?.outputs.filter((o) => o.kind === 'addressable') ?? [])
const sel = ref('')
watch(addrOutputs, (l) => { if (l.length && !sel.value) sel.value = l[0].id }, { immediate: true })
const output = computed(() => addrOutputs.value.find((o) => o.id === sel.value))
const segs = ref<SegmentState[]>([])
const err = ref('')
// store.s is replaced on every WS broadcast (~4x/s), so `output` is a new
// object reference each time and a plain watch(output) would re-run and
// wipe unsaved local edits (the "+ Add segment" row blinked away). Only
// reload when the selected output or its server-side segments actually change.
const loadedKey = ref('')
watch(output, (o) => {
  const key = o ? `${o.id}|${JSON.stringify(o.segments)}` : ''
  if (key === loadedKey.value) return
  loadedKey.value = key
  segs.value = o ? o.segments.map((seg) => ({ ...seg, colors: seg.colors.map((c) => [...c]) })) : []
}, { immediate: true })

function addSeg() {
  if (!output.value) return
  const n = output.value.length
  // segment ids are 1-based for humans (first segment id = 1)
  const id = segs.value.reduce((m, x) => Math.max(m, x.id), 0) + 1
  const base = { id, name: `Seg ${id}`, on: true, brightness: 100, colors: [[255, 255, 255], [0, 0, 0], [0, 0, 0]], effect: 'solid', speed: 128, intensity: 128, palette: null, reverse: false, group: 1, spacing: 0 }
  const maxStop = segs.value.reduce((m, x) => Math.max(m, x.stop), 0)
  if (maxStop < n) {
    segs.value.push({ ...base, start: maxStop, stop: n })
  } else {
    // no room at the end: split the last segment in half
    const last = segs.value[segs.value.length - 1]
    const mid = Math.floor((last.start + last.stop) / 2)
    if (mid <= last.start) return // too small to split
    segs.value.push({ ...base, start: mid, stop: last.stop })
    last.stop = mid
  }
}
async function save() {
  if (!output.value) return
  err.value = ''
  try { await setSegments(output.value.id, segs.value) } catch (e: any) { err.value = e.message }
}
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
        <span v-if="err" style="color: var(--danger)">{{ err }}</span>
      </div>
    </div>
    <div class="panel" v-if="output">
      <h2>Segments of {{ output.name }}</h2>
      <p class="muted">LEDs are numbered from 1 ({{ output.length }} LEDs → 1..{{ output.length }}). Segment range is inclusive: e.g. 1–5 and 6–10.</p>
      <table v-if="segs.length">
        <tr><th>id</th><th>name</th><th>start</th><th>stop</th><th>on</th><th>bri %</th><th>effect</th><th>rev</th><th></th></tr>
        <tr v-for="seg in segs" :key="seg.id">
          <td>{{ seg.id }}</td>
          <td><input type="text" v-model="seg.name" /></td>
          <td><input type="number" :value="seg.start + 1" min="1" :max="output.length" style="width:80px"
                     @input="seg.start = Math.max(0, +($event.target as HTMLInputElement).value - 1)" /></td>
          <td><input type="number" :value="seg.stop" min="1" :max="output.length" style="width:80px"
                     @input="seg.stop = +($event.target as HTMLInputElement).value" /></td>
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
