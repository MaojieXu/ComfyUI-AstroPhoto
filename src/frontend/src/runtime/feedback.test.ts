import { expect, it } from 'vitest'
import { ApiError } from '@/api/errors'
import { readyStatus, statusExamples } from '../../tests/support/runtimeFixtures'
import { parseRuntimeStatus } from './services/runtimeStatus'
import { InvalidTargetError } from './composables/useRuntimeStatus'
import { draftFeedback, readFeedback, runtimeFeedback } from './feedback'

const ready = (snapshot: unknown) => ({ phase: 'ready' as const, snapshot: parseRuntimeStatus(snapshot) })

it('keeps MCP and storage availability independent', () => {
  expect(runtimeFeedback(ready(statusExamples.EX04), 'storage')?.message).toBe('storeBusy')
  expect(runtimeFeedback(ready(statusExamples.EX04), 'mcp')).toBeUndefined()
  expect(runtimeFeedback(ready(statusExamples.EX09), 'storage')).toBeUndefined()
  expect(runtimeFeedback(ready(statusExamples.EX09), 'mcp')?.message).toBe('mcpUnavailable')
  expect(runtimeFeedback(ready(statusExamples.EX02), 'storage')?.message).toBe('storeOpening')
  expect(runtimeFeedback(ready(statusExamples.EX03), 'storage')?.action).toBe('checkStatus')
})

it('distinguishes absent, disabled and available capabilities', () => {
  const state = ready({ ...readyStatus(), capabilities: { a: { available: true }, b: { available: false } } })
  expect(runtimeFeedback(state, 'storage', 'a')).toBeUndefined()
  expect(runtimeFeedback(state, 'storage', 'b')?.message).toBe('disabledCapability')
  expect(runtimeFeedback(state, 'storage', 'c')?.message).toBe('missingCapability')
})

it.each([
  ['TARGET_INSTANCE_MISMATCH', 'identityChanged', 'checkStatus'],
  ['STORAGE_NOT_OPEN', 'storeClosed', 'checkStatus'],
  ['REVISION_CONFLICT', 'draftConflict', 'reviewLatest'],
  ['INVALID_REQUEST', 'badRequest', undefined],
  ['untrusted private path', 'readFailed', 'retry'],
])('maps %s without forwarding server text', (code, message, action) => {
  const error = new ApiError({ kind: 'http', code: code!, requestId: 'private/path', details: { secret: 'private' } })
  const result = readFeedback({ phase: 'failed', error })
  expect(result?.message).toBe(message)
  expect(result?.action).toBe(action)
  expect(JSON.stringify(result)).not.toContain('private')
})

it('distinguishes read timeouts from unknown writes with identical evidence', () => {
  const error = new ApiError({ kind: 'timeout', code: 'timeout', requestId: readyStatus().runtime_id })
  expect(readFeedback({ phase: 'failed', error })).toMatchObject({
    message: 'readTimeout', action: 'retry', requestId: error.requestId,
  })
  const receipt = { kind: 'unknown' as const, submitted: 'private', error }
  expect(draftFeedback(receipt)?.action).toBe('verifySave')
  expect(draftFeedback(receipt, undefined, true)?.message).toBe('draftMatch')
  expect(draftFeedback(receipt, 'differentLibrary')?.action).toBeUndefined()
  expect(draftFeedback(receipt, 'deleted')?.action).toBeUndefined()
})

it('suppresses cancelled reads but keeps uncertain writes visible', () => {
  for (const error of [new DOMException('cancelled', 'AbortError'), new InvalidTargetError()]) {
    expect(readFeedback({ phase: 'failed', error })).toBeUndefined()
    expect(draftFeedback({ kind: 'unknown', error, submitted: {} })?.message).toBe('draftUnknown')
  }
})

it('never offers automatic resubmission for a known refusal', () => {
  const error = new ApiError({ kind: 'http', status: 403, code: 'denied' })
  const feedback = draftFeedback({ kind: 'rejected', error })
  expect(feedback?.message).toBe('accessDenied')
  expect(feedback?.action).toBeUndefined()
  expect(draftFeedback({ kind: 'idle' }, 'reconnected')?.action).toBe('reviewLatest')
  expect(draftFeedback({ kind: 'pending' })?.message).toBe('saving')
})
