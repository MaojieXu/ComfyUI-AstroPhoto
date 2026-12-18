import { ApiError, evidence, httpError } from './errors'
import type { RequestOptions, Transport } from './types'

const prefix = '/astrophoto/v1'
export const defaultTimeoutMs = 10_000

function routeFor(path: string) {
  const route = prefix + path
  if (!path.startsWith('/') || path.startsWith('//') || /[\\#\s]/.test(path)
    || path.split('?', 1)[0].split('/').some(part => /^(?:\.|%2e){1,2}$/i.test(part))) {
    throw new TypeError('Expected a relative AstroPhoto API path')
  }
  return route
}

export async function send<T>(
  transport: Transport, path: string, init: RequestInit, options: RequestOptions,
  readBody: (response: Response) => Promise<T>,
): Promise<T> {
  const { signal, timeoutMs = defaultTimeoutMs, background, cache } = options
  const route = routeFor(path)
  const headers = new Headers(init.headers)
  headers.set('X-AstroPhoto-Local', '1')
  if (options.target) {
    headers.set('X-AstroPhoto-Runtime-ID', options.target.runtimeId)
    if (options.target.scope === 'storage')
      headers.set('X-AstroPhoto-Instance-ID', options.target.instanceId)
  }
  if (background) headers.set('X-AstroPhoto-Background', background)
  const controller = new AbortController()
  const cancel = () => controller.abort()
  if (signal?.aborted) cancel()
  else signal?.addEventListener('abort', cancel, { once: true })
  // Record the first cause before a late response or a second abort can obscure it.
  let timedOut = false
  const timer = timeoutMs === null ? undefined : setTimeout(() => {
    if (controller.signal.aborted) return
    timedOut = true
    controller.abort()
  }, timeoutMs)
  let response: Response | undefined
  try {
    controller.signal.throwIfAborted()
    response = await transport(route, {
      ...init, headers, signal: controller.signal, redirect: 'error', ...(cache && { cache }),
    })
    controller.signal.throwIfAborted()
    if (!response.ok) throw await httpError(response)
    const result = await readBody(response)
    controller.signal.throwIfAborted()
    return result
  } catch (cause) {
    if (timedOut)
      throw new ApiError({ kind: 'timeout', code: 'timeout', cause, ...(response && evidence(response)) })
    if (controller.signal.aborted) throw new DOMException('Request cancelled', 'AbortError')
    if (!response) throw new ApiError({ kind: 'network', code: 'network', cause })
    throw cause
  } finally {
    clearTimeout(timer)
    signal?.removeEventListener('abort', cancel)
  }
}
