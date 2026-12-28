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
