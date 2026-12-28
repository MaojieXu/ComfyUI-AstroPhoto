<script setup lang="ts">
import InlineFeedback from '@/shared/components/InlineFeedback.vue'
import { computed, onMounted, onScopeDispose, ref, useTemplateRef, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { Button, SearchInput } from '@/shared/ui'
import RequestReference from '@/runtime/components/RequestReference.vue'
import { ApiError } from '@/api/errors'
import { equipmentService } from '../services/equipmentService'
import type { DeviceKind } from '../model/equipmentFields'
import type { Device, Owner, StorageTarget, Sync } from '../model/types'

const props = defineProps<{ owner: Owner; sync: Sync; visible: boolean; target: StorageTarget; kind: DeviceKind; selected: Device[] }>()
const emit = defineEmits<{ select: [device: Device]; create: []; close: [] }>()
const { t } = useI18n()
const search = useTemplateRef('search')
const add = useTemplateRef<InstanceType<typeof Button>>('add')
const text = ref('')
const query = ref('')
let after: string | undefined
const observer = props.sync.observe('equipment', async (target, signal) => {
  const cursor = after
  after = undefined
  const service = equipmentService(props.owner.client, target)
  const params = { type: props.kind, status: 'active' as const, q: query.value }
  try {
    const page = await service.list({ ...params, after: cursor }, signal)
    return { page, append: !!cursor }
  } catch (error) {
    if (cursor && error instanceof ApiError && error.fields?.after === 'invalid_cursor')
      return { page: await service.list(params, signal), append: false }
    throw error
  }
}, { capability: 'equipment', instanceId: props.target.instanceId })
const rows = ref<Device[]>([])
const cursor = ref<string | null>(null)
const pending = computed(() => observer.state.value.phase === 'loading')
const failure = computed(() => observer.state.value.phase === 'failed' ? observer.state.value.error : undefined)
watch(observer.state, state => {
  if (state.phase !== 'ready') return
  const { page, append } = state.data
  const unique = new Map((append ? rows.value : []).map(device => [device.id, device]))
  for (const item of page.items)
    if (item.status === 'active' && item.equipment_type === props.kind) unique.set(item.id, item)
  rows.value = [...unique.values()]
  cursor.value = page.next_cursor
})
watch(query, () => {
  after = undefined
  rows.value = []
  cursor.value = null
  observer.setVisible(false)
  observer.setVisible(props.visible)
})
watch(() => props.visible, visible => {
  after = undefined
  observer.setVisible(visible, true)
}, { immediate: true })
function load() {
  if (pending.value) return
  after = failure.value ? undefined : cursor.value ?? undefined
  observer.refresh()
}
onScopeDispose(observer.dispose)
onMounted(() => search.value?.focus())
defineExpose({ focus: () => add.value?.$el.focus({ preventScroll: true }) })
</script>

<template>
  <div class="picker" @keydown.esc.stop.prevent="emit('close')">
    <SearchInput ref="search" v-model="text" size="md" :placeholder="t('deviceSearch')" :accessible-label="t('deviceSearch')"
      :clear-label="t('clear')" @search="query = $event.trim()" />
    <div class="options">
      <Button v-for="equipment in rows" :key="equipment.id" type="button" variant="muted-textonly" class="candidate"
        :disabled="pending || !!failure || selected.some(member => member.id === equipment.id)" @click="emit('select', equipment)">
        <span>{{ equipment.name }} <small>{{ equipment.product_name }}</small></span>
      </Button>
      <InlineFeedback v-if="failure" severity="error" :message="t('failedList')"><RequestReference :error="failure" /></InlineFeedback>
      <span v-else-if="pending" role="status">{{ t('loading') }}</span>
      <span v-else-if="!rows.length" role="status">{{ t('noResults') }}</span>
      <Button v-if="failure || cursor" type="button" size="sm" variant="secondary" :disabled="pending"
        @click="load()">{{ t(failure ? 'retry' : 'loadMore') }}</Button>
    </div>
    <Button ref="add" type="button" size="md" variant="secondary" icon="icon-[lucide--plus]" @click="emit('create')">
      {{ t('addKind', { kind: t(kind) }) }}
    </Button>
  </div>
</template>

<style scoped>
.picker { display: grid; gap: .5rem; margin-block: .5rem; }
.options { max-height: 12rem; overflow-y: auto; }
.options .candidate { width: 100%; height: auto; justify-content: start; white-space: normal; overflow-wrap: anywhere; text-align: start; }
small { display: block; color: var(--muted-foreground); }
</style>
