<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, useTemplateRef, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import type { HostEvents } from '@/host/types'
import { ApiError } from '@/api/errors'
import type { useRuntimeStatus } from '@/runtime/composables/useRuntimeStatus'
import { readFeedback, runtimeFeedback } from '@/runtime/feedback'
import InlineFeedback from '@/shared/components/InlineFeedback.vue'
import { Button, Textarea } from '@/shared/ui'
import { useMcpDetails } from '../composables/useMcpDetails'

const props = defineProps<{ owner: ReturnType<typeof useRuntimeStatus>; events?: HostEvents }>()
const { t, locale } = useI18n()
const mcpDetails = useMcpDetails(props.owner)
const runtime = props.owner
const { offline } = runtime
const { state: connectionState } = mcpDetails
const details = computed(() => connectionState.value.details)
const open = ref(false)
const now = ref(Date.now())
const recentClients = computed(() => (details.value?.recent_clients ?? [])
  .filter(mcpClient => mcpClient.active || now.value - Date.parse(mcpClient.last_seen) < 30 * 60000)
  .slice(0, 3))

function formatLastActivity(iso: string) {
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
      mcpDetails.activityChanged()
  }
  props.events?.addCustomEventListener('astrophoto.mcp.activity', onListenerActivity)
  cleanup(() => {
    clearInterval(timer)
    props.events?.removeCustomEventListener('astrophoto.mcp.activity', onListenerActivity)
  })
})

const expanded = ref(false)
const serviceStatus = useTemplateRef('status')
const prompt = computed(() => details.value?.url ? t('mcpPrompt', { url: details.value.url }) : '')
const busy = computed(() => connectionState.value.loading || connectionState.value.retrying
  || runtime.state.value.phase === 'loading')
const feedback = computed(() => {
  const connectionFailure = connectionState.value.failure
  if (offline.value || !connectionFailure) return runtimeFeedback(runtime.state.value, 'mcp', undefined, offline.value)
  return readFeedback({ phase: 'failed', error: connectionFailure })
})
const problem = computed(() => {
  if (offline.value) return t('offline')
  const connectionFailure = connectionState.value.failure
  if (connectionFailure instanceof ApiError && connectionFailure.kind === 'schema') return t('mcpBadDetails')
  if (connectionFailure && !(connectionFailure instanceof ApiError)) return t('mcpUnknown')
  if (connectionFailure || !details.value) return t(feedback.value?.message ?? 'mcpUnavailableTitle')
  const issue = details.value.error
  switch (issue?.code) {
    case 'PORT_IN_USE': return issue.port ? t('mcpPortInUse', { port: String(issue.port) }) : t('mcpPortUnknown')
    case 'INVALID_CONFIG': {
      const hasInvalidPort = issue.fields.includes('port')
      const hasInvalidTimeout = issue.fields.includes('graceful_shutdown_seconds')
      if (hasInvalidPort && hasInvalidTimeout) return t('mcpBadPortAndTimeout')
      if (hasInvalidPort) return t('mcpBadPort')
      return t(hasInvalidTimeout ? 'mcpBadTimeout' : 'mcpBadConfig')
    }
    case 'UNTRUSTED_DEPLOYMENT': return t('mcpUntrusted')
    case 'GUIDE_INVALID': return t('mcpGuideInvalid')
    case 'LISTENER_EXITED': return t('mcpExited')
    default: return t('mcpStartFailed')
  }
})
const canRetry = computed(() => details.value?.status === 'failed'
  && !['INVALID_CONFIG', 'UNTRUSTED_DEPLOYMENT'].includes(details.value.error.code))

const isCopying = ref(false)
const notice = ref<'copied' | 'mcpPromptCopied' | 'copyFailure' | 'mcpPromptCopyFailure'>()
watch(notice, (copyNotice, _, cleanup) => {
  if (copyNotice !== 'copied' && copyNotice !== 'mcpPromptCopied') return
  const timeout = setTimeout(() => { notice.value = undefined }, 1600)
  cleanup(() => clearTimeout(timeout))
})
let copyGeneration = 0
watch([prompt, locale, open], () => {
  copyGeneration++
  isCopying.value = false
  notice.value = undefined
}, { flush: 'sync' })

