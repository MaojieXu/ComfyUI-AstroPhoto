import { mount } from '@vue/test-utils'
import { h } from 'vue'
import { vi } from 'vitest'
import { useRuntimeStatus } from '@/runtime/composables/useRuntimeStatus'
import McpConnectionPopover from '@/features/mcp/components/McpConnectionPopover.vue'
import { createFrontendI18n } from '@/i18n'
import { readyStatus, RuntimeEventApi, statusExamples } from './runtimeFixtures'

export const running = {
  status: 'running', transport: 'streamable_http', url: 'http://127.0.0.1:8766/mcp',
  recent_clients: [], error: null,
}
export const failed = {
  ...running, status: 'failed', url: null, error: { code: 'PORT_IN_USE', port: 8766 },
}

export function mountConnection(language = 'en', unavailable = false) {
  const status = vi.fn(async () => Response.json(unavailable ? statusExamples.EX09 : readyStatus()))
  const details = vi.fn(async () => Response.json(unavailable ? failed : running))
  const retry = vi.fn(async () => Response.json(statusExamples.EX09))
  const owner = useRuntimeStatus(async route => {
    if (route.endsWith('/status')) return status()
    if (route.endsWith('/retry')) return retry()
    return details()
  })
  const i18n = createFrontendI18n(language)
  const root = document.createElement('div')
  document.body.append(root)
  const events = new RuntimeEventApi()
  const wrapper = mount(() => h(McpConnectionPopover, { owner, events }), { attachTo: root, global: { plugins: [i18n] } })
  return {
    owner, i18n, status, details, retry, events,
    trigger: root.querySelector('button')!,
    dispose() {
      wrapper.unmount()
      root.remove()
      owner.dispose()
    },
  }
}
