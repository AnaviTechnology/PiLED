<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import ColorWheel from '../components/ColorWheel.vue'
import LivePreview from '../components/LivePreview.vue'
import PowerInfo from '../components/PowerInfo.vue'
import { store, setState } from '../store'

const s = computed(() => store.s)
const color = ref<number[]>([0, 128, 0])
const hex = ref('#008000')
const outId = ref('')

watch(() => s.value?.color, (c) => { if (c) { color.value = [...c]; hex.value = rgbToHex(c) } }, { immediate: true })
watch(() => s.value?.outputs?.length, (n) => { if (n && !outId.value) outId.value = s.value!.outputs[0].id }, { immediate: true })

function rgbToHex(c: number[]): string {
  return '#' + c.slice(0, 3).map((v) => v.toString(16).padStart(2, '0').toUpperCase()).join('')
}
function hexToRgb(h: string): number[] | null {
  const m = h.replace('#', '')
  if (!/^[0-9a-fA-F]{6}$/.test(m)) return null
  return [parseInt(m.slice(0, 2), 16), parseInt(m.slice(2, 4), 16), parseInt(m.slice(4, 6), 16)]
}
function onWheel(c: number[]) { color.value = c; hex.value = rgbToHex(c); setState({ color: c }) }
function onHex() { const c = hexToRgb(hex.value); if (c) { color.value = c; setState({ color: c }) } }
function onRgb(i: number, ev: Event) {
  const v = parseInt((ev.target as HTMLInputElement).value, 10)
  const c = [...color.value]; c[i] = v
  color.value = c; hex.value = rgbToHex(c); setState({ color: c })
}
</script>

<template>
  <div v-if="s">
    <div class="panel">
      <div class="row">
        <button class="power-btn" :class="s.on ? 'on' : 'off'" @click="setState({ on: !s.on })">
          {{ s.on ? 'ON' : 'OFF' }}
        </button>
        <div style="flex:1; min-width:200px">
          <label>Brightness {{ s.brightness }}%</label>
          <input type="range" min="0" max="100" :value="s.brightness" @input="setState({ brightness: +($event.target as HTMLInputElement).value })" />
        </div>
      </div>
    </div>

    <div class="grid2">
      <div class="panel">
        <h2>Colour</h2>
        <div class="row">
          <ColorWheel :model-value="color" @update:model-value="onWheel" />
          <div class="col" style="flex:1; min-width:180px">
            <label>HEX</label>
            <div class="row"><input type="text" v-model="hex" style="width:110px" @change="onHex" />
              <input type="color" :value="hex" @input="hex = ($event.target as HTMLInputElement).value; onHex()" /></div>
            <label>R</label><input type="range" min="0" max="255" :value="color[0]" @input="onRgb(0, $event)" />
            <label>G</label><input type="range" min="0" max="255" :value="color[1]" @input="onRgb(1, $event)" />
            <label>B</label><input type="range" min="0" max="255" :value="color[2]" @input="onRgb(2, $event)" />
            <label v-if="s.outputs.some(o => o.kind === 'addressable' && o.config.addressable?.rgbw)">White {{ s.white }}</label>
            <input v-if="s.outputs.some(o => o.kind === 'addressable' && o.config.addressable?.rgbw)" type="range" min="0" max="255"
                   :value="s.white" @input="setState({ white: +($event.target as HTMLInputElement).value })" />
            <label v-if="s.outputs.some(o => o.kind === 'analog' && o.config.analog?.channel_type === 'cct')">CCT {{ s.kelvin }} K</label>
            <input v-if="s.outputs.some(o => o.kind === 'analog' && o.config.analog?.channel_type === 'cct')" type="range" min="2700" max="6500"
                   :value="s.kelvin" @input="setState({ kelvin: +($event.target as HTMLInputElement).value })" />
          </div>
        </div>
      </div>

      <div class="panel">
        <h2>Live preview</h2>
        <select v-model="outId" style="margin-bottom:8px">
          <option v-for="o in s.outputs" :key="o.id" :value="o.id">{{ o.name }} ({{ o.kind }})</option>
        </select>
        <LivePreview :output-id="outId" />
        <div class="muted" style="margin-top:8px">
          Effect: <b>{{ s.effect }}</b> · speed {{ s.speed }} · intensity {{ s.intensity }}
        </div>
      </div>
    </div>

    <PowerInfo />
  </div>
</template>
