<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { store } from '../store'

const props = defineProps<{ outputId: string }>()
const canvas = ref<HTMLCanvasElement | null>(null)

const data = computed(() => store.preview[props.outputId])

function draw() {
  const c = canvas.value
  if (!c) return
  const ctx = c.getContext('2d')
  if (!ctx) return
  const w = c.width, h = c.height
  ctx.fillStyle = '#000'
  ctx.fillRect(0, 0, w, h)
  const d = data.value
  if (!d) return
  if (d.kind === 'analog') {
    const ch: number[] = d.channels
    const rgb = ch.length >= 3 ? [ch[0], ch[1], ch[2]] : [ch[0] ?? 0, ch[0] ?? 0, ch[0] ?? 0]
    ctx.fillStyle = `rgb(${rgb[0] | 0},${rgb[1] | 0},${rgb[2] | 0})`
    ctx.fillRect(0, 0, w, h)
    return
  }
  const px: number[][] = d.pixels
  if (!px.length) return
  const n = px.length
  const cw = w / n
  px.forEach((p, i) => {
    ctx.fillStyle = `rgb(${p[0] | 0},${p[1] | 0},${p[2] | 0})`
    ctx.fillRect(i * cw, 0, Math.ceil(cw), h)
  })
  const segs: number[][] = d.segments || []
  ctx.fillStyle = 'rgba(255,255,255,0.85)'
  for (const [a, b] of segs) {
    const x0 = (a / n) * w, x1 = (b / n) * w
    ctx.fillRect(x0, 0, 1, h)
    ctx.fillRect(x1 - 1, 0, 1, h)
  }
}

watch(() => store.preview, draw, { deep: true })
onMounted(() => { draw(); setInterval(draw, 250) })
</script>

<template>
  <canvas ref="canvas" width="600" height="48" class="preview" />
</template>

<style scoped>
.preview { width: 100%; height: 48px; border-radius: 8px; display: block; }
</style>
