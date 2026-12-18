<script setup lang="ts">
import { computed, ref, toRef } from 'vue'
import { useI18n } from 'vue-i18n'
import type { ApiClient } from '@/api/client'
import { Button } from '@/shared/ui'
import { useTasks } from './composables/useTasks'

const props = defineProps<{ client: ApiClient; enabled: boolean }>()
const { t } = useI18n()
const open = ref(false)
const { jobs, status, active, refresh } = useTasks(props.client, toRef(props, 'enabled'))
const summary = computed(() => {
  if (!props.enabled) return t('disabledCapability')
  if (status.value === 'loading') return t('loading')
  if (status.value === 'failed') return t('taskFailure')
  if (!jobs.value.length) return t('noTasks')
  if (active.value) return t('activeJobs', { count: active.value })
  const attention = jobs.value.filter(job => ['failed', 'partial', 'paused', 'blocked'].includes(job.state)).length
  return attention ? t('attention', { count: attention }) : t('history', { count: jobs.value.length })
})
function toggle() {
  open.value = !open.value
  if (open.value) void refresh()
}
</script>

<template>
  <footer>
    <button class="toggle" :disabled="!enabled" :aria-expanded="open" aria-controls="ap-operations" @click="toggle">
      <i :class="open ? 'icon-[lucide--chevron-down]' : 'icon-[lucide--chevron-right]'" aria-hidden="true" />
      {{ t('tasks') }}
      <span role="status">{{ summary }}</span>
    </button>
    <div v-if="open && enabled" id="ap-operations">
      <Button v-if="status === 'failed'" variant="secondary" size="md" @click="refresh">{{ t('retry') }}</Button>
      <template v-else>
        <div v-for="job in jobs" :key="job.id" class="job">
          <div class="ap-line">
            <span>{{ t('importJob') }} · {{ job.id.slice(0, 8) }}</span>
            <span>{{ t(job.state) }}<template v-if="job.state === 'blocked'"> · {{ t(job.phase) }}</template></span>
          </div>
          <progress v-if="job.progress" :aria-label="t('importJob')" :value="job.progress.processed" :max="job.progress.total" />
        </div>
        <small v-if="!jobs.length">{{ t('taskScope') }}</small>
      </template>
    </div>
  </footer>
</template>

<style scoped>
footer { flex: none; border-top: 1px solid var(--border); }
.toggle {
  display: flex;
  width: 100%;
  padding: 0.5rem 1rem;
  min-height: 2.5rem;
  align-items: center;
  gap: 0.5rem;
  color: inherit;
  background: transparent;
  border: none;
  cursor: pointer;
}
.toggle:hover { background: var(--accent); }
.toggle span { margin-inline-start: auto; color: var(--muted-foreground); }
#ap-operations { max-height: 28cqh; overflow: auto; padding: 0 1rem 0.75rem; }
.job { margin-top: 0.5rem; }
progress { width: 100%; height: 0.375rem; }
</style>
