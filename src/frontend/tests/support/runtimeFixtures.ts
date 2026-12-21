export function deferred<T>() {
  let resolve!: (value: T) => void
  let reject!: (reason: unknown) => void
  const promise = new Promise<T>((accept, fail) => {
    resolve = accept
    reject = fail
  })
  return { promise, resolve, reject }
}

// EX01 and EX08 share the same snapshot. Each call owns its nested objects.
export function readyStatus() {
  return {
    status: 'ready',
    runtime_id: 'b7332001-5991-43b5-8849-b74f5f172df3',
    storage: { status: 'ready', instance_id: '34c9315e-13d5-4e92-b6bd-04741aca0dc5' },
    mcp: { status: 'running' },
    capabilities: {},
    preview: {
      revision: 0,
      hover_enabled: true,
      node_auto_preview: true,
      hover_delay_ms: 120,
      preview_compute_factor: 2,
      max_edge: 512,
    },
  }
}

// EX15 uses the same identities as the initial status snapshot.
export function resourceChange() {
  const { runtime_id, storage } = readyStatus()
  return { runtime_id, instance_id: storage.instance_id, scope: 'equipment' }
}

export class RuntimeEventApi extends EventTarget {
  addCustomEventListener(type: string, callback: ((event: CustomEvent<unknown>) => void) | null) {
    this.addEventListener(type, callback as EventListener | null)
  }

  removeCustomEventListener(type: string, callback: ((event: CustomEvent<unknown>) => void) | null) {
    this.removeEventListener(type, callback as EventListener | null)
  }

  change(detail: unknown = resourceChange()) {
    this.dispatchEvent(new CustomEvent('astrophoto.resources.changed', { detail }))
  }
}

export const statusExamples = {
  EX02: {
    ...readyStatus(), status: 'starting',
    storage: { status: 'opening', instance_id: null },
    mcp: { status: 'starting' },
  },
  EX03: {
    ...readyStatus(), status: 'degraded',
    storage: { status: 'closed', instance_id: null },
  },
  EX04: {
    ...readyStatus(), status: 'degraded',
    storage: { status: 'unavailable', instance_id: null, reason_code: 'storage_in_use' },
  },
  EX09: {
    ...readyStatus(), status: 'degraded',
    mcp: { status: 'failed', reason_code: 'port_in_use' },
  },
}
