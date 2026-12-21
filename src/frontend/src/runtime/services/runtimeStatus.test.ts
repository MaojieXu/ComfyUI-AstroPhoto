import { expect, it } from 'vitest'
import { readyStatus, statusExamples } from '../../../tests/support/runtimeFixtures'
import { parseRuntimeStatus } from './runtimeStatus'

it.each(Object.entries({ 'EX01/EX08': readyStatus(), ...statusExamples }))(
  'preserves the complete %s snapshot', (_, snapshot) => {
    expect(parseRuntimeStatus(snapshot)).toStrictEqual(snapshot)
  },
)

it('preserves explicit null reasons from the public status schema', () => {
  const snapshot = {
    ...readyStatus(),
    storage: { ...readyStatus().storage, reason_code: null },
    mcp: { status: 'running', reason_code: null },
    capabilities: { equipment: { available: true, reason_code: null } },
  }
  expect(parseRuntimeStatus(snapshot)).toStrictEqual(snapshot)
})

it('preserves independent availability, absent capabilities and unknown reasons', () => {
  const snapshot = parseRuntimeStatus({
    ...readyStatus(),
    runtime_id: 'runtime-a',
    storage: { status: 'ready', instance_id: 'library-a' },
    mcp: { status: 'stopped', reason_code: 'future_reason' },
    capabilities: {
      equipment: { available: true },
      equipment_setups: { available: false, reason_code: 'not_ready' },
    },
  })
  expect(snapshot.runtime_id).toBe('runtime-a')
  expect(snapshot.storage.instance_id).toBe('library-a')
  expect(snapshot.mcp).toEqual({ status: 'stopped', reason_code: 'future_reason' })
  expect(snapshot.capabilities.equipment?.available).toBe(true)
  expect(snapshot.capabilities.equipment_setups).toEqual({ available: false, reason_code: 'not_ready' })
  expect(snapshot.capabilities.library).toBeUndefined()
})

it('does not infer equipment setups from an unrelated capability', () => {
  const snapshot = parseRuntimeStatus({
    ...readyStatus(), capabilities: { equipment: { available: true } },
  })
  expect(snapshot.capabilities.equipment_setups).toBeUndefined()
})

it('keeps shutdown distinct from a connection failure', () => {
  const snapshot = {
    ...readyStatus(), status: 'stopping',
    storage: { status: 'closing', instance_id: null }, mcp: { status: 'stopping' },
  }
  expect(parseRuntimeStatus(snapshot)).toStrictEqual(snapshot)
})

it.each([
  { runtime_id: undefined },
  { runtime_id: ' ' },
  { status: 'ok' },
  { storage: { status: 'unknown', instance_id: null } },
  { storage: { status: 'ready', instance_id: null } },
  { storage: { status: 'ready', instance_id: ' ' } },
  { storage: { status: 'opening', instance_id: 'old' } },
  { storage: { status: 'closed' } },
  { mcp: undefined },
  { mcp: { status: 'unknown' } },
  { mcp: { status: 'failed', reason_code: 42 } },
  { capabilities: undefined },
  { capabilities: [] },
  { capabilities: { equipment: { available: 'false' } } },
  { preview: { ...readyStatus().preview, preview_compute_factor: 3 } },
  { preview: { ...readyStatus().preview, preview_compute_factor: undefined } },
])('rejects invalid snapshot fields %j', fields => {
  expect(() => parseRuntimeStatus({ ...readyStatus(), ...fields })).toThrow(TypeError)
})

it.each([null, [], {}])(
  'rejects an invalid response %j', value => {
    expect(() => parseRuntimeStatus(value)).toThrow(TypeError)
  },
)
