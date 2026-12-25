<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { store, createOutput, deleteOutput, setPowerSettings, refresh } from '../store'
import { get, post, put } from '../api/client'

const s = computed(() => store.s)
const info = ref<any>(null)

const protocols = ['WS2812B', 'WS2811', 'WS2813', 'SK6812_RGB', 'SK6812_RGBW', 'APA102', 'SK9822', 'WS2801']
const drivers = [
  { value: 'auto', label: 'auto (recommended)' },
  { value: 'neopixel', label: 'Adafruit NeoPixel/Blinka' },
]

// --- single-strip form ---
const strip = ref({
  name: 'LED strip',
  type: 'neopixel' as 'neopixel' | 'analog',
  protocol: 'WS2812B',
  driver: 'auto',
  ledCount: 0, // default from the backend
  dataGpio: 18,
  analogChannels: 3 as 1 | 3,
  gpios: [] as number[], // analog: 1 = [w], 3 = [R, G, B]; defaults from the backend
})
const formErr = ref('')

// keep showing what is configured, not the defaults
function showStrip(o: any) {
  if (!o) return
  const a = o.config[o.kind]
  Object.assign(strip.value, { name: o.name, ledCount: a.led_count })
  if (o.kind === 'addressable') {
    Object.assign(strip.value, { type: 'neopixel', protocol: a.protocol, driver: a.driver, dataGpio: a.data_gpio })
  } else {
    strip.value.type = 'analog'
    strip.value.analogChannels = a.channels.length === 1 ? 1 : 3
    a.channels.forEach((c: any, i: number) => { strip.value.gpios[i] = c.gpio })
  }
}

async function addStrip() {
  formErr.value = ''
  try {
    if (s.value && s.value.outputs.length) {
      if (!confirm('Replace the currently configured strip?')) return
      for (const o of s.value.outputs) await deleteOutput(o.id)
    }
    const cfg: any = { id: 'strip', name: strip.value.name || 'LED strip' }
    if (strip.value.type === 'neopixel') {
      cfg.kind = 'addressable'
      cfg.addressable = {
        protocol: strip.value.protocol,
        driver: strip.value.driver,
        led_count: strip.value.ledCount,
        data_gpio: strip.value.dataGpio,
        rgbw: strip.value.protocol === 'SK6812_RGBW',
        color_order: 'GRB',
        voltage: 5, // NeoPixel strips are always 5V — not software-controllable
      }
    } else {
      cfg.kind = 'analog'
      const n = strip.value.analogChannels
      const gpios = strip.value.gpios.slice(0, n)
      cfg.analog = {
        channel_type: n === 1 ? 'single' : 'rgb',
        voltage: 12, // informational only (watts estimate); set via API for 24V installs
        channel_order: 'RGB',
        channels: gpios.map((gpio) => ({ gpio })),
        led_count: strip.value.ledCount,
      }
    }
    await createOutput(cfg)
  } catch (e: any) {
    formErr.value = e.message
  }
}

async function removeStrip(o: any) {
  if (!confirm(`Remove strip '${o.name}'?`)) return
  await deleteOutput(o.id)
}

// initial shape only; real values (incl. max PSU default) come from the
// backend via GET /api/power in onMounted, so the default lives in one place
const powerForm = ref<any>({ limiter_enabled: true })

async function savePower() {
  await setPowerSettings(powerForm.value)
  await refresh()
}

// WLED API used by Home Assistant (AI-generated)
const wledForm = ref({ enabled: true, allowed: '' })
const wledMsg = ref('')

function showWled(w: any) {
  wledForm.value = { enabled: w.enabled, allowed: w.allowed_ips.join(', ') }
}

async function saveWled() {
  wledMsg.value = ''
  try {
    const allowed_ips = wledForm.value.allowed.split(',').map((a) => a.trim()).filter(Boolean)
    showWled(await put('/api/wled/settings', { enabled: wledForm.value.enabled, allowed_ips }))
    wledMsg.value = 'Saved'
  } catch (e: any) {
    wledMsg.value = e.message
  }
}

async function downloadBackup() {
  const data = await get('/api/backup')
  const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' })
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob)
  a.download = 'piled-backup.json'
  a.click()
}

async function restoreBackup(ev: Event) {
  const f = (ev.target as HTMLInputElement).files?.[0]
  if (!f) return
  await post('/api/backup/restore', JSON.parse(await f.text()))
  await refresh()
}

onMounted(async () => {
  info.value = await get('/api/info').catch(() => null)
  const p = await get('/api/power').catch(() => null)
  if (p) powerForm.value = p.settings
  const w = await get('/api/wled/settings').catch(() => null)
  if (w) showWled(w)
  const hw = await get('/api/hardware/pwm').catch(() => null)
  if (hw) {
    strip.value.gpios = [...hw.default_gpios]
    strip.value.ledCount = hw.default_led_count
  }
  await refresh()
  showStrip(s.value?.outputs[0])
})

function stripSummary(o: any): string {
  if (o.kind === 'addressable') {
    const a = o.config.addressable
    return `${a.protocol} · ${o.length} LEDs · data GPIO${a.data_gpio}${a.rgbw ? ' · RGBW' : ''}`
  }
  const a = o.config.analog
  const gpios = a.channels.map((c: any) => 'GPIO' + c.gpio).join(', ')
  return `${a.channel_type.toUpperCase()} · ${a.led_count} LEDs · ${gpios}`
}
</script>

