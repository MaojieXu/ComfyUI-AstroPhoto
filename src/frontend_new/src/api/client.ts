import { ApiError, evidence } from './errors'
import { defaultTimeoutMs, send } from './transport'
import type { JsonOptions, Parser, RequestOptions, Transport } from './types'

type ReportFailure = (path: string, error: ApiError, timeoutMs: number | null) => void | Promise<void>

async function readJson(response: Response) {
  try {
    const value: unknown = response.status === 204 ? null : await response.json()
    return { value, context: evidence(response) }
  } catch (cause) {
    throw new ApiError({ kind: 'decode', code: 'json', ...evidence(response), cause })
  }
}

async function parseJson<T>(
  { value, context }: Awaited<ReturnType<typeof readJson>>,
  parse: Parser<T>,
  signal?: AbortSignal,
) {
  const cancelled = () => new DOMException('Request cancelled', 'AbortError')
  if (signal?.aborted) throw cancelled()
  let onAbort: (() => void) | undefined
  try {
    const result = parse(value)
    if (!signal || !(result instanceof Promise)) return await result
    // A parser may continue independently. Stop waiting without reporting a late result.
    const abort = new Promise<never>((_, reject) => {
      onAbort = () => reject(cancelled())
      if (signal.aborted) onAbort()
      else signal.addEventListener('abort', onAbort, { once: true })
    })
    return await Promise.race([result, abort])
  } catch (cause) {
    if (signal?.aborted) throw cancelled()
    throw new ApiError({ kind: 'schema', code: 'schema', ...context, cause })
  } finally {
    if (onAbort) signal?.removeEventListener('abort', onAbort)
  }
}

export function createApiClient(transport: Transport, report?: ReportFailure) {
  async function request<T>(
    path: string,
    options: RequestOptions,
    execute: () => Promise<T>,
  ) {
    try {
      return await execute()
    } catch (error) {
      if (report && error instanceof ApiError && error.kind !== 'http' && !path.startsWith('/diagnostics/')) {
        const { timeoutMs = defaultTimeoutMs } = options
        void Promise.resolve().then(() => report(path, error, timeoutMs))
          .catch(failure => console.error('AstroPhoto diagnostic delivery failed', failure instanceof ApiError
            ? { code: failure.code, status: failure.status, requestId: failure.requestId }
            : 'Unexpected error'))
      }
      throw error
    }
  }

  function requestJson<T>(path: string, init: RequestInit, options: RequestOptions, parse: Parser<T>) {
    return request(path, options, async () => {
      const body = await send(transport, path, init, options, readJson)
      return parseJson(body, parse, options.signal)
    })
  }

  function json<T>(path: string, options: JsonOptions & { parse: Parser<T> }): Promise<T>
  function json(path: string, options?: JsonOptions): Promise<unknown>
  async function json(path: string, options: JsonOptions & { parse?: Parser<unknown> } = {}) {
    const { method = 'GET', body, parse = value => value } = options
    const init: RequestInit = { method }
    if (body !== undefined) {
      init.body = JSON.stringify(body)
      init.headers = { 'Content-Type': 'application/json' }
    }
    return requestJson(path, init, options, parse)
  }

  function upload<T>(path: string, file: File, options: RequestOptions & { parse: Parser<T> }) {
    return requestJson(path, {
      method: 'PUT', body: file, headers: { 'Content-Type': 'application/octet-stream' },
    }, { timeoutMs: null, ...options }, options.parse)
  }

  function binary(path: string, options: RequestOptions = {}) {
    return request(path, options, () => send(transport, path, { method: 'GET' }, options, async response => {
      try {
        return { blob: await response.blob(), headers: response.headers }
      } catch (cause) {
        throw new ApiError({ kind: 'decode', code: 'binary', ...evidence(response), cause })
      }
    }))
  }

  return { json, upload, binary }
}

export type ApiClient = ReturnType<typeof createApiClient>
