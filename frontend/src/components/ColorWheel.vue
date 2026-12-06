<script setup lang="ts">
import { onMounted, ref } from 'vue'

const props = defineProps<{ modelValue: number[] }>()
const emit = defineEmits<{ (e: 'update:modelValue', v: number[]): void }>()
const canvas = ref<HTMLCanvasElement | null>(null)

function draw() {
  const c = canvas.value
  if (!c) return
  const ctx = c.getContext('2d')
  if (!ctx) return
  const size = c.width
  const r = size / 2
  ctx.clearRect(0, 0, size, size)
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      const dx = x - r, dy = y - r
      const d = Math.sqrt(dx * dx + dy * dy) / r
      if (d > 1) continue
      let h = (Math.atan2(dy, dx) * 180) / Math.PI
      if (h < 0) h += 360
      ctx.fillStyle = `hsl(${h}, ${d * 100}%, 50%)`
      ctx.fillRect(x, y, 1, 1)
    }
  }
  const [cr, cg, cb] = props.modelValue
  const max = Math.max(cr, cg, cb, 1)
  const h0 = rgbToHue(cr, cg, cb)
  const s0 = max === Math.min(cr, cg, cb) ? 0 : (max - Math.min(cr, cg, cb)) / max
  const rad = (h0 * Math.PI) / 180
  const rr = s0 * r
  ctx.strokeStyle = '#fff'
  ctx.beginPath()
  ctx.arc(r + Math.cos(rad) * rr, r + Math.sin(rad) * rr, 5, 0, Math.PI * 2)
  ctx.stroke()
}

function rgbToHue(r: number, g: number, b: number): number {
  const max = Math.max(r, g, b), min = Math.min(r, g, b)
  if (max === min) return 0
  const d = max - min
  let h = 0
  if (max === r) h = ((g - b) / d) % 6
  else if (max === g) h = (b - r) / d + 2
  else h = (r - g) / d + 4
  h *= 60
  return h < 0 ? h + 360 : h
}

function hsvToRgb(h: number, s: number, v: number): number[] {
  const c = v * s
  const x = c * (1 - Math.abs(((h / 60) % 2) - 1))
  const m = v - c
  let r = 0, g = 0, b = 0
  if (h < 60) [r, g, b] = [c, x, 0]
  else if (h < 120) [r, g, b] = [x, c, 0]
  else if (h < 180) [r, g, b] = [0, c, x]
  else if (h < 240) [r, g, b] = [0, x, c]
  else if (h < 300) [r, g, b] = [x, 0, c]
  else [r, g, b] = [c, 0, x]
  return [Math.round((r + m) * 255), Math.round((g + m) * 255), Math.round((b + m) * 255)]
}

function onPick(ev: MouseEvent) {
  const c = canvas.value
  if (!c) return
  const rect = c.getBoundingClientRect()
  const x = ev.clientX - rect.left, y = ev.clientY - rect.top
  const r = rect.width / 2
  const dx = x - r, dy = y - r
  const d = Math.sqrt(dx * dx + dy * dy) / r
  if (d > 1) return
  let h = (Math.atan2(dy, dx) * 180) / Math.PI
  if (h < 0) h += 360
  emit('update:modelValue', hsvToRgb(h, d, 1))
}

onMounted(draw)
</script>

<template>
  <canvas ref="canvas" width="220" height="220" class="wheel" @click="onPick" />
</template>

<style scoped>
.wheel { border-radius: 50%; cursor: crosshair; touch-action: none; }
</style>
