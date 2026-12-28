export type ErrorKind = 'network' | 'timeout' | 'http' | 'decode' | 'schema'

type ErrorOptions = Pick<ApiError, 'kind' | 'code' | 'status' | 'requestId' | 'details' | 'stage' | 'reasonCode' | 'cause'>

export class ApiError extends Error {
  readonly kind: ErrorKind
  readonly code: string
  readonly status?: number
  readonly requestId?: string
  readonly details?: Record<string, unknown>
  readonly stage?: string
  readonly reasonCode?: string

  constructor(errorOptions: ErrorOptions) {
    super(errorOptions.code, { cause: errorOptions.cause })
    this.name = 'ApiError'
    this.kind = errorOptions.kind
    this.code = errorOptions.code
    this.status = errorOptions.status
    this.requestId = errorOptions.requestId
    this.details = errorOptions.details
    this.stage = errorOptions.stage
    this.reasonCode = errorOptions.reasonCode
  }

  get fields() {
    return isRecord(this.details?.fields) ? this.details.fields : undefined
  }
}

// A 409 can mean the write committed but the server could not return its receipt.
export function knownRejection(error: unknown) {
  if (!(error instanceof ApiError) || error.kind !== 'http' || error.code === 'WRITE_UNCONFIRMED') return false
  if (error.status === 503 && error.code === 'STORAGE_NOT_OPEN') return true
  if (error.status === 409)
    return ['EQUIPMENT_CONFLICT', 'REVISION_CONFLICT', 'TARGET_INSTANCE_MISMATCH', 'DATABASE_TARGET_EXISTS',
      'STORAGE_LOCATION_UNAVAILABLE', 'STORAGE_LOCATION_OCCUPIED'].includes(error.code)
  return error.status !== undefined && error.status >= 400 && error.status < 500 && error.status !== 408
}

export function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

function text(value: unknown) {
  return typeof value === 'string' && value.trim() ? value : undefined
}

export function evidence(response: Response) {
  return {
    status: response.status,
    requestId: text(response.headers.get('X-Request-ID')),
  }
}

export async function httpError(response: Response) {
  // Native endpoints may return only headers or a non-JSON error page.
  const body: unknown = await response.json().catch(() => null)
  const envelope = isRecord(body) ? body : {}
  const error = isRecord(envelope.error) ? envelope.error : {}
  const readErrorHeader = (headerName: string) => text(response.headers.get(headerName))
  return new ApiError({
    kind: 'http',
    status: response.status,
    code: readErrorHeader('X-AstroPhoto-Error-Code') ?? text(error.code) ?? 'http',
    requestId: text(envelope.request_id) ?? readErrorHeader('X-Request-ID'),
    details: isRecord(error.details) ? error.details : undefined,
    stage: text(error.stage) ?? readErrorHeader('X-AstroPhoto-Failure-Stage'),
    reasonCode: text(error.reason_code) ?? readErrorHeader('X-AstroPhoto-Failure-Reason'),
  })
}
