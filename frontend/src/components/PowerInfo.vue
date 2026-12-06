<script setup lang="ts">
import { computed } from 'vue'
import { store } from '../store'

const power = computed(() => store.s?.power)
</script>

<template>
  <div class="panel" v-if="power">
    <h2>Power</h2>
    <div class="row">
      <span class="badge warn" v-if="power.active">LIMITER ACTIVE −{{ power.reduction_pct }}%</span>
      <span class="badge ok" v-else>within budget</span>
      <span class="muted">{{ power.estimated_ma }} / {{ power.max_ma }} mA</span>
      <span class="muted">{{ power.watts }} W</span>
      <span class="muted">remaining {{ power.remaining_ma }} mA</span>
    </div>
    <table v-if="power.outputs?.length" style="margin-top:10px">
      <tr><th>Output</th><th>Estimated</th><th>Budget</th><th>Limit</th></tr>
      <tr v-for="o in power.outputs" :key="o.id">
        <td>{{ o.name }}</td>
        <td>{{ o.estimated_ma }} mA</td>
        <td>{{ o.budget_ma ?? '—' }}</td>
        <td>{{ Math.round(o.multiplier * 100) }}%</td>
      </tr>
    </table>
  </div>
</template>
