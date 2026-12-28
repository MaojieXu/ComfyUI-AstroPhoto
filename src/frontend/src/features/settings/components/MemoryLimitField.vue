<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import FormItem from '@/shared/components/FormItem.vue'
import { Input } from '@/shared/ui'

defineProps<{ preferenceKey: 'memory_limit_bytes' | 'minimum_system_free_bytes'; disabled: boolean }>()
const limitBytes = defineModel<number>({ required: true })
const { t } = useI18n()
const GIBIBYTE_BYTES = 2 ** 30
</script>

<template>
  <FormItem :id="'resource-' + preferenceKey" v-slot="{ control: memoryControl }" :label="t('resources_' + preferenceKey)" :tooltip="t('resourcesHelp_' + preferenceKey)">
    <div class="memory-limit">
      <Input v-bind="memoryControl" type="number" :disabled required :min="preferenceKey === 'minimum_system_free_bytes' ? 0 : 1 / GIBIBYTE_BYTES"
        :max="Number.MAX_SAFE_INTEGER / GIBIBYTE_BYTES" step="any" :model-value="String(limitBytes / GIBIBYTE_BYTES)"
        @update:model-value="limitBytes = Math.round(Number($event) * GIBIBYTE_BYTES)" />
      <span>GiB</span>
    </div>
  </FormItem>
</template>

<style scoped>
.memory-limit { position: relative; min-width: 0; }
.memory-limit :deep(input) { padding-right: 3rem; }
span { position: absolute; inset-inline-end: .75rem; top: 50%; transform: translateY(-50%); color: var(--muted-foreground); pointer-events: none; }
</style>
