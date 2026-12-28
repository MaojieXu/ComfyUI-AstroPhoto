import { isRecord } from './errors'

const resourcePressureLevels = ['normal','trim_cache','close_idle','pause_background','pause_compute','critical'] as const

function parseResourceCount(counterValue: unknown): number {
  if (typeof counterValue !== 'number' || !Number.isSafeInteger(counterValue) || counterValue < 0)
    throw new TypeError('Invalid resource counter')
  return counterValue
}

function parseNullableCount(counterValue: unknown) {
  return counterValue === null ? null : parseResourceCount(counterValue)
}

/** Measurements may be temporarily unavailable without reporting zero usage. */
export function parseResourceStatus(resourceResponse: unknown) {
  if (!isRecord(resourceResponse)) throw new TypeError('Invalid runtime status')
  const pressureLevel = resourcePressureLevels.find(pressureLevelName => pressureLevelName === resourceResponse.pressure_level)
  const cpuPercent = resourceResponse.managed_cpu_percent
  if (!pressureLevel || !(cpuPercent === null || (typeof cpuPercent === 'number' && cpuPercent >= 0 && cpuPercent <= 100))
    || typeof resourceResponse.memory_limit_enforced !== 'boolean' || typeof resourceResponse.cpu_limit_enforced !== 'boolean'
    || !Array.isArray(resourceResponse.waiting)) throw new TypeError('Invalid resource status')
  return {
    pressureLevel, cpuPercent,
    managedMemoryBytes: parseNullableCount(resourceResponse.managed_memory_bytes),
    reservedGrowthBytes: parseResourceCount(resourceResponse.reserved_growth_bytes),
    availablePhysicalBytes: parseNullableCount(resourceResponse.available_physical_bytes),
    availableCommitBytes: parseNullableCount(resourceResponse.available_commit_bytes),
    activeMemoryLimitBytes: parseNullableCount(resourceResponse.active_memory_limit_bytes),
    activeCpuLimitPercent: parseNullableCount(resourceResponse.active_cpu_limit_percent),
    isMemoryEnforced: resourceResponse.memory_limit_enforced,
    isCpuEnforced: resourceResponse.cpu_limit_enforced,
    waitingTaskCount: parseResourceCount(resourceResponse.waiting_task_count),
    waitingTasks: resourceResponse.waiting.map(waitRecord => {
      if (!isRecord(waitRecord) || typeof waitRecord.owner !== 'string' || typeof waitRecord.wait_reason !== 'string')
        throw new TypeError('Invalid resource wait')
      return { ownerKey: waitRecord.owner, waitReason: waitRecord.wait_reason, memoryDeficitBytes: parseNullableCount(waitRecord.memory_deficit_bytes) }
    }),
  }
}

export function parseResourceRelease(releaseResponse: unknown) {
  if (!isRecord(releaseResponse) || !Array.isArray(releaseResponse.skipped_reasons)
    || !releaseResponse.skipped_reasons.every(reasonCode => typeof reasonCode === 'string'))
    throw new TypeError('Invalid release receipt')
  return {
    evictedCacheBytes: parseResourceCount(releaseResponse.evicted_cache_bytes),
    closedSessionCount: parseResourceCount(releaseResponse.closed_session_count),
    skippedReasons: releaseResponse.skipped_reasons,
    usage: parseResourceStatus(releaseResponse.status),
  }
}

const pendingResourceSnapshots = new WeakMap<object, Promise<ReturnType<typeof parseResourceStatus>>>()

/** Coalesce concurrent readers of one runtime. Cancellation belongs to each consumer. */
export async function readResourceSnapshot(runtimeTarget: object, signal: AbortSignal,
  loadSnapshot: () => Promise<ReturnType<typeof parseResourceStatus>>) {
  signal.throwIfAborted()
  let pendingSnapshot = pendingResourceSnapshots.get(runtimeTarget)
  if (!pendingSnapshot) {
    pendingSnapshot = loadSnapshot().finally(() => pendingResourceSnapshots.delete(runtimeTarget))
    pendingResourceSnapshots.set(runtimeTarget, pendingSnapshot)
  }
  const resourceSnapshot = await pendingSnapshot
  signal.throwIfAborted()
  return resourceSnapshot
}

export function parseResourceTraceStatus(traceResponse: unknown) {
  if (!isRecord(traceResponse) || typeof traceResponse.enabled !== 'boolean' || typeof traceResponse.available !== 'boolean')
    throw new TypeError('Invalid resource diagnostics')
  return { isEnabled: traceResponse.enabled, isAvailable: traceResponse.available,
    droppedCount: parseResourceCount(traceResponse.dropped_event_count) }
}

function parseResourceOwner(ownerRecord: Record<string, unknown>) {
  if (ownerRecord.node_id !== undefined && typeof ownerRecord.node_id !== 'string') throw new TypeError('Invalid node identity')
  return {
    canvasId: parseNullableCount(ownerRecord.canvas_id ?? null),
    nodeId: ownerRecord.node_id,
    operationId: parseNullableCount(ownerRecord.operation_id ?? null),
    assetId: parseNullableCount(ownerRecord.asset_id ?? null),
    executionId: parseResourceCount(ownerRecord.execution_id),
  }
}

export function parseResourceDetails(detailsResponse: unknown) {
  if (!isRecord(detailsResponse) || !Array.isArray(detailsResponse.items) || typeof detailsResponse.runtime_id !== 'string'
    || typeof detailsResponse.sampled_at !== 'string' || !Number.isFinite(Date.parse(detailsResponse.sampled_at))
    || !(detailsResponse.next_cursor === null || typeof detailsResponse.next_cursor === 'string'))
    throw new TypeError('Invalid resource details')
  return {
    runtimeId: detailsResponse.runtime_id, sampledAt: detailsResponse.sampled_at,
    snapshotSequence: parseResourceCount(detailsResponse.snapshot_sequence),
    nextCursor: detailsResponse.next_cursor, diagnostics: parseResourceTraceStatus(detailsResponse.diagnostics),
    items: detailsResponse.items.map(resourceRecord => {
      if (!isRecord(resourceRecord) || typeof resourceRecord.resource_kind !== 'string'
        || typeof resourceRecord.resource_state !== 'string' || !Array.isArray(resourceRecord.readers))
        throw new TypeError('Invalid resource entry')
      return {
        ...parseResourceOwner(resourceRecord), resourceId: parseResourceCount(resourceRecord.resource_id),
        resourceKind: resourceRecord.resource_kind, resourceState: resourceRecord.resource_state,
        softwareName: resourceRecord.software === 'PixInsight' || resourceRecord.software === 'Siril' || resourceRecord.software === 'RC Astro'
          ? resourceRecord.software : null,
        allocatedBytes: parseNullableCount(resourceRecord.allocated_bytes),
        parentResourceId: parseNullableCount(resourceRecord.parent_resource_id ?? null),
        processGeneration: parseNullableCount(resourceRecord.process_execution_generation ?? null),
        readerCount: parseResourceCount(resourceRecord.reader_count),
        readers: resourceRecord.readers.map(readerRecord => {
          if (!isRecord(readerRecord)) throw new TypeError('Invalid resource reader')
          return { ...parseResourceOwner(readerRecord), borrowId: parseResourceCount(readerRecord.borrow_id) }
        }),
      }
    }),
  }
}
