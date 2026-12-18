<script setup lang="ts">
import { computed, onUnmounted, ref, shallowRef, watch } from 'vue'
import { isRecord } from '@/api/errors'
import { useDraftGuard } from '@/runtime/composables/useDraftGuard'
import type { useRuntimeStatus } from '@/runtime/composables/useRuntimeStatus'
import type { useRuntimeSync } from '@/runtime/composables/useRuntimeSync'

const { owner, sync } = defineProps<{
  owner: ReturnType<typeof useRuntimeStatus>
  sync: ReturnType<typeof useRuntimeSync>
}>()

function parse(data: unknown) {
  if (!isRecord(data) || typeof data.value !== 'string' || typeof data.row_version !== 'number'
    || !Number.isSafeInteger(data.row_version) || data.row_version < 1) throw new TypeError('Invalid probe record')
  return { value: data.value, version: data.row_version }
}

const record = sync.observe('equipment', (target, signal) =>
  owner.client.json('/test/probe', { target, signal, cache: 'no-store', parse }))
record.setVisible(true)
onUnmounted(record.dispose)

const current = computed(() => record.state.value.phase === 'ready' ? record.state.value.data : undefined)
const revision = computed(() => current.value
  ? { id: 1, version: current.value.version, target: owner.storageTarget() }
  : undefined)
const draft = ref('')
const guard = shallowRef<ReturnType<typeof useDraftGuard<string>>>()

const draftLibrary = ref('')
const isolated = computed(() => !!guard.value && revision.value?.target.instanceId !== draftLibrary.value)
const decision = ref('')
let answer: ((value: boolean) => void) | undefined
let generation = 0
watch([revision, draft, guard], () => { generation++ }, { flush: 'sync' })

async function ask() {
  decision.value = 'waiting'
  const before = generation
  const confirmed = await new Promise<boolean>(resolve => { answer = resolve })
  const allowed = confirmed && before === generation && !!revision.value && guard.value?.receipt.value.kind !== 'pending'
  answer = undefined
  decision.value = allowed ? 'accepted' : 'expired'
}

onUnmounted(() => answer?.(false))

function edit() {
  if (!revision.value || !current.value) return
  guard.value = useDraftGuard<string>(revision.value, () => revision.value)
  draftLibrary.value = revision.value.target.instanceId
  draft.value = current.value.value
}

async function save() {
  await guard.value?.submit(draft.value, ({ target, version }, value) =>
    owner.client.json('/test/probe', {
      method: 'PATCH', target, body: { value, expected_version: version }, parse,
    }))
}
</script>

<template>
  <div class="ap-panel">
    <h3>Probe</h3>
    <output data-testid="probe-record">{{ current ? current.value + ' / ' + current.version : record.state.value.phase }}</output>
    <button type="button" :disabled="!current || guard?.receipt.value.kind === 'pending'" @click="edit">Edit latest</button>
    <output data-testid="probe-library">{{ revision?.target.instanceId }}</output>
    <output data-testid="probe-offline">{{ sync.offline.value }}</output>
    <output v-if="isolated">Draft isolated</output>
    <form v-if="guard && !isolated" @submit.prevent="save">
      <input v-model="draft" aria-label="Probe value" required maxlength="80" />
      <button :disabled="!current || guard.receipt.value.kind !== 'idle'">Save probe</button>
      <button type="button" @click="guard.resume()">Resume draft</button>
      <button type="button" :disabled="decision === 'waiting'" @click="ask">Ask to leave</button>
      <button v-if="decision === 'waiting'" type="button" @click="answer?.(true)">Confirm leave</button>
      <output data-testid="probe-decision">{{ decision }}</output>
      <output data-testid="probe-receipt">{{ guard.receipt.value.kind }}</output>
    </form>
  </div>
</template>
