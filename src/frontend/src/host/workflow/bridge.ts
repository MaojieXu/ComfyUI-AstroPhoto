import { isRecord } from '@/api/errors'
import type { ApiClient } from '@/api/client'
import type { RequestTarget } from '@/api/types'
import type { HostEvents } from '../types'
import { message } from './graph'
import { controller } from './workflow'

interface BridgeRuntime {
  workflowClient: ApiClient
  getRuntimeTarget(): RequestTarget
}

export function installBridge(api: HostEvents & { clientId?: string }, runtime: BridgeRuntime, changed: () => void,
  onReady?: () => Promise<void>, preview?: Parameters<typeof controller>[1]) {
  // GraphCanvas exposes window.app only after extension setup has returned.
  let run: ReturnType<typeof controller> | undefined
  let pending = Promise.resolve()
  let registered: { sid: string } | undefined
  function report(error: unknown) {
    console.warn('AstroPhoto workflow bridge', message(error))
  }
  async function register() {
    const sid = api.clientId
    if (!sid || registered?.sid === sid) return
    const registration = { sid }
    registered = registration
    try {
      await onReady?.()
      if (registered !== registration || api.clientId !== sid) return
      await runtime.workflowClient.json('/workflow/register', {
        method: 'POST', target: runtime.getRuntimeTarget(), body: { client_id: sid },
      })
    } catch (error) {
      if (registered !== registration) return
      registered = undefined
      report(error)
    }
  }
  api.addCustomEventListener('astrophoto.workflow', ({ detail }: CustomEvent<unknown>) => {
    if (!isRecord(detail)) return
    const { request_id, operation, arguments: args } = detail
    if (!Number.isSafeInteger(request_id) || typeof operation !== 'string' || !isRecord(args)) return
    const client_id = api.clientId
    const target = runtime.getRuntimeTarget()
    pending = pending.then(async () => {
      if (client_id !== api.clientId || runtime.getRuntimeTarget() !== target) return
      if (window.app) run ??= controller(window.app, preview)
      const result = run ? await run(operation, args).catch(error => ({ ok: false, error: message(error) }))
        : { ok: false, error: 'GRAPH_BUSY' }
      changed()
      await runtime.workflowClient.json('/workflow/reply', { method: 'POST', target, body: { client_id, request_id, result } })
    }).catch(report)
  })
  api.addEventListener('reconnecting', () => { registered = undefined })
  api.addEventListener('reconnected', register)
  api.addEventListener('status', register)
  void register()
}
