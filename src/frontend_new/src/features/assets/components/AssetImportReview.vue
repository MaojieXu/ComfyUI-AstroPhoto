<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { Button } from '@/shared/ui'
import type { AssetImportFlow } from '../composables/useAssetImport'
import type { PlanItem } from '@/api/media/mediaTypes'

const props = defineProps<{ flow: AssetImportFlow; combining: boolean; checking: boolean; reason: (code: string) => string }>()
const flow = computed(() => props.flow)
const { t } = useI18n({ useScope: 'global' })
const { t: label } = useI18n({ useScope: 'parent' })

function itemMessage(item: PlanItem) {
  return [...item.blockers, ...item.warnings].map(props.reason).join(', ')
}
</script>

<template>
  <label v-if="!combining" class="check-row">
    <input v-model="flow.keepDuplicates" :disabled="flow.busy || checking" type="checkbox">
    {{ t('keepDuplicates') }}
  </label>
  <ol class="asset-import-items">
    <li v-for="(item, index) in flow.activeItems" :key="item.source_index">
      <div class="item-main">
        <strong>{{ index + 1 }}. {{ item.name }}</strong>
        <span>{{ item.asset_name }} · {{ label(item.action) }}</span>
        <span v-if="item.stored_filename">{{ item.stored_filename }}</span>
        <span v-if="itemMessage(item)" :class="item.blockers.length ? 'error' : 'hint'">{{ itemMessage(item) }}</span>
      </div>
      <div class="item-actions">
        <template v-if="flow.mediaType === 'sequence'">
          <Button type="button" size="icon" variant="muted-textonly" :disabled="index === 0 || !flow.canReview"
            :aria-label="t('moveUp', { name: item.name })" @click="flow.moveItem(item.source_index, -1)">↑</Button>
          <Button type="button" size="icon" variant="muted-textonly" :disabled="index === flow.activeItems.length - 1 || !flow.canReview"
            :aria-label="t('moveDown', { name: item.name })" @click="flow.moveItem(item.source_index, 1)">↓</Button>
        </template>
        <Button type="button" size="sm" variant="muted-textonly" :disabled="!flow.canReview || flow.activeItems.length === 1"
          @click="flow.removeItem(item.source_index)">{{ t('removeFromPlan') }}</Button>
      </div>
    </li>
  </ol>
</template>

<style scoped>
.check-row { display: flex !important; align-items: center; gap: 0.375rem; }
.asset-import-items { display: grid; gap: 0.5rem; padding: 0; list-style: none; margin: 0; }
.asset-import-items li { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 0.5rem; padding-block: 0.5rem; border-bottom: 1px solid var(--border); }
.item-main { display: grid; min-width: 0; flex: 1 1 10rem; }
.item-main span, .hint { color: var(--muted-foreground); font-size: var(--text-xs, 0.75rem); }
.item-actions { display: flex; align-items: center; gap: 0.125rem; }
.error, .item-main .error { color: var(--destructive); }
</style>
