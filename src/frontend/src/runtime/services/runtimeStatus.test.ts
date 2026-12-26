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

it('keeps shutdown distinct from a connection failure', () => {
  const snapshot = {
    ...readyStatus(), status: 'stopping',
    storage: { status: 'closing', instance_id: null }, mcp: { status: 'stopping' },
  }
  expect(parseRuntimeStatus(snapshot)).toStrictEqual(snapshot)
})

it.each([
  ['missing runtime identity', { runtime_id: undefined }],
  ['blank runtime identity', { runtime_id: ' ' }],
  ['unknown runtime status', { status: 'ok' }],
  ['unknown storage status', { storage: { status: 'unknown', instance_id: null } }],
  ['ready storage with no identity', { storage: { status: 'ready', instance_id: null } }],
  ['ready storage with a blank identity', { storage: { status: 'ready', instance_id: ' ' } }],
  ['opening storage with an old identity', { storage: { status: 'opening', instance_id: 'old' } }],
  ['closed storage with the identity field omitted', { storage: { status: 'closed' } }],
  ['missing MCP status', { mcp: undefined }],
  ['unknown MCP status', { mcp: { status: 'unknown' } }],
  ['numeric MCP reason', { mcp: { status: 'failed', reason_code: 42 } }],
  ['missing capabilities', { capabilities: undefined }],
  ['array of capabilities', { capabilities: [] }],
  ['non-boolean availability', { capabilities: { equipment: { available: 'false' } } }],
] as const)('rejects %s', (_, fields) => {
  expect(() => parseRuntimeStatus({ ...readyStatus(), ...fields })).toThrow(TypeError)
})

it.each([{ invalidSnapshot: null }, { invalidSnapshot: [] }])(
  'rejects an invalid response $invalidSnapshot', ({ invalidSnapshot }) => {
    expect(() => parseRuntimeStatus(invalidSnapshot)).toThrow(TypeError)
  },
)
