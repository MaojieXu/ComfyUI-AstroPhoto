<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import InlineFeedback from '@/shared/components/InlineFeedback.vue'
import { Button } from '@/shared/ui'
import type { QueryState } from '../composables/useRuntimeStatus'
import type { ReadState } from '../composables/useRuntimeSync'
import type { Receipt } from '../composables/useDraftGuard'
import { draftFeedback, readFeedback, runtimeFeedback, type DraftIssue, type Feedback } from '../feedback'

const props = defineProps<{
  runtime: QueryState
  area?: 'storage' | 'mcp'
  offline?: boolean
  capability?: string
  query?: ReadState<unknown>
  filtered?: boolean
  draft?: { receipt: Receipt<unknown>; issue?: DraftIssue; matches?: boolean }
  actions?: Partial<Record<NonNullable<Feedback['action']>, () => void>>
  busy?: boolean
}>()
const { t } = useI18n()

const feedback = computed(() => {
  const { draft, query } = props
  const runtime = runtimeFeedback(props.runtime, props.area ?? 'storage', props.capability, props.offline)
  if (draft?.issue === 'differentLibrary') return draftFeedback(draft.receipt, draft.issue)
  if (runtime) return runtime
  const editing = draft && draftFeedback(draft.receipt, draft.issue, draft.matches)
  return editing ?? (query && readFeedback(query, props.filtered))
})

const action = computed(() => feedback.value?.action && props.actions?.[feedback.value.action])
</script>

<template>
  <InlineFeedback
    v-if="feedback"
    :message="t(feedback.message)"
    :severity="feedback.severity"
    :reference="feedback.requestId && t('requestReference', { id: feedback.requestId })"
  >
    <Button
      v-if="feedback.action && action"
      type="button"
      variant="secondary"
      size="md"
      :disabled="busy || runtime.phase === 'loading' || query?.phase === 'loading'"
      @click="action()"
    >
      {{ t(feedback.action) }}
    </Button>
  </InlineFeedback>
</template>
