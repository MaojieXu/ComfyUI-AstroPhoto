import type { ApiClient } from '@/api/client'
import { isRecord } from '@/api/errors'

const phases = ['queued', 'preparing', 'copying', 'verifying', 'publishing', 'importing',
  'committed', 'paused', 'completed', 'failed', 'cancelled']

export function parseTasks(data: unknown) {
  if (!isRecord(data) || !Array.isArray(data.operations)) throw new TypeError('Missing task list')
  return data.operations.map((item: unknown) => {
    if (!isRecord(item) || typeof item.operation_id !== 'string' || item.kind !== 'import'
      || typeof item.phase !== 'string' || !phases.includes(item.phase)) throw new TypeError('Invalid task')
    const receipt = isRecord(item.receipt) ? item.receipt : {}
    const terminal = ['completed', 'failed', 'cancelled'].includes(item.phase)
    const partial = item.phase === 'completed' && (
      item.status === 'partial' || Number(receipt.failed) > 0 || isRecord(receipt.binding_error)
    )
    // Recoverable errors retain the last durable phase even after the worker stops.
    const blocked = !terminal && item.phase !== 'paused' && isRecord(item.error) && !!item.error.code
    const state = partial ? 'partial' : blocked ? 'blocked' : item.phase
    const progress = typeof receipt.processed === 'number' && typeof receipt.total === 'number' && receipt.total > 0
      ? { processed: receipt.processed, total: receipt.total } : null
    return {
      id: item.operation_id, phase: item.phase, state, progress,
      active: !terminal && !blocked && item.phase !== 'paused',
    }
  })
}

export function fetchTasks(client: ApiClient, signal: AbortSignal) {
  return client.json('/storage/operations', { signal, background: 'tasks', cache: 'no-store', parse: parseTasks })
}