<template>
  <div v-if="s">
    <div class="panel">
      <h2>LED strip</h2>
      <p class="muted">One strip per PiLED instance. Re-configuring replaces the current strip.</p>

      <table v-if="s.outputs.length">
        <tr><th>name</th><th>type</th><th>configuration</th><th>driver</th><th></th></tr>
        <tr v-for="o in s.outputs" :key="o.id">
          <td>{{ o.name }}</td>
          <td>{{ o.kind === 'addressable' ? 'NeoPixel' : 'Analog PWM' }}</td>
          <td>{{ stripSummary(o) }}</td>
          <td>
            <span class="badge ok" v-if="o.driver.hardware">{{ o.driver.protocol === 'sw PWM' ? 'sw PWM' : 'hw' }}</span>
            <span class="badge sim" v-else>simulated</span>
            <div class="muted" style="font-size:11px">{{ o.driver.detail }}</div>
          </td>
          <td><button class="btn danger" @click="removeStrip(o)">Remove</button></td>
        </tr>
      </table>

      <h2 style="margin-top:16px">{{ s.outputs.length ? 'Re-configure strip' : 'Configure strip' }}</h2>
      <div class="col" style="max-width: 460px">
        <div class="row">
          <label style="margin:0"><input type="radio" value="neopixel" v-model="strip.type" /> NeoPixel (addressable)</label>
          <label style="margin:0"><input type="radio" value="analog" v-model="strip.type" /> Analog (non-addressable, PWM)</label>
        </div>
        <div><label>strip name</label><input type="text" v-model="strip.name" style="width: 220px" /></div>

        <template v-if="strip.type === 'neopixel'">
          <div class="row">
            <div><label>protocol</label>
              <select v-model="strip.protocol" style="width: 150px">
                <option v-for="p in protocols" :key="p" :value="p">{{ p }}</option>
              </select>
            </div>
            <div><label>LED count</label><input type="number" v-model.number="strip.ledCount" min="1" style="width: 90px" /></div>
            <div><label>data GPIO</label><input type="number" v-model.number="strip.dataGpio" min="0" max="27" style="width: 80px" /></div>
            <div><label>driver</label>
              <select v-model="strip.driver" style="width: 210px">
                <option v-for="d in drivers" :key="d.value" :value="d.value">{{ d.label }}</option>
              </select>
            </div>
          </div>
          <p class="muted">WS2812B/WS2813/SK6812 via Adafruit Blinka neopixel on GPIO 10/12/13/18/19/21 (PIO on Pi 5, PWM/DMA on Pi &lt;= 4). APA102/SK9822 use SPI0. ANAVI Miracle uHAT: GPIO18.</p>
        </template>

        <template v-else>
          <div class="row">
            <label style="margin:0"><input type="radio" :value="1" v-model.number="strip.analogChannels" /> 1 channel (single colour)</label>
            <label style="margin:0"><input type="radio" :value="3" v-model.number="strip.analogChannels" /> 3 channels (RGB)</label>
          </div>
          <div class="row">
            <div v-for="i in strip.analogChannels" :key="i">
              <label>{{ strip.analogChannels === 1 ? 'GPIO' : ['R GPIO', 'G GPIO', 'B GPIO'][i - 1] }}</label>
              <input type="number" v-model.number="strip.gpios[i - 1]" min="0" max="27" style="width: 80px" />
            </div>
          </div>
          <div><label>LED count</label><input type="number" v-model.number="strip.ledCount" min="1" style="width: 90px" /></div>
          <p class="muted">The LED count is used to estimate the power consumption.</p>
          <p class="muted">12V/24V strips through MOSFETs, driven by software PWM on any GPIO. The defaults match ANAVI Light pHAT: red GPIO9, green GPIO11, blue GPIO10.</p>
        </template>

        <div class="row">
          <button class="btn primary" @click="addStrip">{{ s.outputs.length ? 'Replace strip' : 'Add strip' }}</button>
          <span v-if="formErr" style="color: var(--danger)">{{ formErr }}</span>
        </div>
      </div>
    </div>

    <div class="panel">
      <h2>Power management (automatic brightness limiter)</h2>
      <div class="row" style="align-items:flex-end">
        <div><label><input type="checkbox" v-model="powerForm.limiter_enabled" /> enabled</label></div>
        <div><label>Max PSU current (mA)</label><input type="number" v-model.number="powerForm.max_psu_ma" style="width:120px" /></div>
        <div><label><input type="checkbox" v-model="powerForm.per_output_enabled" /> per-output budgets</label></div>
        <div><label>safety reserve (mA)</label><input type="number" v-model.number="powerForm.safety_reserve_ma" style="width:110px" /></div>
        <button class="btn primary" @click="savePower">Save</button>
      </div>
    </div>

    <div class="panel">
      <h2>Home Assistant (WLED API)</h2>
      <p class="muted">PiLED shows up in Home Assistant as a WLED device. This API needs no login, so anyone allowed here can control the LEDs.</p>
      <div class="row" style="align-items:flex-end">
        <div><label><input type="checkbox" v-model="wledForm.enabled" /> enabled</label></div>
        <div><label>allowed IP addresses (empty = any)</label><input type="text" v-model="wledForm.allowed" style="width:260px" /></div>
        <button class="btn primary" @click="saveWled">Save</button>
        <span class="muted">{{ wledMsg }}</span>
      </div>
    </div>

    <div class="panel">
      <h2>Backup &amp; info</h2>
      <div class="row">
        <button class="btn" @click="downloadBackup">Download backup</button>
        <label class="btn" style="cursor:pointer">Restore…<input type="file" accept="application/json" style="display:none" @change="restoreBackup" /></label>
      </div>
      <div class="muted" style="margin-top:10px" v-if="info">
        PiLED v{{ info.version }} · Python {{ info.python }} · {{ info.machine }} · uptime {{ info.uptime_s }}s ·
        CPU {{ info.cpu_percent }}% · mem {{ info.memory?.percent }}% · {{ info.errors?.length || 0 }} error(s)
      </div>
    </div>
  </div>
</template>