onMounted(() => {
  open.value = true
  mcpDetails.open()
})
onBeforeUnmount(() => {
  open.value = false
  mcpDetails.close()
})

function requestConnectionUpdate(updateConnection: () => Promise<void>) {
  serviceStatus.value?.focus({ preventScroll: true })
  void updateConnection()
}

async function copyConnectionText(copyTarget: 'address' | 'prompt') {
  const text = copyTarget === 'address' ? details.value?.url : prompt.value
  if (!open.value || !text || busy.value || isCopying.value) return
  const generation = ++copyGeneration
  isCopying.value = true
  notice.value = undefined
  try {
    await navigator.clipboard.writeText(text)
    if (generation === copyGeneration) notice.value = copyTarget === 'address' ? 'copied' : 'mcpPromptCopied'
  } catch {
    if (generation !== copyGeneration) return
    if (copyTarget === 'prompt') expanded.value = true
    notice.value = copyTarget === 'address' ? 'copyFailure' : 'mcpPromptCopyFailure'
  } finally {
    if (generation === copyGeneration) isCopying.value = false
  }
}
</script>

<template>
  <div class="connection-panel">
      <div class="line">
        <span>{{ t('mcpServiceLabel') }}</span>
        <span ref="status" tabindex="-1" role="status" class="status" :class="{ online: details?.status === 'running' }">
          {{ connectionState.retrying ? t('mcpRestarting') : details ? t(details.status === 'running' ? 'mcpRunning' : details.status)
            : busy ? t('loading') : t('mcpUnavailableTitle') }}
        </span>
      </div>
      <template v-if="details?.status === 'running'">
        <div class="line address">
          <code :aria-label="t('mcpAddress')">{{ details.url }}</code>
          <Button
            type="button" size="icon" variant="muted-textonly" :icon="notice === 'copied' ? 'icon-[lucide--check]' : 'icon-[lucide--copy]'"
            :title="t(notice === 'copied' ? 'copied' : 'copyAddress')" :aria-label="t('copyAddress')"
            :disabled="busy || isCopying" @click="copyConnectionText('address')"
          />
        </div>
        <div class="prompt-actions">
          <Button
            type="button" size="sm" variant="secondary"
            :aria-expanded="expanded" @click="expanded = !expanded"
          >
            {{ t(expanded ? 'mcpHidePrompt' : 'mcpShowPrompt') }}
          </Button>
          <Button type="button" variant="primary" size="sm" :disabled="busy || isCopying" @click="copyConnectionText('prompt')">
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
              type="button" size="icon" variant="muted-textonly" icon="icon-[lucide--refresh-cw]"
              :title="t('refresh')" :aria-label="t('refresh')" @click="requestConnectionUpdate(mcpDetails.query)"
            />
          </div>
          <ul v-if="recentClients.length">
            <li v-for="(mcpClient, index) in recentClients" :key="index" class="line">
              <bdi>{{ mcpClient.name || t('mcpUnknownClient') }}</bdi>
              <time :datetime="mcpClient.last_seen" :class="{ online: mcpClient.active }">
                {{ mcpClient.active ? t('mcpCalling') : formatLastActivity(mcpClient.last_seen) }}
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
        <Button v-if="canRetry" type="button" size="md" variant="primary" @click="requestConnectionUpdate(mcpDetails.retry)">
          {{ t('mcpRetry') }}
        </Button>
        <Button v-else-if="!offline && details?.status !== 'stopping'" type="button" size="md" variant="secondary" @click="requestConnectionUpdate(mcpDetails.query)">
          {{ t('mcpQuery') }}
        </Button>
      </template>
  </div>
</template>

<style scoped>
.copy-status { position: absolute; width: 1px; height: 1px; clip-path: inset(50%); overflow: hidden; }
.connection-panel { display: grid; grid-template-columns: minmax(0, 1fr); gap: .75rem; overflow-wrap: anywhere; }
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
