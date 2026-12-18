import type { DeviceInput, TrainInput } from './types'

// Only compare editable fields. Missing optional specifications start out blank.
export function changedFields<T extends DeviceInput | TrainInput>(draft: T, original: T) {
  const changes: Partial<T> = {}
  for (const key of Object.keys(draft) as (keyof T)[]) {
    const next = draft[key]
    const before = original[key]
    const equal = Array.isArray(next) && Array.isArray(before)
      ? next.length === before.length && next.every((item, index) => item === before[index])
      : (next ?? null) === (before ?? null)
    if (!equal) changes[key] = next
  }
  return changes
}
