import type { HostEvents } from './types'
import { isRecord } from '@/api/errors'
import type { RequestTarget } from '@/api/types'

export type ChangeScope = 'equipment' | 'library'

interface RuntimeHandlers {
  currentStorage(): Extract<RequestTarget, { scope: 'storage' }> | undefined
  changed(scope: ChangeScope, mediaType?: 'image'): void
  checkIdentity(): void
  disconnected(): void
  reconnected(): void
}

const resourceEvent = 'astrophoto.resources.changed'

export function subscribeRuntimeEvents(api: HostEvents, handlers: RuntimeHandlers) {
  let active = true
  function onChange({ detail }: CustomEvent<unknown>) {
    if (!active || !isRecord(detail)) return
    const { runtime_id, instance_id, scope } = detail
    if (typeof runtime_id !== 'string' || !runtime_id.trim()
      || typeof instance_id !== 'string' || !instance_id.trim()
      || (scope !== 'equipment' && scope !== 'library')) return
    const current = handlers.currentStorage()
    if (!current) return
    if (current.runtimeId !== runtime_id || current.instanceId !== instance_id) {
      handlers.checkIdentity()
      return
    }
    if (scope === 'library' && detail.media_type === 'image') handlers.changed(scope, 'image')
    else handlers.changed(scope)
  }

  function onDisconnect() {
    if (active) handlers.disconnected()
  }

  function onReconnect() {
    if (active) handlers.reconnected()
  }

  function unsubscribe() {
    if (!active) return
    active = false
    // Removing an unregistered callback is safe even if setup failed midway.
    api.removeEventListener('reconnected', onReconnect)
    api.removeEventListener('reconnecting', onDisconnect)
    api.removeCustomEventListener(resourceEvent, onChange)
  }

  try {
    api.addCustomEventListener(resourceEvent, onChange)
    api.addEventListener('reconnecting', onDisconnect)
    api.addEventListener('reconnected', onReconnect)
  } catch (error) {
    unsubscribe()
    throw error
  }
  return unsubscribe
}
