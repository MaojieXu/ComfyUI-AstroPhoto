import { describe, expect, it } from 'vitest'
import { httpError, knownRejection } from './errors'

describe('httpError', () => {
  it('retains field errors and the backend request context', async () => {
    const error = await httpError(Response.json({
      request_id: 'req',
      error: {
        code: 'INVALID_REQUEST', stage: 'validate', reason_code: 'bad_input',
        details: { fields: { name: 'required' } },
      },
    }, { status: 422 }))
    expect(error).toMatchObject({
      kind: 'http', code: 'INVALID_REQUEST', status: 422, requestId: 'req',
      stage: 'validate', reasonCode: 'bad_input',
    })
    expect(error.fields).toEqual({ name: 'required' })
  })

  it('uses native response headers even if the body cannot be parsed', async () => {
    const error = await httpError(new Response('not JSON', { status: 403, headers: {
      'X-AstroPhoto-Error-Code': 'ACCESS_DENIED', 'X-Request-ID': 'req',
      'X-AstroPhoto-Failure-Stage': 'authorize', 'X-AstroPhoto-Failure-Reason': 'forbidden',
    } }))
    expect(error).toMatchObject({
      code: 'ACCESS_DENIED', status: 403, requestId: 'req', stage: 'authorize', reasonCode: 'forbidden',
    })
  })

  it('keeps the HTTP status when the server sends an unexpected envelope', async () => {
    const error = await httpError(Response.json({ reason: 'untrusted', error: { code: 3, details: { fields: [] } } }, { status: 502 }))
    expect(error.code).toBe('http')
    expect(error.status).toBe(502)
    expect(error.fields).toBeUndefined()
  })
})

it.each([
  [503, 'STORAGE_NOT_OPEN', true], [503, 'DATABASE_UNAVAILABLE', false],
  [423, 'DATABASE_BUSY', true], [409, 'WRITE_UNCONFIRMED', false],
  [409, 'EQUIPMENT_CONFLICT', true], [409, 'REVISION_CONFLICT', true], [409, 'UNKNOWN', false],
  [507, 'INSUFFICIENT_DISK_SPACE', false], [503, 'DATABASE_READ_ONLY', false],
] as const)('classifies %s %s from explicit write evidence', async (status, code, expected) => {
  const error = await httpError(Response.json({ error: { code } }, { status }))
  expect(knownRejection(error)).toBe(expected)
})
