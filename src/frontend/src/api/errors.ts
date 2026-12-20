export type ErrorKind = 'network' | 'timeout' | 'http' | 'decode' | 'schema'

interface ErrorOptions {
  kind: ErrorKind
  code: string
  status?: number
  requestId?: string
  details?: Record<string, unknown>
  stage?: string
  reasonCode?: string
  cause?: unknown
}

export class ApiError extends Error {
  readonly kind: ErrorKind
  readonly code: string
  readonly status?: number
  readonly requestId?: string
  readonly details?: Record<string, unknown>
  readonly stage?: string
  readonly reasonCode?: string

  constructor(options: ErrorOptions) {
    super(options.code, { cause: options.cause })
    this.name = 'ApiError'
    this.kind = options.kind
    this.code = options.code
    this.status = options.status
    this.requestId = options.requestId
    this.details = options.details
    this.stage = options.stage
    this.reasonCode = options.reasonCode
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
    return ['EQUIPMENT_CONFLICT', 'REVISION_CONFLICT', 'TARGET_INSTANCE_MISMATCH', 'DATABASE_TARGET_EXISTS'].includes(error.code)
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
  const header = (key: string) => text(response.headers.get(key))
  return new ApiError({
    kind: 'http',
    status: response.status,
    code: header('X-AstroPhoto-Error-Code') ?? text(error.code) ?? 'http',
    requestId: text(envelope.request_id) ?? header('X-Request-ID'),
    details: isRecord(error.details) ? error.details : undefined,
    stage: text(error.stage) ?? header('X-AstroPhoto-Failure-Stage'),
    reasonCode: text(error.reason_code) ?? header('X-AstroPhoto-Failure-Reason'),
  })
}
