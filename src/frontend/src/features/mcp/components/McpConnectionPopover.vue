<script setup lang="ts">
import { computed, onBeforeUnmount, ref, useTemplateRef, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import type { HostEvents } from '@/host/types'
import { ApiError } from '@/api/errors'
import type { useRuntimeStatus } from '@/runtime/composables/useRuntimeStatus'
import { readFeedback, runtimeFeedback } from '@/runtime/feedback'
import InlineFeedback from '@/shared/components/InlineFeedback.vue'
import { Button, PopoverContent, PopoverRoot, PopoverTrigger, Textarea } from '@/shared/ui'
import { useMcpDetails } from '../composables/useMcpDetails'

const props = defineProps<{ owner: ReturnType<typeof useRuntimeStatus>; events?: HostEvents }>()
const { t, locale } = useI18n()
const view = useMcpDetails(props.owner)
const runtime = props.owner
const { offline } = runtime
const { state } = view
const details = computed(() => state.value.details)
const open = ref(false)
const triggerLabel = useTemplateRef('triggerLabel')
const availableWidth = ref<string>()
// The portal sits outside the sidebar. Measure from its left edge to the end-aligned trigger.
watch(open, (visible, _, cleanup) => {
  if (!visible) return
  const trigger = triggerLabel.value?.closest('button')
  const sidebar = trigger?.closest('.ap-sidebar')
  if (!trigger || !sidebar) return
  const update = () => {
    const width = trigger.getBoundingClientRect().right - sidebar.getBoundingClientRect().left - 8
    availableWidth.value = width > 0 ? `${width}px` : undefined
  }
  update()
  const observer = new ResizeObserver(update)
  observer.observe(sidebar)
  observer.observe(trigger)
  cleanup(() => observer.disconnect())
})
const now = ref(Date.now())
const recent = computed(() => (details.value?.recent_clients ?? [])
  .filter(item => item.active || now.value - Date.parse(item.last_seen) < 30 * 60000)
  .slice(0, 3))

function elapsed(iso: string) {
  const minutes = Math.floor((now.value - Date.parse(iso)) / 60000)
  return minutes < 1 ? t('mcpJustNow')
    : new Intl.RelativeTimeFormat(locale.value).format(-minutes, 'minute')
}

watch(open, (visible, _, cleanup) => {
  if (!visible) return
  now.value = Date.now()
  const timer = setInterval(() => { now.value = Date.now() }, 60000)
  const onListenerActivity = (event: CustomEvent) => {
    if (event.detail?.runtime_id === runtime.state.value.snapshot?.runtime_id)
      view.activityChanged()
  }
  props.events?.addCustomEventListener('astrophoto.mcp.activity', onListenerActivity)
  cleanup(() => {
    clearInterval(timer)
    props.events?.removeCustomEventListener('astrophoto.mcp.activity', onListenerActivity)
  })
})

const expanded = ref(false)
const status = useTemplateRef('status')
const prompt = computed(() => details.value?.url ? t('mcpPrompt', { url: details.value.url }) : '')
const busy = computed(() => state.value.loading || state.value.retrying
  || runtime.state.value.phase === 'loading')
const feedback = computed(() => {
  const error = state.value.failure
  if (offline.value || !error) return runtimeFeedback(runtime.state.value, 'mcp', undefined, offline.value)
  return readFeedback({ phase: 'failed', error })
})
const problem = computed(() => {
  if (offline.value) return t('offline')
  const error = state.value.failure
  if (error instanceof ApiError && error.kind === 'schema') return t('mcpBadDetails')
  if (error && !(error instanceof ApiError)) return t('mcpUnknown')
  if (error || !details.value) return t(feedback.value?.message ?? 'mcpUnavailableTitle')
  const issue = details.value.error
  switch (issue?.code) {
    case 'PORT_IN_USE': return issue.port ? t('mcpPortInUse', { port: String(issue.port) }) : t('mcpPortUnknown')
    case 'INVALID_CONFIG': {
      const port = issue.fields.includes('port')
      const timeout = issue.fields.includes('graceful_shutdown_seconds')
      if (port && timeout) return t('mcpBadPortAndTimeout')
      if (port) return t('mcpBadPort')
      return t(timeout ? 'mcpBadTimeout' : 'mcpBadConfig')
    }
    case 'UNTRUSTED_DEPLOYMENT': return t('mcpUntrusted')
    case 'GUIDE_INVALID': return t('mcpGuideInvalid')
    case 'LISTENER_EXITED': return t('mcpExited')
    default: return t('mcpStartFailed')
  }
})
const canRetry = computed(() => details.value?.status === 'failed'
  && !['INVALID_CONFIG', 'UNTRUSTED_DEPLOYMENT'].includes(details.value.error.code))

const copying = ref(false)
const notice = ref<'copied' | 'mcpPromptCopied' | 'copyFailure' | 'mcpPromptCopyFailure'>()
watch(notice, (value, _, cleanup) => {
  if (value !== 'copied' && value !== 'mcpPromptCopied') return
  const timeout = setTimeout(() => { notice.value = undefined }, 1600)
  cleanup(() => clearTimeout(timeout))
})
let copyGeneration = 0
watch([prompt, locale, open], () => {
  copyGeneration++
  copying.value = false
  notice.value = undefined
}, { flush: 'sync' })

function toggle(visible: boolean) {
  expanded.value = false
  open.value = visible
  if (visible) view.open()
  else view.close()
}
onBeforeUnmount(() => toggle(false))

function request(action: () => Promise<void>) {
  // The initiating button disappears while loading. Keep Escape inside the popover.
  status.value?.focus({ preventScroll: true })
  void action()
}

async function copy(kind: 'address' | 'prompt') {
  const text = kind === 'address' ? details.value?.url : prompt.value
  if (!open.value || !text || busy.value || copying.value) return
  const generation = ++copyGeneration
  copying.value = true
  notice.value = undefined
  try {
    await navigator.clipboard.writeText(text)
    if (generation === copyGeneration) notice.value = kind === 'address' ? 'copied' : 'mcpPromptCopied'
  } catch {
    if (generation !== copyGeneration) return
    if (kind === 'prompt') expanded.value = true
    notice.value = kind === 'address' ? 'copyFailure' : 'mcpPromptCopyFailure'
  } finally {
    if (generation === copyGeneration) copying.value = false
  }
}
</script>

<template>
  <PopoverRoot :open="open" :modal="false" @update:open="toggle">
    <PopoverTrigger as-child>
      <Button type="button" size="md" variant="secondary"><span ref="triggerLabel">{{ t('connect') }}</span></Button>
    </PopoverTrigger>
    <PopoverContent
      side="bottom" align="end" :collision-padding="8" class="astrophoto-mcp-popover astrophoto-scroll-surface"
      :style="{ maxWidth: availableWidth }" :aria-label="t('connect')"
    >
      <div class="line">
        <span>{{ t('mcpServiceLabel') }}</span>
        <span ref="status" tabindex="-1" role="status" class="status" :class="{ online: details?.status === 'running' }">
          {{ state.retrying ? t('mcpRestarting') : details ? t(details.status === 'running' ? 'mcpRunning' : details.status)
            : busy ? t('loading') : t('mcpUnavailableTitle') }}
        </span>
      </div>
      <template v-if="details?.status === 'running'">
        <div class="line address">
          <code :aria-label="t('mcpAddress')">{{ details.url }}</code>
          <Button
            type="button" size="icon" variant="muted-textonly" :icon="notice === 'copied' ? 'icon-[lucide--check]' : 'pi pi-copy'"
            :title="t(notice === 'copied' ? 'copied' : 'copyAddress')" :aria-label="t('copyAddress')"
            :disabled="busy || copying" @click="copy('address')"
          />
        </div>
        <div class="prompt-actions">
          <Button
            type="button" size="sm" variant="secondary"
            :aria-expanded="expanded" @click="expanded = !expanded"
          >
            {{ t(expanded ? 'mcpHidePrompt' : 'mcpShowPrompt') }}
          </Button>
          <Button type="button" variant="primary" size="sm" :disabled="busy || copying" @click="copy('prompt')">
            <span v-if="notice === 'mcpPromptCopied'" class="icon-[lucide--check] size-4" aria-hidden="true" />
            {{ t('mcpCopyPrompt') }}
          </Button>
        </div>
        <small v-if="notice" :class="{ 'copy-status': notice === 'copied' || notice === 'mcpPromptCopied' }" role="status">{{ t(notice) }}</small>
        <Textarea v-if="expanded" class="prompt" readonly :aria-label="t('mcpPromptLabel')" :model-value="prompt" />
        <section>
          <div class="line">
            <h3>{{ t('mcpRecent') }}</h3>
            <Button
              type="button" size="icon" variant="muted-textonly" icon="pi pi-refresh"
              :title="t('refresh')" :aria-label="t('refresh')" @click="request(view.query)"
            />
          </div>
          <ul v-if="recent.length">
            <li v-for="(mcpClient, index) in recent" :key="index" class="line">
              <bdi>{{ mcpClient.name || t('mcpUnknownClient') }}</bdi>
              <time :datetime="mcpClient.last_seen" :class="{ online: mcpClient.active }">
                {{ mcpClient.active ? t('mcpCalling') : elapsed(mcpClient.last_seen) }}
              </time>
            </li>
          </ul>
          <p v-else>{{ t('mcpNoActive') }}</p>
        </section>
      </template>
      <template v-else-if="!busy">
        <InlineFeedback
          v-if="!details || details.status === 'failed'"
          severity="warning" :message="problem"
          :reference="feedback?.requestId && t('requestReference', { id: feedback.requestId })"
        />
        <Button v-if="canRetry" type="button" size="md" variant="primary" @click="request(view.retry)">
          {{ t('mcpRetry') }}
        </Button>
        <Button v-else-if="!offline && details?.status !== 'stopping'" type="button" size="md" variant="secondary" @click="request(view.query)">
          {{ t('mcpQuery') }}
        </Button>
      </template>
    </PopoverContent>
  </PopoverRoot>
</template>

<style scoped>
.copy-status { position: absolute; width: 1px; height: 1px; clip-path: inset(50%); overflow: hidden; }
/* The Design System portal forwards the class to its content, outside the scoped root. */
:global(.astrophoto-mcp-popover) {
  box-sizing: border-box;
  width: min(320px, calc(100vw - 16px));
  max-height: var(--reka-popover-content-available-height, 85dvh);
  overflow: auto;
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 0.5rem;
  padding: 0.75rem 12px;
  font: 400 var(--text-sm, 0.875rem)/1.25rem Inter, Arial, sans-serif;
  overflow-wrap: anywhere;
}
.line {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.5rem;
}
.status { text-align: end; font-size: 0.75rem; }
.online::before {
  content: '';
  display: inline-block;
  width: 0.5rem;
  height: 0.5rem;
  margin-inline-end: 0.375rem;
  border-radius: 50%;
  background: var(--success, currentColor);
}
.address { color: var(--muted-foreground); }
code, .prompt { user-select: text; }
code { font: 0.8125rem/1.25rem var(--font-mono, monospace); }
.prompt-actions {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px;
}
.prompt {
  box-sizing: border-box;
  width: 100%;
  height: 10rem;
  resize: vertical;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
section {
  border-top: 1px solid var(--border);
  padding-top: 0.375rem;
  margin-top: 0.25rem;
  display: grid;
  gap: 0.125rem;
  grid-template-columns: minmax(0, 1fr);
}
h3, p, ul { margin: 0; padding: 0; }
h3 { font: inherit; font-weight: 500; }
p, small, time { color: var(--muted-foreground); }
small { font-size: 0.75rem; line-height: 1rem; }
bdi, code { min-width: 0; }
time { flex: none; font-size: 0.75rem; }
</style>
